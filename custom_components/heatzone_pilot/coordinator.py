"""Home Assistant adapter for persistence, scheduling, UI and notification I/O."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import timedelta

from homeassistant.components import persistent_notification
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store

from .active import ActiveRunner
from .actuator import ActuatorRouter
from .const import DOMAIN, SIGNAL_UPDATE, SIGNAL_ZONES, STORE_VERSION, TICK_SECONDS
from .core import ValidationError, ZoneConfig, boolean
from .engine import Engine
from .hardware import DeviceError
from .native_transport import NativeShellyTransport
from .notifications import NotificationConfig
from .shelly_adapter import ShellyEntityAdapter

_LOGGER = logging.getLogger(__name__)
_EN_MESSAGES = {
    "reference_partial": "Some reference sensors are unavailable.",
    "reference_fallback": "Using the primary temperature and fallback offset.",
    "no_temperature": "No valid temperature is available.",
    "actuator_unavailable": "The actuator cannot be reached.",
    "sync_error": "Check setpoint synchronization.",
    "ventilation_open": "Possible airing detected.",
    "ventilation_reminder": "Please check whether the windows should be closed.",
    "ventilation_ended": "The airing signal has subsided.",
    "window_open": "Window contact reports open.",
    "battery_low": "Low battery. Check the sensor.",
}
_EN_NAMES = {
    "Störung behoben": "Recovery",
    "Information": "Information",
    "Störung": "Fault",
    "Erinnerung": "Reminder",
    "Heizfreigabe läuft bald ab": "Heating lease expires soon",
    "Heizfreigabe abgelaufen": "Heating lease expired",
    "Lüftungshinweis": "Airing",
    "Fenster prüfen": "Check windows",
    "Lüftungssignal abgeklungen": "Airing ended",
}
_ISSUE_MESSAGES = {
    "window_open": "Fensterkontakt meldet offen.",
    "battery_low": "Batterie schwach. Bitte Sensor prüfen.",
    "reference_partial": "Einzelne Referenzsensoren fehlen; die übrigen Messwerte werden verwendet.",
    "reference_fallback": "Referenzsensoren fehlen; die Hauptquelle mit Rückfalloffset wird verwendet.",
    "no_temperature": "Keine gültige Regeltemperatur verfügbar. Bitte die Temperaturquelle prüfen.",
    "actuator_unavailable": "Der zugeordnete Aktor ist nicht erreichbar.",
    "sync_error": "Die Sollwert-Synchronisation ist gestört.",
    "ventilation_open": "Lüften wird vermutet. Bitte die Fenster und den Messverlauf prüfen.",
    "ventilation_reminder": "Lüften wird weiterhin vermutet. Bitte prüfen, ob die Fenster jetzt geschlossen werden sollen.",
    "ventilation_ended": "Das Lüftungssignal ist abgeklungen. Das bestätigt keine tatsächliche Fensterposition.",
}


class HeatZoneManager:
    def __init__(self, hass, entry):
        self.hass, self.entry = hass, entry
        self.engine = Engine(
            simulation=entry.data.get("mode") == "simulation", control=entry.data.get("mode") == "control"
        )
        self.adapter = ShellyEntityAdapter(hass)
        self.store = Store(hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self.runner = (
            ActiveRunner(
                self.engine,
                self.adapter,
                NativeShellyTransport(hass, enabled=self.engine.control),
                self._save_control,
                actuator_factory=lambda protocol: ActuatorRouter(hass, protocol, enabled=self.engine.control),
            )
            if self.engine.control
            else None
        )
        self.lock = asyncio.Lock()
        self._unsub_tick = None
        self._unsub_states = None
        self._last_clock = time.monotonic()
        self._stopped = False
        self._notification_tasks: set[asyncio.Task] = set()
        self._state_task = None
        self._unsub_stop = None
        self._unsub_sync = None
        self._last_statistics_save = 0

    async def _save_control(self):
        await self.store.async_save(self.engine.export())

    async def async_load(self):
        data = await self.store.async_load()
        if data is not None:
            self.engine.restore(data)

    async def async_start(self):
        self._unsub_stop = self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._hass_stopping)
        self._last_clock = time.monotonic()
        self._unsub_tick = async_track_time_interval(
            self.hass, self.async_tick, timedelta(seconds=TICK_SECONDS)
        )
        self._subscribe_states()
        await self.async_tick()

    async def _hass_stopping(self, _event):
        self._unsub_stop = None
        await self.async_stop()

    async def async_stop(self):
        if self._stopped:
            return
        self._stopped = True
        if self._unsub_sync:
            self._unsub_sync()
            self._unsub_sync = None
        if self._unsub_stop:
            self._unsub_stop()
            self._unsub_stop = None
        if self._unsub_tick:
            self._unsub_tick()
            self._unsub_tick = None
        if self._unsub_states:
            self._unsub_states()
            self._unsub_states = None
        # A command already holding the lock may still enqueue notifications.
        # Drain that operation before collecting tasks, so none escape unload.
        async with self.lock:
            await self.store.async_save(self.engine.export())
        tasks = list(self._notification_tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    @callback
    def _subscribe_states(self):
        if self._unsub_states:
            self._unsub_states()
            self._unsub_states = None
        entities = {
            eid for z in self.engine.zones.values() for eid in z.contacts if eid != "binary_sensor.virtual"
        }
        if not self.engine.simulation:
            entities.update(
                eid
                for z in self.engine.zones.values()
                for eid in (z.thermostat, z.temperature_sensor, z.humidity_sensor, z.actuator, *z.references)
                if eid
            )
        if entities:
            self._unsub_states = async_track_state_change_event(
                self.hass, list(entities), self._state_changed
            )

    @callback
    def _state_changed(self, event):
        if not self._stopped and (self._state_task is None or self._state_task.done()):
            self._state_task = self.hass.async_create_task(self.async_tick())

    async def async_tick(self, _now=None):
        if self._stopped:
            return
        async with self.lock:
            if self._stopped:
                return
            await self._evaluate(self._clock_now())
            if not self.engine.simulation and self.engine.now - self._last_statistics_save >= 60:
                self.store.async_delay_save(self.engine.export, 2)
                self._last_statistics_save = self.engine.now
            self._schedule_sync()
            await self._flush_notifications()
            async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    def _clock_now(self):
        now = time.monotonic()
        elapsed = max(0, now - self._last_clock)
        self._last_clock = now
        return self.engine.now + elapsed

    @callback
    def _schedule_sync(self):
        if self._unsub_sync:
            self._unsub_sync()
            self._unsub_sync = None
        if (
            not self._stopped
            and self.engine.control
            and any(sync.pending is not None for sync in self.engine.sync.values())
        ):
            self._unsub_sync = async_call_later(self.hass, 1, self._poll_sync)

    @callback
    def _poll_sync(self, _now):
        self._unsub_sync = None
        self._state_changed(None)

    async def _publish_update(self):
        self.engine.revision += 1
        self._schedule_sync()
        self.store.async_delay_save(self.engine.export, 2)
        await self._flush_notifications()
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    def _read_simulation_contacts(self):
        for zid, z in self.engine.zones.items():
            if z.contacts and z.contacts != ("binary_sensor.virtual",):
                self.engine.inputs[zid]["contact_open"] = self.adapter.contact_state(z.contacts)

    def _validate_simulation_contacts(self, zone):
        if not zone.contacts or zone.contacts == ("binary_sensor.virtual",):
            return
        if set(zone.contacts) - {item["entity_id"] for item in self.adapter.contact_catalog()}:
            raise ValidationError("contacts")

    async def _evaluate(self, now):
        if self.engine.simulation:
            self._read_simulation_contacts()
        if self.runner is not None:
            await self.runner.cycle(now)
            return
        if not self.engine.simulation:
            for zid, config in self.engine.zones.items():
                try:
                    self.engine.inputs[zid] = self.adapter.read(config)
                except Exception:
                    _LOGGER.exception("Could not read monitored zone %s", zid)
                    self.engine.inputs[zid] = {
                        "wall_online": False,
                        "actuator_online": False,
                        "references": {},
                    }
        self.engine.tick(now)

    async def _flush_notifications(self):
        outbox, self.engine.outbox = self.engine.outbox, []
        if self.engine.simulation:
            # Simulated faults never cause real push notifications.
            return
        for notice in outbox:
            config = self.engine.zones.get(notice["zone_id"])
            if config is None:
                continue
            english = str(getattr(self.hass.config, "language", "de")).startswith("en")
            title = "Störung behoben" if notice["rule"] == "recovery" else notice["rule"]
            message = f"{config.name}: {title}. {_ISSUE_MESSAGES.get(notice['issue'], 'Bitte Live-Monitor prüfen.') if notice['rule'] != 'recovery' else ''}"
            if english:
                detail = (
                    "Issue resolved."
                    if notice["rule"] == "recovery"
                    else _EN_MESSAGES.get(notice["issue"], "Check the live monitor.")
                )
                message = f"{config.name} · {_EN_NAMES.get(title, title)}. {detail}"
            if notice["issue"] in ("window_open", "battery_low"):
                detail = (_EN_MESSAGES if english else _ISSUE_MESSAGES)[notice["issue"]]
                message = f"{config.name} · {detail} {notice.get('device', '')}"
            if notice.get("elapsed") is not None:
                message += f" {int(notice['elapsed'] / 60)} min."
            persistent_notification.async_create(
                self.hass,
                message,
                title="HeatZone Pilot",
                notification_id=f"{DOMAIN}_{notice['zone_id']}_{notice['issue']}"
                + (f"_{notice['entity_id']}" if "entity_id" in notice else ""),
            )
            for target in self.engine.notifications.targets:
                task = self.hass.async_create_task(self._deliver(target, message, notice["zone_id"]))
                self._notification_tasks.add(task)
                task.add_done_callback(self._notification_tasks.discard)

    async def _deliver(self, target, message, zone_id):
        try:
            async with asyncio.timeout(10):
                domain, service = target.split(".", 1)
                if self.hass.services.has_service(domain, service):
                    await self.hass.services.async_call(
                        domain, service, {"title": "HeatZone Pilot", "message": message}, blocking=True
                    )
                else:
                    await self.hass.services.async_call(
                        "notify",
                        "send_message",
                        {"entity_id": target, "message": message, "title": "HeatZone Pilot"},
                        blocking=True,
                    )
        except Exception:
            # Notification delivery runs outside the regulation lock and is bounded.
            _LOGGER.warning("A HeatZone Pilot notification could not be delivered")
            self.engine.event(zone_id, "notification_delivery_failed", "info")
            return False
        return True

    def snapshot(self):
        result = self.engine.snapshot()
        registry = er.async_get(self.hass)
        result["history_available"] = {"history", "recorder"} <= self.hass.config.components
        for zone in result["zones"]:
            zid = zone["config"]["id"]
            zone["history_entities"] = {}
            valve_entity = registry.async_get_entity_id("binary_sensor", DOMAIN, f"{zid}_valve_open")
            if valve_entity:
                zone["history_entities"]["opened"] = {"entity_id": valve_entity, "unit": None}
            for key, suffix in (("fault", "problem"), ("airing", "ventilation")):
                if key == "airing" and not self.engine.zones[zid].ventilation["enabled"]:
                    continue
                entity_id = registry.async_get_entity_id("binary_sensor", DOMAIN, f"{zid}_{suffix}")
                if entity_id:
                    zone["history_entities"][key] = {"entity_id": entity_id, "unit": None}
            for key, sensor in (
                ("temperature", "temperature"),
                ("target", "target"),
                ("effective", "effective_target"),
                ("blocked", "blocked"),
                ("filtered", "filtered"),
                ("wall", "wall"),
                ("humidity", "humidity"),
            ):
                entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{zid}_{sensor}")
                state = self.hass.states.get(entity_id) if entity_id else None
                if entity_id:
                    zone["history_entities"][key] = {
                        "entity_id": entity_id,
                        "unit": (
                            state.attributes.get("unit_of_measurement", "%" if key == "humidity" else "°C")
                            if state
                            else "%"
                            if key == "humidity"
                            else "°C"
                        ),
                    }
        result["catalog"] = (
            self.adapter.catalog()
            if not self.engine.simulation
            else {
                "contacts": self.adapter.contact_catalog(),
                "thermostats": [],
                "actuators": [],
                "sensors": [],
                "humidity_sensors": [],
                "notify_targets": [],
            }
        )
        return result

    async def _check_closed(self, zid, operation):
        if not self.engine.confirmed_closed(zid):
            raise ValidationError(f"disable_zone_before_{operation}")
        try:
            async with asyncio.timeout(5):
                result = await self.runner.actuator.actor_status(self.engine.zones[zid])
            if result.opened is False and not result.remaining:
                return
        except (DeviceError, TimeoutError):
            pass
        raise ValidationError(f"disable_zone_before_{operation}")

    async def _test_notification(self, revision):
        # Resolve recipients while locked. A slow notify service must never
        # delay a control cycle or wait on its own state change callback.
        async with self.lock:
            if self._stopped:
                raise ValidationError("integration_unloaded")
            if revision != self.engine.revision:
                raise ValidationError("configuration_changed_reload")
            if self.engine.simulation:
                self.engine.event(None, "test_notification", "info")
                return self.snapshot()
            if not self.engine.notifications.enabled:
                raise ValidationError("notifications_disabled")
            targets = tuple(self.engine.notifications.targets)
        message = "HeatZone Pilot · Test"
        persistent_notification.async_create(self.hass, message, title="HeatZone Pilot")
        results = await asyncio.gather(*(self._deliver(t, message, None) for t in targets))
        if not all(results):
            raise ValidationError("notification_delivery_failed")
        async with self.lock:
            self.engine.event(None, "test_notification", "info")
            return self.snapshot()

    async def async_command(self, action, payload, revision=None):
        if action == "test_notification":
            return await self._test_notification(revision)
        async with self.lock:
            if self._stopped:
                raise ValidationError("integration_unloaded")
            if action == "get":
                return self.snapshot()
            if revision != self.engine.revision:
                raise ValidationError("configuration_changed_reload")
            zones_changed = False
            if action == "import_config":
                staged = self.engine.imported(payload)
                if self.engine.simulation:
                    for zone in staged.zones.values():
                        self._validate_simulation_contacts(zone)
                    if staged.notifications.targets:
                        raise ValidationError("unknown_notification_target")
                else:
                    for zone in staged.zones.values():
                        self.adapter.validate(zone)
                    if set(staged.notifications.targets) - {
                        t["entity_id"] for t in self.adapter.catalog()["notify_targets"]
                    }:
                        raise ValidationError("unknown_notification_target")
                self.engine.__dict__.update(staged.__dict__)
                zones_changed = True
            elif action in ("vacation", "frost"):
                if not self.engine.controls_allowed or self.engine.paused:
                    raise ValidationError("hardware_writes_locked")
                if action == "vacation":
                    self.engine.set_vacation(payload)
                else:
                    self.engine.set_frost(payload)
            elif action == "save_zone":
                config = ZoneConfig.parse(payload, simulation=self.engine.simulation)
                if self.engine.simulation:
                    self._validate_simulation_contacts(config)
                else:
                    self.adapter.validate(config)
                if self.runner and config.id in self.engine.zones:
                    await self._check_closed(config.id, "edit")
                self.engine.put_zone(config.to_dict())
                registry = dr.async_get(self.hass)
                device = registry.async_get_device_by_identifier((DOMAIN, config.id), self.entry.entry_id)
                if device:
                    registry.async_update_device(device.id, name=config.name)
                zones_changed = True
            elif action == "delete_zone":
                zid = payload.get("zone_id")
                if self.runner and zid in self.engine.zones:
                    await self._check_closed(zid, "delete")
                self.engine.remove_zone(zid)
                if self.runner:
                    self.runner.faults.pop(zid, None)
                    self.runner._prepared.pop(zid, None)
                device = dr.async_get(self.hass).async_get_device_by_identifier(
                    (DOMAIN, zid), self.entry.entry_id
                )
                if device:
                    dr.async_get(self.hass).async_remove_device(device.id)
                zones_changed = True
            elif action == "ventilation":
                self.engine.set_ventilation(payload.get("zone_id"), payload.get("settings"))
            elif action == "target":
                # The last regular tick can be 30 seconds old. Start the
                # acknowledgement deadline at this request, not at that tick.
                self.engine.now = self._clock_now()
                self.engine.set_target(payload.get("zone_id"), payload.get("value"))
                if self.runner is not None:
                    try:
                        await self.runner.target(payload.get("zone_id"))
                    except DeviceError:
                        zid = payload.get("zone_id")
                        self.engine.event(zid, "setpoint_not_confirmed", "info")
                        self.engine.notify_zone(zid, self.engine.controllers[zid].state.last_renewed)
                        await self._publish_update()
                        raise
            elif action == "enable":
                self.engine.set_enabled(payload.get("zone_id"), payload.get("value"))
            elif action == "summer":
                if not self.engine.controls_allowed:
                    raise ValidationError("hardware_writes_locked")
                if self.engine.paused:
                    raise ValidationError("controller_paused")
                self.engine.summer = boolean(payload.get("value"), "summer")
                self.engine.event(None, "summer_on" if self.engine.summer else "summer_off")
            elif action == "notifications":
                config = NotificationConfig.parse(payload)
                available = {t["entity_id"] for t in self.adapter.catalog()["notify_targets"]}
                if set(config.targets) - available:
                    raise ValidationError("unknown_notification_target")
                self.engine.notifications = config
            elif action in ("simulation_input", "pause", "advance"):
                if not self.engine.simulation:
                    raise ValidationError("simulation_only")
                if action == "simulation_input":
                    self.engine.simulated_input(payload.get("zone_id"), payload.get("values"))
                elif action == "pause":
                    self.engine.paused = boolean(payload.get("value"), "paused")
                else:
                    self._read_simulation_contacts()
                    self.engine.advance(payload.get("seconds"))
            else:
                raise ValidationError("unknown_action")
            await self._evaluate(self._clock_now())
            if zones_changed:
                self._subscribe_states()
                async_dispatcher_send(self.hass, SIGNAL_ZONES)
            await self._publish_update()
            return self.snapshot()
