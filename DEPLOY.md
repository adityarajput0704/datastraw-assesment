# Deploy to Render

1. Push the repository to GitHub.
2. In Render, choose **New +** and create a **Web Service** from the repository. Render detects `render.yaml` and builds the Docker image. The service uses Singapore, checks `/health`, and deploys on every push.
3. Confirm the environment variables from `.env.example` in the Render service settings. Render supplies `PORT`; set `SEED_ON_STARTUP=true`, `SOLVER_TIME_LIMIT_SECONDS=20`, and `TZ=Asia/Kolkata`. No application secret is required to start.
4. Open the service URL and allow the first start to seed the sample database and prepare the next month's plan.

## Persistent database

The default SQLite database is stored in the container filesystem and resets when Render replaces the instance. For persistence, create a Neon PostgreSQL database and set `DATABASE_URL` to its connection URL. The application accepts `postgres://`, `postgresql://`, and `postgresql+psycopg2://` URLs.

## Smoke test

From a machine with Python 3 installed, run the standard-library smoke test against the deployed URL:

```bash
python3 scripts/smoke_test.py https://YOUR-SERVICE.onrender.com
```

The test checks startup readiness, API summary/problem consistency, the setup-proposal publish gate, and approval/publish flow. It approves a seeded staffing proposal and publishes the smoke-test plan, so use a demo deployment where that change is acceptable.

## Logs

In Render, open the web service and select **Logs**. Startup migration, seed, solver-job, and request messages are written to the container's standard output.