# ZIP quick start & low-effort crash exploration

No Git, Java or Maven needed. Everything runs in Docker on your own machine with fictional orders.

## 1. Download the project as a ZIP

1. Pick the ZIP you want (no Git or branch switching needed):
   - **Starting state with the real connection leak (recommended to see the crash):** https://github.com/Mayur-web03/OnCall-Simulator/archive/9ed3ace.zip
   - **Latest `main` with everything merged (includes the durable fix):** https://github.com/Mayur-web03/OnCall-Simulator/archive/refs/heads/main.zip — or open https://github.com/Mayur-web03/OnCall-Simulator and click **Code → Download ZIP**.
2. Extract to a short path without spaces, e.g. `C:\breakfix`.
3. Open the `learner-repo` folder inside the extracted folder (`BreakFix-9ed3ace\learner-repo` or `BreakFix-main\learner-repo`) in PowerShell.

> Windows tip: downloaded ZIPs are sometimes blocked by the execution policy. If `.\start-lab.ps1` says *"running scripts is disabled"*, run `powershell -ExecutionPolicy Bypass -File .\start-lab.ps1` instead.

## 2. Start it (two commands)

Prerequisites: **Docker Desktop** running and **Python 3** on PATH.

```powershell
.\start-lab.ps1
.\check-lab.ps1
```

`start-lab.ps1` builds the app, database, Prometheus and Grafana, waits for health, then starts the localhost-only lab control server on port 8099. The first build takes a few minutes.

Open in your browser:
- **Shop + live on-call lab:** http://127.0.0.1:8099/#oncall
- **Plain-English guide & glossary:** http://127.0.0.1:8099/#explain
- **Grafana:** http://127.0.0.1:3000 → **Dashboards → Shop operations**
- **Prometheus:** http://127.0.0.1:9090

## 3. Small effort: understand and explore a real crash

Use the **starting-state ZIP (`BreakFix-9ed3ace`)** for this. Follow the 5 tiny steps on the **04 Live on-call lab** page — no need to read all the source first.

1. **Baseline (30s):** place one normal checkout and one with `WELCOME10`. Notice `Hikari active` stays near `0 / 10` and no orders fail.
2. **Crash it (1 click):** press **⚡ Trigger real incident**. Real k6 traffic (4 virtual users) starts hitting checkout with ~1% expired discount codes. Wait ~1 minute.
3. **Watch three signals:**
   - `Hikari active` climbs to `10 / 10` (every DB connection is borrowed and never returned),
   - `Pending threads` rises (customers waiting for a free connection),
   - `Failed checkouts` / HTTP 503 and the SLA breach clock appear; Grafana shows **Failed checkouts** and **Estimated lost revenue**. Read **↻ Refresh logs** for real warnings.
4. **Get the one-line cause:** `DiscountService.percentage()` borrows a DB connection *before* checking the discount code, and returns early on invalid codes without closing it. Each expired code leaks one connection; after 10 leaks the pool is exhausted and checkout returns 503. Stopping traffic does **not** heal leaked connections — the code (or a restart) must release them.
5. **Fix and prove recovery:** on the same page, replace `DiscountService.java` with the fixed version (`try (Connection connection = dataSource.getConnection())` wrapping the whole method), press **Save & rebuild app**, **leave traffic running**, then press **Run checks on live backend**. Failures stay 0 and active connections drop back near zero.

Already downloaded `main` and want to see the crash? Either grab the starting-state ZIP as above, or (with Git) restore the starting Java file once:

```powershell
git show 9ed3ace:learner-repo/app/src/main/java/local/shop/DiscountService.java > app\src\main\java\local\shop\DiscountService.java
docker compose up -d --build app
```

## 4. Want even less effort?

- **Automated reproduction:** `.\check-lab.ps1 -TriggerIncident` (or `-Speed 2` for 8 virtual users) runs the incident and cleans up traffic/app afterward.
- **No Docker sandbox:** open http://127.0.0.1:8099/practice.html (or `practice.html?challenge=1`) to play with traffic, database latency and connection behavior in a local model.
- **Keep notes:** `python log.py "what you did or saw"` appends to `incident-log.csv` for the replay.

Everything is local and fictional — no real systems or real orders.
