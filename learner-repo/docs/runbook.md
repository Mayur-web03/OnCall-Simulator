# Shop runbook

## Service overview

Customers browse products and submit checkout requests to the shop API. The API stores orders in PostgreSQL. Prometheus collects application metrics and Grafana displays them.

## First checks

1. Confirm the shop page and health endpoint respond.
2. Review checkout outcomes and recent request rates in Grafana.
3. Read recent application logs with `docker compose logs --since 10m app`.
4. Check the database container status with `docker compose ps`.

## During an incident

Keep a short timeline. Tell the incident manager what customers see, what you know, and what you plan to check next. Verify recovery using a successful checkout and the outcome metrics. Record any changes you make.

From the `learner-repo` directory, record actions, observations, evidence and manager updates with `python log.py "what you did or saw"`. Include the evidence or a reference to it in the note. The log is written to `incident-log.csv` on disk and survives application restarts. Its timestamps use local time, so record the time zone for the replay.

The facilitator's session start command sets the Grafana dashboard range from incident start to now. If starting traffic manually, set that range in Grafana yourself. Review Failed checkouts, App restarts and Estimated lost revenue (estimate). Revenue uses an assumed $12 average order value and is approximate. Prometheus `increase()` counts are approximate, especially around restarts. If there are no samples, check the scrape target and metric names at `/actuator/prometheus` before interpreting zero as healthy traffic.

## Local operations

Use `docker compose restart app` to restart the application. Rebuild after editing Java with `docker compose up -d --build app`. Ask the facilitator before stopping the traffic generator. The runbook does not cover every failure.
