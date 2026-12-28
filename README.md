# OnCall Simulator builder workspace

The project contains two separate distributions.

- [learner-repo](learner-repo/README.md) contains the shop, monitoring, briefing and runbook.
- [facilitator-repo](facilitator-repo/README.md) contains private scenario instructions and verification materials.

Share only the learner-repo directory. The workspace root and facilitator-repo contain answers.

## Distributions and packaging

| Distribution | Contents | Audience |
|---|---|---|
| `learner-repo/` | Spring Boot shop, Docker Compose stack, k6 traffic, Prometheus + Grafana, shop console with live on-call lab, what-if practice lab, runbook and ZIP crash guide | **Learners — share this only** |
| `facilitator-repo/` | Scenario spec, session runner (`session.py`), hidden verifier, reference solution, replay template and hand-off guide | Facilitators / builders (private) |
| Workspace root | This builder README, both distributions and git history | Builders (private) |

When handing off, package **only** the `learner-repo` folder (for example `Compress-Archive learner-repo\* learner-repo.zip`). Never zip the workspace root or include `facilitator-repo`.

Ready-to-share learner ZIPs (no Git required):
- Starting state with the real connection leak (best for exploring the crash): https://github.com/Mayur-web03/OnCall-Simulator/archive/9ed3ace.zip
- Latest `main` with everything merged (includes the durable fix): https://github.com/Mayur-web03/OnCall-Simulator/archive/refs/heads/main.zip

## System architecture

```mermaid
flowchart LR
  subgraph Browser["Learner browser"]
    UI["Shop console + 04 Live on-call lab<br/>index.html · practice.html"]
  end

  subgraph Host["Local host (127.0.0.1)"]
    LAB["lab-server.py :8099<br/>static console · /api and /actuator proxy<br/>allowlisted controls · source backup"]
    SCRIPTS["start-lab.ps1 · check-lab.ps1 · log.py"]
  end

  subgraph Docker["Docker Compose: oncall-shop"]
    K6["traffic / incident-traffic<br/>k6 load/traffic.js<br/>profiles: calm · incident"]
    APP["app :8080<br/>Spring Boot shop<br/>ShopController · DiscountService"]
    DB[("db :5432<br/>PostgreSQL 16<br/>shop-data volume")]
    PROM["prometheus :9090<br/>scrapes /actuator/prometheus<br/>alerts.yml"]
    GRAF["grafana :3000<br/>provisioned shop.json dashboard"]
  end

  UI -->|console pages & lab API| LAB
  LAB -->|proxy /api/*, /actuator/*| APP
  SCRIPTS -->|start / verify / log| LAB
  K6 -->|checkout load| APP
  APP <-->|JDBC · Hikari pool of 10| DB
  PROM -->|5s scrape| APP
  GRAF -->|PromQL| PROM
  LAB -->|poll metrics & logs, run checks,<br/>save source + Docker rebuild| APP
```

### Flow of a session

1. **Healthy baseline:** `start-lab.ps1` brings up `db`, `app`, `prometheus` and `grafana`, waits for `/actuator/health = UP`, then starts `lab-server.py` on `127.0.0.1:8099`. The browser talks to `lab-server.py`, which serves the console and proxies `/api/*` and `/actuator/*` to the Spring app. A normal checkout and one with `WELCOME10` establish the baseline.
2. **Incident traffic:** k6 (`load/traffic.js`) runs under the `calm` or `incident` Compose profile. In incident mode ~1% of requests use an expired discount code. `DiscountService.percentage()` borrows a DB connection *before* checking the code and returns early without closing it on the invalid-code path. After 10 leaked connections the Hikari pool is exhausted, requests queue (pending threads rise), and checkout returns HTTP 503.
3. **Evidence:** Prometheus scrapes `app:8080/actuator/prometheus` every 5 seconds and evaluates `alerts.yml` (`CheckoutFailures`). Grafana renders the provisioned `shop.json` dashboard: Hikari active/pending connections, checkout rates, failed checkouts, app restarts and estimated lost revenue. The console's **04 Live on-call lab** adds live KPIs, a canvas chart, SLA breach clock and real `docker compose logs app`.
4. **Repair loop:** the lab controls are fixed, allowlisted commands only (`/lab/incident`, `/lab/speed`, `/lab/pause`, `/lab/resume`, `/lab/stop`, `/lab/source`, `/lab/deploy`, `/lab/logs`, `/lab/check`, `/lab/restore`). Editing `DiscountService.java` in the page writes to disk, runs a Maven build inside Docker and restarts `app`; a backup of the starting source lives outside the workspace so the lab can be reset.
5. **Recovery:** return every borrowed connection with `try (Connection connection = dataSource.getConnection())`, keep traffic running, and prove recovery using the public checks and the dashboard (0 failures, active connections near zero).

| Component | Address | Role |
|---|---|---|
| `lab-server.py` | `127.0.0.1:8099` | Console host, API proxy, allowlisted lab control, starting-source backup |
| `app` (Spring Boot) | `127.0.0.1:8080` | Checkout API, `/actuator/health`, `/actuator/prometheus` |
| `db` (PostgreSQL 16) | container `db:5432` | Products/orders; `max_connections=40`; persisted in `shop-data` |
| `traffic` / `incident-traffic` (k6) | Compose profiles `calm` / `incident` | Generates valid orders and ~1% expired codes in incident mode |
| `prometheus` | `127.0.0.1:9090` | Metrics scraping and alert rules |
| `grafana` | `127.0.0.1:3000` | Provisioned **Shop operations** dashboard (`shop.json`) |
| `practice.html` | via `:8099` | Local what-if model + guided crash challenge, no Docker needed |

## Local validation

Start the shop following the [learner README](learner-repo/README.md) (`.\start-lab.ps1`, then `.\check-lab.ps1`). Docker Desktop with Docker Compose and Python 3 are required for the full simulation; no local Java or Maven installation is needed because the app builds inside Docker. The [ZIP quick start and low-effort crash walkthrough](learner-repo/docs/zip-and-crash-guide.md) describes the shortest path to see a real 503 crash and verify a repair.

For automated incident reproduction from `learner-repo`:

```powershell
.\check-lab.ps1 -TriggerIncident
.\check-lab.ps1 -TriggerIncident -Speed 2
```

## Handoff

See the private [handoff guide](facilitator-repo/hand-off-guide.md) for the learner journey, scenario explanation and storage considerations. Share only learner-repo with learners.

Storage notes for the builder:
- The `shop-data` Docker volume keeps local orders; `docker compose --profile calm --profile incident down -v` deletes it (only with facilitator approval).
- `incident-log.csv` (written by `log.py`) and `session.json` (written by `facilitator-repo/session.py`) store local timelines; preserve them before resetting a session.
- `lab-server.py` keeps its starting-source backup and traffic state under `%TEMP%\oncall-lab-backup`, outside the learner workspace.
