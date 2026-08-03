# mini-paas

A mini PaaS ("Heroku clone"): takes a public GitHub repo, builds a container from it, and deploys it automatically — with a dashboard showing logs, deploy history, and resource usage.

## Status

Functional end to end: point it at a public GitHub repo with a Dockerfile, and it clones, builds, runs, and gives you a dashboard with live logs, resource stats, and deploy history. Deploys are asynchronous (handled by a background worker) and every route requires authentication.

## Architecture

- **`api/main.py`** — FastAPI JSON API (apps, deployments, logs, stats).
- **`api/dashboard.py`** — server-rendered HTML dashboard (Jinja2) under `/dashboard`, backed by the same logic as the JSON API.
- **`api/services.py`** — shared business logic (create an app, queue a deployment, execute a deployment) used by both the API and the dashboard.
- **`api/worker.py`** — standalone process that polls the database for queued deployments and runs them (clone → build → run), so deploy requests return immediately instead of blocking.
- **`api/docker_ops.py`** — talks to the local Docker daemon via the Docker SDK (build images, run/replace/stop containers, read logs and stats).
- **`api/git_ops.py`** — clones a GitHub repo to a temp workspace via the `git` CLI and reports the commit SHA.
- **`api/models.py`** / **`api/db.py`** — SQLModel data model (`App`, `Deployment`) persisted to SQLite.
- **`api/auth.py`** — HTTP Basic auth, credentials from environment variables, applied to every route.
- **`builder/build_and_run.py`** — the original standalone CLI script (build + run a local Dockerfile folder) kept as-is; superseded by the API for real use but still a minimal way to poke at the Docker SDK directly.
- **`sample-apps/hello-flask/`** — a tiny Flask app used for local testing.

Each `App` has a fixed `host_port`; redeploying builds a new image and replaces the running container in place rather than allocating a new port, so an app's URL doesn't change across deploys.

## Requirements

- Docker Desktop (running, with the `docker` CLI on `PATH`)
- Python 3.13+
- `git` on `PATH`

## Setup

```
python -m venv .venv
.venv\Scripts\pip install -r api\requirements.txt
```

Create `api/.env` (gitignored) from the template and set real credentials:

```
copy api\.env.example api\.env
```

## Running it

From `api/`, run the server and the worker as two separate processes:

```
..\.venv\Scripts\python -m uvicorn main:app --reload
..\.venv\Scripts\python worker.py
```

Then open `http://127.0.0.1:8000/dashboard` (browser will prompt for the credentials from `.env`).

## Using it

Via the dashboard: fill in the "New app" form with a name, a public GitHub repo URL (must contain a `Dockerfile`), and a branch, then click into the app and hit "Deploy now".

Via the JSON API directly:

```
curl -u admin:yourpassword -X POST http://127.0.0.1:8000/apps \
  -H "Content-Type: application/json" \
  -d '{"name": "hello-flask", "repo_url": "https://github.com/dilshandias/hello-flask-sample.git", "branch": "main"}'

curl -u admin:yourpassword -X POST http://127.0.0.1:8000/apps/1/deployments
```

## Known limitations

- Public repos only — no credential handling for private GitHub repos.
- Single worker process only; `worker.py`'s claim step has a real race condition if run with more than one worker at a time.
- Everything runs on one machine (no remote/VPS deploy target yet).
- SQLite, single admin login — not multi-tenant.
