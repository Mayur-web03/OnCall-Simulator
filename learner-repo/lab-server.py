"""Local on-call lab control server (127.0.0.1:8099).

Serves the learner console, proxies /api/* and /actuator/* to the running Spring
shop on 127.0.0.1:8080, and exposes fixed, allowlisted lab controls:
  GET  /lab/status          live health, metrics, traffic mode
  POST /lab/incident        start real k6 incident traffic ({"speed": 1|2})
  POST /lab/speed           switch 1x / 2x traffic (2x = second k6 container, 8 VUs)
  POST /lab/pause           pause traffic (keep selected speed)
  POST /lab/resume          resume traffic at selected speed
  POST /lab/stop            stop traffic
  GET  /lab/source          read app/src/main/java/local/shop/DiscountService.java
  PUT  /lab/source          save edited source (backup kept outside the workspace)
  POST /lab/deploy          rebuild + restart app with docker compose
  GET  /lab/logs            recent real app logs
  POST /lab/check           transparent public checkout / pool-recovery checks
  POST /lab/restore         restore the original starting source from backup

No solutions, hidden tests or diagnostic hints are included. Only localhost is bound.
"""
import http.server
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "app/src/main/resources/static"
BACKEND = "http://127.0.0.1:8080"
SOURCE = ROOT / "app/src/main/java/local/shop/DiscountService.java"
BACKUP_DIR = Path(os.environ.get("TEMP", "/tmp")) / "oncall-lab-backup"
BACKUP = BACKUP_DIR / "DiscountService.starting.java"
TRAFFIC_STATE = BACKUP_DIR / "traffic-state.json"
TWOX_NAME = "oncall-shop-incident-traffic-2x"
NETWORK = "oncall-shop_default"
K6_IMAGE = "grafana/k6:0.57.0"
COMPOSE = ["docker", "compose", "-f", str(ROOT / "docker-compose.yml")]
BUSY = threading.Event()
MAX_SOURCE = 64 * 1024


def run(args, timeout=180):
    p = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=timeout)
    return p.returncode, (p.stdout + "\n" + p.stderr).strip()


def json_req(path, body=None, method="GET", timeout=4):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode()
        return r.status, (json.loads(raw) if raw else {})


def metric(name, tag=None):
    try:
        url = BACKEND + "/actuator/metrics/" + name + (("?tag=" + tag) if tag else "")
        _, data = json_req(url)
        return data["measurements"][0]["value"]
    except Exception:
        return 0


def health():
    try:
        _, data = json_req(BACKEND + "/actuator/health", timeout=3)
        return data.get("status", "UNKNOWN")
    except urllib.error.HTTPError as e:
        return f"DEGRADED (HTTP {e.code})" if e.code >= 500 else f"HTTP {e.code}"
    except Exception:
        return "UNREACHABLE"


_TRAFFIC_CACHE = {"at": 0, "mode": "stopped"}


def load_traffic_state():
    try:
        data = json.loads(TRAFFIC_STATE.read_text(encoding="utf-8"))
        return {"speed": 2 if data.get("speed") == 2 else 1, "paused": bool(data.get("paused"))}
    except Exception:
        return {"speed": 1, "paused": False}


def save_traffic_state(speed=None, paused=None):
    st = load_traffic_state()
    if speed is not None:
        st["speed"] = 2 if speed == 2 else 1
    if paused is not None:
        st["paused"] = bool(paused)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    TRAFFIC_STATE.write_text(json.dumps(st), encoding="utf-8")
    return st


def twox_running():
    code, out = run(["docker", "ps", "--filter", "name=" + TWOX_NAME,
                     "--filter", "status=running", "--format", "{{.Names}}"], 15)
    return code == 0 and TWOX_NAME in out


def start_twox():
    if twox_running():
        return True, "2x k6 container already running"
    return run(["docker", "run", "-d", "--name", TWOX_NAME, "--network", NETWORK,
                "-v", str(ROOT / "load") + ":/scripts:ro", "-e", "MODE=incident",
                K6_IMAGE, "run", "/scripts/traffic.js"], 90)


def stop_twox():
    return run(["docker", "rm", "-f", TWOX_NAME], 30)


def traffic_mode():
    now = time.time()
    if now - _TRAFFIC_CACHE["at"] < 2.5:
        return _TRAFFIC_CACHE["mode"]
    code, out = run(COMPOSE + ["--profile", "incident", "--profile", "calm", "ps", "--format", "json"], 25)
    names = []
    if code == 0:
        for line in out.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                c = json.loads(line)
            except Exception:
                continue
            if c.get("State") == "running":
                names.append(c.get("Service", ""))
    if "incident-traffic" in names:
        mode = "incident 2x" if twox_running() else "incident 1x"
    elif "traffic" in names:
        mode = "calm"
    elif load_traffic_state()["paused"]:
        mode = "paused"
    else:
        mode = "stopped"
    _TRAFFIC_CACHE.update(at=now, mode=mode)
    return mode


