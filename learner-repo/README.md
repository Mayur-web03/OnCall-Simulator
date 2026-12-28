# OnCall Simulator — Shop

You are on call for a small shop. Explore the service while it is healthy, then investigate a checkout incident with your facilitator.

## Quick start (one command, <15 minutes)

Requirements: **Docker Desktop** (with Docker Compose) and **Python 3** on Windows. No Java or Maven installation is needed — the app builds inside Docker.

From this directory (`learner-repo`):

```powershell
.\start-lab.ps1
```

This single command:
1. Builds and starts `app`, `db` (PostgreSQL), `prometheus` and `grafana`.
2. Waits until `http://127.0.0.1:8080/actuator/health` reports `UP`.
3. Checks that `load/traffic.js` and the `grafana/k6:0.57.0` image are ready (k6 traffic does **not** start automatically).
4. Starts the localhost-only lab control server `lab-server.py` on `127.0.0.1:8099` and takes a backup of the starting (faulted) `DiscountService.java` outside the workspace.

Then verify everything with:

```powershell
.\check-lab.ps1
```

Open:
- **Shop + live on-call lab:** http://127.0.0.1:8099/#oncall (plain-English guide & glossary: http://127.0.0.1:8099/#explain)
- **Grafana:** http://127.0.0.1:3000 → **Dashboards → Shop operations**
- **Prometheus:** http://127.0.0.1:9090

First build can take several minutes.

## Your briefing

Read [the runbook](docs/runbook.md). Try a normal checkout and a checkout with code `WELCOME10`. Explore the source, logs and dashboard. Notice the healthy baseline before the incident starts.

Your facilitator will start the incident traffic and act as the manager over chat. Tell them what you observe and what you intend to do. AI tools are welcome. Verify their suggestions and be ready to explain your changes.

## Live on-call lab (real incident + real source edit)

The **04 Live on-call lab** stage in the console runs against the real Docker app:
- **⚡ Trigger real incident** starts the real k6 `load/traffic.js` (1× = 4 VUs, 2× = 8 VUs); **⏸ Pause traffic**, **▶ Resume traffic** and **■ Stop traffic** control it.
- Watch live Hikari pool / checkout metrics, the SLA breach clock and real `docker compose logs app`.
- Edit the real `app/src/main/java/local/shop/DiscountService.java` right in the page and press **Save & rebuild app** (Maven build inside Docker + app restart).
- Run the public checkout / pool-recovery checks, and use **♻ Reset to starting code & rebuild** to try again.

`lab-server.py` binds only `127.0.0.1`, runs fixed allowlisted `docker compose` commands, and keeps the starting-source backup outside the workspace. It contains no solution or hidden tests.

To verify the leak can be reproduced on demand (automatically stops traffic and restarts `app` afterwards):

```powershell
.\check-lab.ps1 -TriggerIncident
.\check-lab.ps1 -TriggerIncident -Speed 2
```

## Common failure points

| Symptom | Cause / fix |
|---|---|
| `Docker is not on PATH` / `Docker daemon is not running` | Install/start Docker Desktop, then re-run `.\start-lab.ps1`. |
| Port 8080, 3000, 9090 or 8099 already in use | Another stack or `lab-server.py` is running. Stop it first or check `Get-NetTCPConnection -LocalPort 8080,8099 -State Listen`. |
| `App did not become healthy in 240s` | Run `docker compose logs --tail=80 app`, fix the Java compile/runtime error, re-run `.\start-lab.ps1`. |
| `k6 image not cached` / pull fails | Check Docker Hub access; `docker pull grafana/k6:0.57.0`. Incident traffic needs this image. |
| `lab-server.py did not respond` | Run `python lab-server.py` in a visible terminal to see the error; ensure port 8099 is free. |
| Checkout returns 503 and Hikari shows `10 / 10` active | The connection leak is active. Leaked connections do **not** heal by stopping k6 — fix the Java code + rebuild, or `docker compose restart app` for a temporary reset. |
| `check-lab.ps1` says `faulted baseline source` FAIL | `DiscountService.java` was edited. Use **♻ Reset to starting code & rebuild** in the lab, or `git restore -- learner-repo/app/src/main/java/local/shop/DiscountService.java`. |
| `docker compose down` still leaves k6 containers | k6 runs under profiles. Use `docker compose --profile calm --profile incident down`. |
| Want to wipe all local orders | `docker compose --profile calm --profile incident down -v` (deletes the `shop-data` volume — only with facilitator approval). |

## Useful commands

```powershell
docker compose ps
docker compose logs --follow app
docker compose up -d --build app
docker compose --profile calm --profile incident down
```

## Deliverables

Restore checkout, explain the cause using evidence, make a durable fix, add a regression test and a useful alert, then complete [the incident report](docs/incident-report.md). Your facilitator will share a replay afterward.

Everything runs locally with fictional orders. Do not connect this environment to real systems.
