# Krikbuzz Live

A live cricket match centre for the full-stack assessment. The FastAPI backend runs the `demo` match, persists sequenced deliveries in PostgreSQL, streams and replays them over WebSocket, and accepts and settles fan predictions. The React client supports signup, login, a live scorecard and a reconnecting ball-by-ball feed with commentary. Public deployment is pending.

## Structure

- `backend/app/` — FastAPI application.
- `backend/tests/` — backend contract tests.
- `frontend/src/` — React/TypeScript web client. Run `npm --prefix frontend ci` and `npm --prefix frontend run dev` from the project root with the local API running.
- `docs/` — Phase 0 contract, assumptions and verification checklist.

## Run and test the health endpoint

From the project root in PowerShell with Python 3.12 installed:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-test.txt
.\.venv\Scripts\python.exe -m pytest -q backend/tests
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app
```

In a second terminal, run `curl.exe -i http://127.0.0.1:8000/api/health`. Expect HTTP 200 and `{"status":"ok"}`. The endpoint runs independently of PostgreSQL and local environment files.

## Local configuration

For hosted setup and the checks to run after deployment, see [Deploy on Render](docs/deployment.md).

From the project root, run these PowerShell commands to create any missing local settings files while preserving existing values.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path frontend/.env.local)) { Copy-Item frontend/.env.example frontend/.env.local }
```

The root `.env` holds server settings. Set `POSTGRES_PASSWORD` to a private, randomly generated URL-safe value before first startup. The example database URL references that variable using Compose/dotenv interpolation. If upgrading a Phase 1 file, add the password and copy the new `DATABASE_URL` line from `.env.example`, preserving other settings. The signing secret and AI provider key can stay empty until their integration phases.

The Vite frontend uses public API and WebSocket origins. Keep database credentials and AI keys in the server environment. Git ignores both local settings files. From `frontend`, run `npm ci` and `npm run dev` with the migrated API running.

## Local PostgreSQL on Windows

### Start PostgreSQL and apply migrations

Start Docker Desktop in Linux container mode. From PowerShell in the project root, start PostgreSQL and apply the migrations in order:

```powershell
docker compose up -d --wait db
docker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U krikbuzz -d krikbuzz -f /migrations/001_baseline.sql -f /migrations/002_signup.sql -f /migrations/003_matches.sql -f /migrations/004_balls.sql -f /migrations/005_ball_innings_index.sql -f /migrations/006_predictions.sql -f /migrations/007_prediction_settlement.sql -f /migrations/008_match_events.sql -f /migrations/009_chat.sql -f /migrations/010_ball_commentary.sql
```

The local database listens on `127.0.0.1:55432`. Connect from a host database client using database and user `krikbuzz` and your local password. The container commands use its local socket. The baseline stores the migration version and its original application time. Running it again preserves that row.

To check storage across container replacement, run:

```powershell
$query = 'SELECT version, applied_at FROM public.schema_migrations WHERE version = 1'
$before = docker compose exec -T db psql -XAt -U krikbuzz -d krikbuzz -c $query
if ($LASTEXITCODE -ne 0 -or !$before) { throw 'Missing baseline row' }
docker compose up -d --force-recreate --wait db
if ($LASTEXITCODE -ne 0) { throw 'Database recreation failed' }
$after = docker compose exec -T db psql -XAt -U krikbuzz -d krikbuzz -c $query
if ($LASTEXITCODE -ne 0 -or $after -ne $before) { throw 'Persistence check failed' }
$after
```

`docker compose down` stops the project and keeps its named volume. Adding `-v` deletes the stored database. PostgreSQL uses `POSTGRES_PASSWORD` when initializing a fresh volume. Changing that value later also requires updating the existing database role password. The bootstrap role is for local development.

### Try the live backend

`POST /api/auth/signup` accepts `email`, `password` (8–256 characters) and `name`. Success returns HTTP 201 with a fan user and an opaque 24-hour bearer token. A duplicate normalized email returns 409 and invalid input returns 422. `POST /api/auth/login` accepts `email` and `password` and issues a fresh token. Send it as `Authorization: Bearer <token>` to `GET /api/auth/me`.

With the API running, `curl.exe -i http://127.0.0.1:8000/api/matches` returns HTTP 200 and lists the seeded demo match. See the [match listing contract](docs/contract.md#match-listing) for the response shape.

With PostgreSQL migrated, Uvicorn starts the `demo` simulator automatically. Read persisted balls at `/api/matches/demo/balls?since=0` or connect to `ws://127.0.0.1:8000/ws?matchId=demo&since=0` to replay and then follow the match. The [API contract](docs/contract.md) documents the simulator format, prediction eligibility and scoring.

Run the backend integration tests against the migrated development database without printing credentials.

```powershell
.\.venv\Scripts\python.exe -c "import os,pytest; from dotenv import dotenv_values; os.environ['TEST_DATABASE_URL']=dotenv_values('.env')['DATABASE_URL']; raise SystemExit(pytest.main(['-q','backend/tests']))"
```

To include the signup, prediction, replay and 50-client loopback check, use a disposable migrated PostgreSQL database with an empty `demo` history. With `TEST_DATABASE_URL` set to that database, run:

```powershell
$env:RUN_LOCAL_LIVE_CHECK = '1'
.\.venv\Scripts\python.exe -m pytest -q -s backend/tests
Remove-Item Env:RUN_LOCAL_LIVE_CHECK
```

The check starts Uvicorn on loopback and writes demo deliveries. Its latency measurements apply to the local run.