def clear_traffic_cache():
    _TRAFFIC_CACHE.update(at=0, mode="stopped")


def start_incident(speed):
    run(COMPOSE + ["--profile", "calm", "stop", "traffic"], 40)
    run(COMPOSE + ["rm", "-f", "traffic"], 40)
    stop_twox()
    code, out = run(COMPOSE + ["--profile", "incident", "up", "-d", "incident-traffic"], 90)
    extra = ""
    if code == 0 and speed == 2:
        c2, o2 = start_twox()
        extra = "\n2x traffic: " + ("started (8 VUs total)" if c2 == 0 else o2[-400:])
    save_traffic_state(speed=speed, paused=False)
    clear_traffic_cache()
    return code == 0, out[-1500:] + extra


def stop_traffic(paused=False):
    c1, o1 = run(COMPOSE + ["--profile", "incident", "stop", "incident-traffic"], 40)
    run(COMPOSE + ["rm", "-f", "incident-traffic"], 40)
    c2, o2 = stop_twox()
    save_traffic_state(paused=paused)
    clear_traffic_cache()
    return (c1 == 0 and c2 == 0), ((o1 + "\n" + o2)[-1000:])


def set_speed(speed):
    speed = 2 if speed == 2 else 1
    save_traffic_state(speed=speed)
    mode = traffic_mode()
    if mode.startswith("incident"):
        if speed == 2:
            code, out = start_twox()
            msg = "Switched to 2x (8 VUs total)" if code == 0 else out[-400:]
        else:
            code, out = stop_twox()
            msg = "Switched to 1x (4 VUs)" if code == 0 else out[-400:]
        clear_traffic_cache()
        return {"ok": code == 0, "traffic": traffic_mode(), "speed": speed, "message": msg}
    return {"ok": True, "traffic": mode, "speed": speed,
            "message": f"Speed {speed}x saved for the next incident / resume"}


def status():
    st = {"health": health(), "traffic": traffic_mode(), "buildBusy": BUSY.is_set(),
          "speed": load_traffic_state()["speed"],
          "backupExists": BACKUP.is_file(), "sourcePath": str(SOURCE.relative_to(ROOT)).replace("\\", "/")}
    for key, name, tag in [("active", "hikaricp.connections.active", None),
                           ("pending", "hikaricp.connections.pending", None),
                           ("success", "shop.checkout", "outcome:success"),
                           ("failure", "shop.checkout", "outcome:failure")]:
        st[key] = metric(name, tag)
    for key, path in [("activity", "/api/activity"), ("summary", "/api/summary")]:
        try:
            _, st[key] = json_req(BACKEND + path, timeout=3)
        except Exception:
            st[key] = None
    try:
        st["sourceModifiedAt"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(SOURCE.stat().st_mtime))
    except Exception:
        st["sourceModifiedAt"] = None
    return st


def ensure_backup():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    if not BACKUP.is_file():
        shutil.copy2(SOURCE, BACKUP)


