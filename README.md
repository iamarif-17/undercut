# Undercut
F1 pit strategy what-if, powered by real lap data.

    docker compose up --build

Open http://localhost:3000 (API docs: http://localhost:8000/docs)

## How the model works
Per race linear regression: driver pace, fuel burn, compound offset and tyre wear.
Uncertainty comes from 200 bootstrap fits. It is scored on the last 25% of the race against a driver-average baseline.

## Not built yet
LLM race engineer chat, LightGBM across seasons, SHAP, Postgres/Redis, evals.
