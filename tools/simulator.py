"""Local, in-memory simulator running the exact packaged domain and frontend.

No Home Assistant credentials, no device discovery, no outbound networking.
Bind to loopback only. State is discarded when this process stops.
"""

from __future__ import annotations

import argparse
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock

from domain_loader import COMPONENT, load

Engine = load("engine").Engine
ValidationError = load("core").ValidationError
boolean = load("core").boolean
NotificationConfig = load("notifications").NotificationConfig


class Simulator:
    def __init__(self):
        self.engine = Engine(simulation=True)
        self.lock = Lock()

    def snapshot(self):
        data = self.engine.snapshot()
        data["catalog"] = {"thermostats": [], "actuators": [], "sensors": [], "notify_targets": []}
        data["catalog"]["humidity_sensors"] = []
        return data

    def command(self, msg):
        action = msg.get("action")
        payload = msg.get("payload", {})
        with self.lock:
            e = self.engine
            if action == "get":
                return self.snapshot()
            if msg.get("revision") != e.revision:
                raise ValidationError("configuration_changed_reload")
            if not isinstance(payload, dict):
                raise ValidationError("payload")
            if action == "save_zone":
                e.put_zone(payload)
            elif action == "delete_zone":
                e.remove_zone(payload.get("zone_id"))
            elif action == "ventilation":
                e.set_ventilation(payload.get("zone_id"), payload.get("settings"))
            elif action == "target":
                e.set_target(payload.get("zone_id"), payload.get("value"))
            elif action == "enable":
                e.set_enabled(payload.get("zone_id"), payload.get("value"))
            elif action == "frost":
                e.set_frost(payload)
            elif action == "vacation":
                e.set_vacation(payload)
            elif action == "import_config":
                staged = e.imported(payload)
                if staged.notifications.targets:
                    raise ValidationError("simulator_has_no_real_notification_targets")
                e.__dict__.update(staged.__dict__)
            elif action == "summer":
                if e.paused:
                    raise ValidationError("controller_paused")
                e.summer = boolean(payload.get("value"), "summer")
            elif action == "notifications":
                config = NotificationConfig.parse(payload)
                if config.targets:
                    raise ValidationError("simulator_has_no_real_notification_targets")
                e.notifications = config
            elif action == "simulation_input":
                e.simulated_input(payload.get("zone_id"), payload.get("values"))
            elif action == "pause":
                e.paused = boolean(payload.get("value"), "paused")
            elif action == "advance":
                e.advance(payload.get("seconds"))
            elif action == "test_notification":
                e.event(None, "test_notification")
            else:
                raise ValidationError("unknown_action")
            e.revision += 1
            e.tick(e.now)
            e.outbox.clear()
            return self.snapshot()


def create_server(port=7084):
    simulator, token = Simulator(), secrets.token_urlsafe(32)
    assets = COMPONENT / "frontend"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            pass

        def send(self, status, body, mime="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' blob:; object-src 'none'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                page = f"""<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HeatZone Pilot · Lokaler Simulator</title><style>body{{margin:0}}button#theme{{position:fixed;bottom:15px;right:18px;z-index:3;border:1px solid #8890a6;border-radius:24px;padding:10px 15px;background:#fff;color:#202735}}body.dark{{--primary-background-color:#131521;--card-background-color:#1e2231;--primary-text-color:#e9edf7;--secondary-text-color:#9ea8bf;--divider-color:#32394b;--primary-color:#a8b7ff;--text-primary-color:#151b30;--error-color:#ff929b}}</style><heatzone-pilot-panel></heatzone-pilot-panel><button id="theme" aria-label="Farbschema wechseln">Hell / Dunkel</button><script type="module">import '/panel.js';const p=document.querySelector('heatzone-pilot-panel');p.hass={{language:'de',callWS:async(msg)=>{{const r=await fetch('/api/request',{{method:'POST',headers:{{'Content-Type':'application/json','X-HZP-Simulator':{json.dumps(token)}}},body:JSON.stringify(msg)}});const result=await r.json();if(!r.ok)throw new Error(result.error);return result;}}}};document.querySelector('#theme').onclick=()=>document.body.classList.toggle('dark');</script></html>"""
                self.send(200, page.encode(), "text/html; charset=utf-8")
            elif self.path in (
                "/panel.js",
                "/model.js",
                "/panel.css",
                "/insights.js",
                "/history.js",
                "/ventilation.js",
            ):
                name = self.path[1:]
                self.send(
                    200,
                    (assets / name).read_bytes(),
                    "text/css" if name.endswith(".css") else "text/javascript",
                )
            else:
                self.send(404, b'{"error":"not_found"}')

        def do_POST(self):
            # No CORS, only same-origin JSON requests with an unguessable token.
            host = self.headers.get("Host", "")
            if self.path != "/api/request" or self.headers.get("X-HZP-Simulator") != token:
                self.send(403, b'{"error":"forbidden"}')
                return
            origin = self.headers.get("Origin")
            if origin and origin not in (
                f"http://127.0.0.1:{server.server_port}",
                f"http://localhost:{server.server_port}",
            ):
                self.send(403, b'{"error":"origin"}')
                return
            if host not in (f"127.0.0.1:{server.server_port}", f"localhost:{server.server_port}"):
                self.send(403, b'{"error":"host"}')
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 65536:
                    raise ValidationError("request_size")
                msg = json.loads(self.rfile.read(length))
                if not isinstance(msg, dict):
                    raise ValidationError("request")
                result = simulator.command(msg)
            except (ValidationError, ValueError, KeyError, TypeError) as err:
                self.send(400, json.dumps({"error": str(err)}).encode())
            else:
                self.send(200, json.dumps(result, allow_nan=False).encode())

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=7084)
    args = parser.parse_args()
    server = create_server(args.port)
    print(f"HeatZone Pilot simulator: http://127.0.0.1:{server.server_port} (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