def public_checks():
    """Transparent public behaviour checks described in the runbook (not hidden tests)."""
    base = metric("hikaricp.connections.active")
    results = []
    try:
        code, body = json_req(BACKEND + "/api/checkout", {"productId": 1, "code": "WELCOME10"}, "POST")
        results.append({"name": "WELCOME10 total 1080 cents", "pass": code == 200 and body.get("totalCents") == 1080,
                        "detail": f"HTTP {code}, totalCents={body.get('totalCents')}"})
    except Exception as e:
        results.append({"name": "WELCOME10 total 1080 cents", "pass": False, "detail": str(e)})

    invalid_ok, invalid_fail, last_detail = 0, 0, ""
    for _ in range(20):
        try:
            code, body = json_req(BACKEND + "/api/checkout", {"productId": 1, "code": "EXPIRED"}, "POST")
            if code == 200 and body.get("totalCents") == 1200:
                invalid_ok += 1
            else:
                invalid_fail += 1
                last_detail = f"HTTP {code}, totalCents={body.get('totalCents')}"
        except Exception as e:
            invalid_fail += 1
            last_detail = str(e)
    results.append({"name": "20 invalid-code checkouts return 1200 cents", "pass": invalid_fail == 0,
                    "detail": f"{invalid_ok}/20 OK, {invalid_fail} failed" + (f" ({last_detail})" if last_detail else "")})

    time.sleep(1)
    after = metric("hikaricp.connections.active")
    results.append({"name": "Active connections return to baseline", "pass": after <= base + 1,
                    "detail": f"baseline={base}, after={after}"})

    try:
        code, body = json_req(BACKEND + "/api/checkout", {"productId": 1, "code": ""}, "POST")
        results.append({"name": "Valid checkout after load", "pass": code == 200 and body.get("totalCents") == 1200,
                        "detail": f"HTTP {code}, totalCents={body.get('totalCents')}"})
    except Exception as e:
        results.append({"name": "Valid checkout after load", "pass": False, "detail": str(e)})
    return {"pass": all(r["pass"] for r in results), "checks": results}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[lab] " + (fmt % args), flush=True)

    def send_json(self, obj, status=200):
        raw = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_SOURCE + 4096:
            raise ValueError("Request too large")
        return self.rfile.read(n).decode("utf-8") if n else ""

    def _proxy(self):
        data = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or None
        req = urllib.request.Request(BACKEND + self.path, data=data, method=self.command,
                                     headers={k: v for k, v in self.headers.items()
                                              if k.lower() in ("content-type", "accept")})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw, status, ctype = resp.read(), resp.status, resp.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as e:
            raw, status, ctype = e.read(), e.code, e.headers.get("Content-Type", "application/json")
        except Exception as e:
            return self.send_json({"error": "Shop backend unavailable", "detail": str(e)}, 503)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path.startswith("/api/") or path.startswith("/actuator/"):
            return self._proxy()
        if path == "/lab/status":
            return self.send_json(status())
        if path == "/lab/source":
            return self.send_json({"source": SOURCE.read_text(encoding="utf-8"),
                                   "path": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
                                   "backupExists": BACKUP.is_file(),
                                   "modifiedAt": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(SOURCE.stat().st_mtime))})
        if path == "/lab/logs":
            code, out = run(COMPOSE + ["logs", "--tail=90", "app"], 30)
            return self.send_json({"ok": code == 0, "logs": out[-8000:]})
        if path == "/favicon.ico":
            self.send_response(204); self.end_headers(); return
        target = (STATIC / ("index.html" if path in ("/", "") else path.lstrip("/"))).resolve()
        if not str(target).startswith(str(STATIC.resolve())) or not target.is_file():
            return self.send_error(404)
        raw = target.read_bytes()
        ctype = "text/html; charset=utf-8" if target.suffix == ".html" else "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_PUT(self):
        if self.path.split("?", 1)[0] != "/lab/source":
            return self.send_error(404)
        try:
            data = json.loads(self.body())
            src = data.get("source", "")
            if not isinstance(src, str) or len(src) > MAX_SOURCE or "package local.shop;" not in src:
                return self.send_json({"error": "Invalid source (max 64 KB, must be package local.shop)"}, 400)
            ensure_backup()
            SOURCE.write_text(src, encoding="utf-8")
            return self.send_json({"saved": True, "bytes": len(src), "backupExists": BACKUP.is_file()})
        except Exception as e:
            return self.send_json({"error": str(e)}, 400)

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            if path == "/lab/incident":
                try:
                    speed = json.loads(self.body() or "{}").get("speed", load_traffic_state()["speed"])
                except Exception:
                    speed = load_traffic_state()["speed"]
                ok, out = start_incident(speed)
                return self.send_json({"ok": ok, "traffic": traffic_mode(), "speed": load_traffic_state()["speed"],
                                       "output": out[-2000:]})
            if path == "/lab/speed":
                speed = json.loads(self.body() or "{}").get("speed", 1)
                return self.send_json(set_speed(speed))
            if path == "/lab/pause":
                ok, out = stop_traffic(paused=True)
                return self.send_json({"ok": ok, "traffic": traffic_mode(), "paused": True, "output": out[-1000:]})
            if path == "/lab/resume":
                ok, out = start_incident(load_traffic_state()["speed"])
                return self.send_json({"ok": ok, "traffic": traffic_mode(),
                                       "speed": load_traffic_state()["speed"], "output": out[-1500:]})
            if path == "/lab/stop":
                ok, out = stop_traffic(paused=False)
                return self.send_json({"ok": ok, "traffic": traffic_mode(), "output": out[-1000:]})
            if path == "/lab/deploy":
                if BUSY.is_set():
                    return self.send_json({"ok": False, "error": "A build is already running"}, 409)
                BUSY.set()
                try:
                    code, out = run(COMPOSE + ["up", "-d", "--build", "app"], 240)
                    ready = False
                    for _ in range(30):
                        if health() == "UP":
                            ready = True
                            break
                        time.sleep(3)
                    return self.send_json({"ok": code == 0 and ready, "buildCode": code, "health": health(),
                                           "output": out[-4000:]})
                finally:
                    BUSY.clear()
            if path == "/lab/check":
                return self.send_json(public_checks())
            if path == "/lab/restore":
                if not BACKUP.is_file():
                    return self.send_json({"ok": False, "error": "No starting-code backup found"}, 400)
                SOURCE.write_text(BACKUP.read_text(encoding="utf-8"), encoding="utf-8")
                return self.send_json({"ok": True, "restored": True})
            return self.send_error(404)
        except Exception as e:
            return self.send_json({"ok": False, "error": str(e)}, 500)


def main():
    ensure_backup()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 8099), Handler)
    print("Live on-call lab: http://127.0.0.1:8099  ->  shop backend " + BACKEND, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
