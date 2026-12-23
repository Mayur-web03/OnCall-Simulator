# OnCall Simulator · Shop

You are on call for a small shop. Explore the service while it is healthy, then investigate a checkout incident with your facilitator.

## Start locally

Install Docker Desktop with Docker Compose. From this directory run:

```sh
docker compose up -d --build db app prometheus grafana
docker compose --profile calm up -d traffic
```

Open the [shop console](http://localhost:8080) and [Grafana](http://localhost:3000). In Grafana open **Dashboards → Shop operations**. [Prometheus](http://localhost:9090) provides raw metrics and alert state. Startup may take several minutes on the first build.

## Your briefing

Read [the runbook](docs/runbook.md). Try a normal checkout and a checkout with code WELCOME10. Explore the source, logs and dashboard. Notice the healthy baseline before the incident starts.

Your facilitator will start the incident traffic and act as the manager over chat. Tell them what you observe and what you intend to do. AI tools are welcome. Verify their suggestions and be ready to explain your changes.

## Useful commands

```sh
docker compose ps
docker compose logs --follow app
docker compose up -d --build app
docker compose --profile calm --profile incident down
```

The last command stops the environment and retains order data. To reset all local orders, use `docker compose --profile calm --profile incident down -v` when your facilitator confirms the session is over.

## Deliverables

Restore checkout, explain the cause using evidence, make a durable fix, add a regression test and a useful alert, then complete [the incident report](docs/incident-report.md). Your facilitator will share a replay afterward.

Everything runs locally with fictional orders. Do not connect this environment to real systems.
