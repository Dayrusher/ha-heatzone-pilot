"""Independent fake Shelly RPC firmware; no HA, network or controller imports."""

from copy import deepcopy


class DeviceEmulator:
    def __init__(self, *, polarity="NC", raw=20, offset=0, unit="C"):
        self.now, self.epoch = 0, 1700000000
        self.polarity, self.relay, self.deadline = polarity, polarity == "NO", None
        self.raw, self.offset, self.unit = raw, offset, unit
        self.reported, self.report_stamp = raw + offset, self.epoch
        self.target = 21
        self.target_delay = 0
        self.drop_target = False
        self.pending_target = None
        self.calls, self.transitions = [], 0
        self.actor_online = self.wall_online = True
        self.references = {}
        self.kvs = {}
        self.discard_timer = False
        self.actor_config = {
            "initial_state": "restore_last",
            "in_mode": "follow",
            "auto_on": False,
            "auto_off": False,
        }
        self.timer_started, self.timer_duration = None, None

    def reboot(self):
        # Observed Gen4 2.2.0 software reboot: output survives, one-shot timer
        # does not. A configured auto timer starts a NEW full interval.
        self.deadline = self.timer_started = self.timer_duration = None
        timer = "auto_off" if self.relay else "auto_on"
        if self.actor_config.get(timer):
            self.timer_started = self.epoch + self.now
            self.timer_duration = self.actor_config[f"{timer}_delay"]
            self.deadline = self.now + self.timer_duration

    def advance(self, seconds):
        self.now += seconds
        if self.pending_target is not None and self.now >= self.pending_target[0]:
            self.target = self.pending_target[1]
            self.pending_target = None
        if self.deadline is not None and self.now >= self.deadline:
            self.relay = not self.relay
            self.transitions += 1
            self.deadline = self.timer_started = self.timer_duration = None
        self.reported, self.report_stamp = self.raw + self.offset, self.epoch + self.now

    async def call(self, entity, method, params):
        if (entity.startswith("switch.") and not self.actor_online) or (
            entity.startswith("climate.") and not self.wall_online
        ):
            raise OSError("emulated offline")
        self.calls.append((entity, method, deepcopy(params)))
        if method == "Switch.GetConfig":
            return deepcopy(self.actor_config)
        if method == "Switch.SetConfig":
            self.actor_config.update(params["config"])
            return {"restart_required": False}
        if method == "Switch.Set":
            value = params["on"]
            self.transitions += self.relay != value
            self.relay = value
            self.timer_started = (
                self.epoch + self.now if "toggle_after" in params and not self.discard_timer else None
            )
            self.timer_duration = params.get("toggle_after") if self.timer_started is not None else None
            self.deadline = self.now + self.timer_duration if self.timer_duration is not None else None
            return {"was_on": not value}
        if method == "Shelly.GetStatus":
            switch = {"output": self.relay}
            if self.deadline is not None:
                switch.update(timer_started_at=self.timer_started, timer_duration=self.timer_duration)
            return {"sys": {"unixtime": self.epoch + self.now}, "switch:0": switch}
        if method == "Service.GetConfig":
            return {"temp_offset": self.offset * (1.8 if self.unit == "F" else 1), "temp_unit": self.unit}
        if method == "KVS.List":
            return {"keys": {key: {"etag": "test"} for key in self.kvs if key == params["match"]}}
        if method == "KVS.Get":
            return {"value": deepcopy(self.kvs[params["key"]])}
        if method == "KVS.Set":
            if "." in params["key"]:
                raise OSError("keys with dots are not supported")
            self.kvs[params["key"]] = deepcopy(params["value"])
            return {"etag": "test", "rev": 1}
        if method == "Service.SetConfig":
            self.offset = params["config"]["temp_offset"] / (1.8 if self.unit == "F" else 1)
            return {"restart_required": False}
        if method == "Number.GetStatus":
            return {
                "value": self.reported if params["role"] == "current_temperature" else self.target,
                "last_update_ts": self.report_stamp,
            }
        if method == "Number.Set":
            assert params["role"] == "target_temperature"
            if not self.drop_target:
                if self.target_delay:
                    self.pending_target = (self.now + self.target_delay, params["value"])
                else:
                    self.target = params["value"]
            return None
        raise AssertionError(method)

    def read(self, config):
        return {
            "wall": self.reported if self.wall_online else None,
            "wall_online": self.wall_online,
            "actuator_online": self.actor_online,
            "relay": self.relay,
            "target": self.target,
            "references": dict(self.references),
            "ages": {},
        }


class CheckedTransport:
    """Match the production exception contract while preserving emulator errors."""

    def __init__(self, fake, error_type):
        self.fake, self.error_type = fake, error_type

    async def call(self, entity, method, params):
        try:
            return await self.fake.call(entity, method, params)
        except OSError as error:
            raise self.error_type("device_command_failed") from error
