# Krikbuzz Live — project context and working instructions

Last initialized: 21 December 2026. This is a project handoff and living progress record, not evidence that any feature is working. Read this file and the actual repository before making changes. The original assessment brief and newer explicit user instructions take precedence over assumptions below.

## Goal and working style

Build Krikbuzz Live, a mobile-first cricket match centre for a Full Stack Developer assessment due before 26 December. Confirm the exact deadline and time zone with the user or organizer. The user is Yash (Bits), an AI/ML student comfortable with Python, FastAPI, PostgreSQL, React and TypeScript. Explain work in simple language and be candid about risks and missing requirements. Do not claim tests passed or a feature is complete without evidence.

Work in small phases: each phase focuses on one primary function, includes appropriate verification, and is completed before proceeding to the next. The user can explicitly authorize a different scope. Preserve existing user work, inspect the repository first, and do not assume a milestone is complete simply because it appears in this document. Update the progress record below after each phase with actual results, changed paths, tests, decisions, blockers and the next step. Never record secrets. Make commits only when authorized or explicitly requested.

The user has authorized a Git commit after each completed phase. Include the phase changes, verification results and progress log in that commit. The project remote is `origin` at `https://github.com/Yash00109/Krikbuzz-Live.git`.

## Project decisions (23 December 2026)

Current replay status (27 December): the FastAPI application replays all persisted balls after the supplied sequence in order before live arrivals, verified locally in Phase 17. The separate Cloudflare POC retains 500 balls; replay beyond that window remains open for the POC. Production admin provisioning, hosted deployment, Neon connectivity and the public 50-client test remain open.

- **₹0 hosting constraint:** The assessment must use a ₹0 hosting setup. Do not provision paid resources, upgrade plans, or add a payment method without asking me.
- **Polished mobile-first UX:** Prioritize a polished, mobile-first UX alongside the mandatory backend requirements.
- **Proposed alternative architecture (not verified):** Investigate Cloudflare Pages for the frontend, Cloudflare Python Workers and Durable Objects for the API/simulator/WebSockets, and Neon for PostgreSQL. Treat this as a proposed architecture, not a verified solution.
- **Phase 4 proof of concept required:** Before changing the existing application architecture, run a small Phase 4 proof of concept:
  1. Check whether the existing FastAPI health endpoint can be deployed on Cloudflare Workers.
  2. Check how a Durable Object could run the simulator and manage WebSockets. Test whether scheduled deliveries can meet the three-second requirement.
  3. Check Neon connectivity and estimate actual free-tier database usage for continuous writes.
  4. Identify the changes needed to the existing project, free-tier limits, account requirements and risks.
  5. Report measured results separately from assumptions. Do not claim the live requirement or 50-client test has passed without testing.
- **Use only free resources.** Ask me only if account access or a decision is genuinely required. Preserve the existing Render configuration until we know whether the alternative works. Update agentskill.md with findings and do not begin later feature phases yet.

## Phase 4 proof of concept audit (23 December 2026)

The [local audit report](docs/phase-4-poc-audit.md) records commands, object identity, sequence comparisons, timing samples, pricing assumptions and blockers. The earlier local FastAPI health observation was outside this retest.

- On a full local runtime restart, the same named object retained the exact HTTP history prefix. The cause of the earlier empty read is unknown.
- Both original WebSocket upgrades failed with HTTP 500. Two clients received an ordered eight-ball window only in a temporary diagnostic variant.
- The maximum observed generation gap was 22.675 seconds across restart. Before restart the nine gaps ranged from 3.009 to 3.022 seconds.
- A continuous 0.25 CU Neon compute would consume an estimated 180 CU-hours in 30 days. Outgoing DO WebSocket frames add zero billed requests. The report accounts for other meters separately.
- Hold migration and later feature work. Public deployment, Neon connectivity, durable replay and the 50-client target are unverified. Keep the existing application and Render configuration.

## Current known state

A starter ZIP named `Krikbuzz-Live.zip` was created during Phase 0. The FastAPI and PostgreSQL backend now runs the demo, persists and scores deliveries, supports admin simulation, streams and replays matches over WebSocket, and accepts, locks and settles fan predictions. Backend work is verified locally through Phase 20. Hosted deployment, Neon connectivity and the public 50-client test remain open. The next core phase is Phase 21, the leaderboard.

## Assessment requirements

### Required HTTP and WebSocket contract

- `GET /api/health` returns `{ "status": "ok" }`.
- `POST /api/auth/signup` takes `{email,password,name}`; `POST /api/auth/login` takes `{email,password}`. Both return `{token,user}`. Bearer token auth.
- `GET /api/matches`; match `demo` must exist.
- `GET /api/matches/:id/balls?since=<seq>` returns `{ "balls": [...] }` containing every ball after `seq` in order.
- WebSocket `/ws?matchId=<id>&since=<seq>`: every ball is JSON with `type: "ball"` and an increasing integer `seq`. On reconnect, replay all missed balls in order before live deliveries.
- `POST /api/matches/:id/predictions` takes `{innings,over,bucket}` with bucket exactly `0-5`, `6-10`, or `11+`.
- `GET /api/matches/:id/leaderboard`.
- `POST /api/matches/:id/chat` takes `{text}`; abusive messages are blocked with HTTP 422.
- `POST /api/matches/:id/ask` takes `{question}` and returns `{ "answer": "..." }`.
- `POST /api/matches/:id/simulate` is admin only.

Do not change required paths or request/response field names. Other response schemas and many status codes are unspecified; document decisions rather than representing them as official.

### Mandatory functionality

1. Signup, login and server-enforced fan/admin roles; secure password hashing; never permit self-assigned admin.
2. Persist users, balls, predictions and chat. All deliveries have increasing sequence numbers. Score: runs, wickets, legal-ball overs and run rate; handle extras consistently.
3. A simulator drives always-live match `demo`, at least one delivery every 3 seconds, looping forever. Test actual deployed timing and restart behavior.
4. Broadcast each ball via WebSocket to every connected match fan within one second in the evaluator's 50-client live-link test. Replay missed balls before live messages without missing or reordering events during the replay/live race.
5. Fans predict runs bucket before each over. Lock when that over starts, one prediction per fan per over. Score completed overs 10 for correct bucket and 3 for the “next one”; live leaderboard.
6. Realtime match chat with 5-message-per-10-second limit and AI moderation that blocks abuse with HTTP 422.
7. LLM commentary for every ball, generated from ball data only and never blocking live delivery; grounded match Q&A that never invents numbers and refuses unsupported questions.
8. Mobile-first UI, loading/empty/error states and keyboard/screen-reader basics.

Good-to-have: Redis pub/sub for fan-out across two instances and AI innings summary with 3 highlights. Bonus: wicket push notifications, offline scorecard PWA, voice Q&A. Implement only after the mandatory scope works and is verified. Bonus scoring is not specified per feature.

## Proposed implementation, subject to user direction

Use FastAPI + PostgreSQL + React/TypeScript, bearer tokens and WebSockets; select an LLM and hosting only after checking cost, throughput, uptime, deployment constraints and the user's budget. Run one application process and one simulator initially, unless the design supports multiple workers correctly. Deploy a minimal health endpoint and database early, then iterate. Do not assume free hosting stays awake. Do not publish or deploy without the necessary authorization and credentials.

Persist the ball before broadcasting. Ensure the same match's writes use a consistent ordering mechanism; transactions and concurrency tests must cover prediction vs first-delivery races. Keep the simulator separate from slow AI work. Use a durable or recoverable commentary job strategy and transparently track failures; a deterministic fallback is not proof of LLM-generated commentary for every ball. At 3 seconds per delivery there are approximately 1,200 deliveries/hour or 28,800/day; check provider limits, cost and queue capacity. Generate once per ball, never once per subscriber.

Use stored match facts and deterministic calculations for numeric Q&A; refuse unsupported questions. A prompt alone does not guarantee accuracy. Moderate before publishing chat, enforce the rate limit under concurrency, and return a clear service error on moderation failure rather than misclassifying it as abuse or silently posting it.

For reconnect, subscribe/buffer and coordinate a consistent replay boundary; merge/deduplicate by sequence and test balls created during reconnect. A client should retain its last processed sequence and recover detected gaps. An in-memory WebSocket hub is process-local. Redis pub/sub, if added, is not durable replay storage; stored balls remain authoritative.

## Unresolved assumptions — confirm if possible

- `seq` starts at 1; `since=0` requests all history; sequence never resets for `demo`, even across match cycles.
- One-based over numbering in API and UI; define what zero legal balls shows.
- Interpret “3 for the next one” as either adjacent bucket. Clarify with organizers.
- Limit predictions to the immediately upcoming eligible over unless clarified otherwise. The first delivery, including a wide or no-ball, starts/locks an over.
- One prediction per user, match, cycle, innings and over. Reject duplicates rather than editing unless clarified.
- Decide and document whether innings-ending incomplete overs are scored; clarify leaderboard scope across cycles and tie handling.
- Choose innings length for a practical demo. A six-legal-ball over takes about 18 seconds at one ball per 3 seconds, excluding extras; ensure users have a usable prediction window.
- Define startup/restart, late commentary updates, WebSocket errors, public vs protected read access, error response codes and safe admin provisioning.
- Clarify any hidden/test schema guidance, deployment instructions, deadline time zone and budget. Official organizer details override proposed conventions.

## Phased roadmap

Only start the next phase after the current phase's own function is built and verified, unless the user directs otherwise. Dependencies may require small supporting changes, but avoid unrequested feature expansion.

| Phase | Single primary function | Completion evidence |
| --- | --- | --- |
| 0 | Requirements, contract and assumptions | Brief mapped, unresolved decisions identified; do not claim clarifications received. |
| 1 | Repository structure | Frontend/backend structure and environment examples; inspect existing files first. |
| 2 | Database connection | Migrations apply, persistence verified across restart. |
| 3 | Health endpoint | Exact contract response verified. |
| 4 | Minimal deployment | Public health endpoint, persistent DB and host/WebSocket suitability verified, subject to authorization. |
| 5 | Signup | Fan created with hashed password; duplicate and validation tests. |
| 6 | Login | Valid credentials return token/user; invalid credentials rejected. |
| 7 | Bearer authentication and roles | Server blocks unauthorized and fan-only admin attempts. |
| 8 | Match listing | `demo` exists and appears via required route. |
| 9 | Persist a delivery | Durable ball data, increasing unique sequence and order. |
| 10 | Score calculation | Runs, wickets, legal balls, overs and run rate tested, including extras. |
| 11 | Ball history API | Correct `since` filtering, response shape and order. |
| 12 | Simulator | Continuous ball creation, target interval and single-owner behavior checked. |
| 13 | Innings and match cycles | Transitions, stored cycle identity and continuous sequence tested. |
| 14 | Admin simulate endpoint | Admin succeeds; fans and anonymous users denied. |
| 15 | WebSocket connection | Match routing, disconnect cleanup and isolation tested. |
| 16 | Ball fan-out | Each client receives saved balls in order; AI never blocks. |
| 17 | Reconnect replay | Missed balls ordered before live events; test concurrent arrivals, duplicates and gaps. |
| 18 | Prediction submission | Auth, payload, bucket, eligibility and cycle checked. |
| 19 | Prediction locking and uniqueness | Concurrent first ball/prediction and duplicate submissions tested. |
| 20 | Prediction scoring | Correct/adjacent buckets and extras; transactional idempotent settlement tested. |
| 21 | Leaderboard | Correct scope, rankings, ties and live update tested. |
| 22 | Chat | Approved messages stored and broadcast to correct match. |
| 23 | Chat rate limit | Five per ten seconds enforced under concurrency. |
| 24 | AI moderation | Abuse returns 422; provider failures do not publish unmoderated chat. |
| 25 | AI commentary | Every test delivery gets grounded AI line asynchronously; outages tracked honestly. |
| 26 | Match facts | Deterministic score, top scorer and other supported statistics checked. |
| 27 | Grounded Q&A | Required response; unsupported questions refused; no invented statistics. |
| 28 | Account UI | Signup/login with clear errors. |
| 29 | Scorecard UI | Score and connection state reflect backend. |
| 30 | Feed UI | Reconnect, gap recovery and commentary updates. |
| 31 | Prediction UI | Eligible over, buckets, success and lock states. |
| 32 | Leaderboard UI | Ranking, scope, live changes and empty state. |
| 33 | Chat UI | History, realtime, limit/moderation/failure feedback. |
| 34 | Ask UI | Grounded answers, loading, refusal and error states. |
| 35 | Responsive/accessibility | Mobile, keyboard, labels, focus and sensible live announcements. |
| 36 | Contract and end-to-end verification | All routes and full fan journey pass on clean setup and deployed app. |
| 37 | Live load and reconnect verification | Measure 50 clients, delivery latency, loss, order, reconnect and over transition. |
| 38 | Documentation and walkthrough | Accurate setup, configuration, limitations and explanations. |
| 39 | Security Check | Review the controls below, fix verified issues within assessment scope, rerun relevant tests and document residual risks. |
| 40 | Final deployment and submission | Final live system and submission requirements verified. |
| 41+ | Optional features | Add individually only after mandatory requirements are verified. |

Security checks happen throughout development. Each phase tests the controls it introduces. In Phase 39, review and test the following wherever applicable across the integrated system:

- Password hashing, login success and failure, token validation and expiration.
- Server-side fan/admin authorization, including attempts to gain privileges through signup or protected operations.
- Input validation and SQL injection prevention, including parameter binding for user input.
- Secrets in environment files, Git history, logs and browser artifacts, including accidental exposure.
- CORS policy, WebSocket origin handling, connection authentication and match authorization.
- Chat rate limits under concurrency, moderation bypass risks and safe rendering of user content.
- Prediction concurrency, duplicate submissions and unauthorized actions.
- Dependency vulnerabilities and safe error handling, including what reaches clients and logs.
- Deployment configuration, HTTPS/WSS and database access controls.

Record commands, observed results, fixes, retests, untested items and remaining risks. A passing result applies only to the control and configuration exercised.

## Required test coverage

Test contract response shapes; roles and credential failures; sequence ordering and persistence; legal/illegal deliveries, wickets, innings and cycles; replay/live boundary under concurrent ball creation; prediction validation, uniqueness, locking race and exactly-once scoring; all bucket combinations and extras; chat rate boundary/concurrency, moderation rejection and provider outage; grounded Q&A and unsupported requests; async commentary and provider outage; mobile, accessibility, and real 50-client deployed load. Mock or control AI for deterministic automated tests, and separately exercise actual provider integration. Report commands and results, not invented performance guarantees.

## Living progress record

Update this section after meaningful work. Inspect Git status and source before using this record because it may be stale.

- **Last verified:** 27 December 2026, Windows workspace with local PostgreSQL 18.
- **Completed:** Phase 20 transactional prediction scoring for the application simulator.
- **Open blockers:** Hosted deployment, Neon connectivity and the public 50-client test. The separate Cloudflare proof of concept still retains 500 deliveries.
- **Next core phase:** Phase 21, the leaderboard.
- **Test results:** 29 backend tests passed, including a real Uvicorn fan journey and 50 loopback clients.

### 21 December 2026 — Phase 0 local review

- Reviewed the local handoff, README and all three files in `docs/`. The local workspace contains the planning scaffold and placeholder files under `backend/app`, `backend/tests` and `frontend/src`.
- Updated `docs/contract.md` to make history order explicit, `docs/assumptions-and-questions.md` to capture remaining interface and scoring decisions, and `docs/verification-checklist.md` to map fan and evaluator actions to phases and acceptance evidence.
- `rg --files --hidden --no-ignore` listed the scaffold and no original assessment brief. `git status --short --branch` reported that this directory is not a Git repository. A PowerShell comparison verified all 11 expected method/path entries and counted eight coverage rows. These were documentation checks. There is no runnable app or application test result yet.
- Phase 0 mapping is complete against the local handoff. The original brief and exact deadline/time zone have been requested. Organizer answers, prediction scoring details, hosting, deployment authorization and AI budget remain open.
- Next phase is Phase 1, repository structure and environment examples.

### 21 December 2026 — Phase 1 local setup

- Initialized the local Git repository on `main` and retained the existing `backend/app`, `backend/tests`, `frontend/src` and `docs` structure.
- Updated `.env.example` for backend development, added `frontend/.env.example` for public HTTP and WebSocket origins, and documented the PowerShell setup in `README.md`. Created the ignored local settings files from the examples. Chose the Vite environment naming convention and port 8000 for local development.
- Verification: PowerShell directory and template assertions passed. `git check-ignore` confirmed both local settings files are ignored and both templates are eligible to track. `git status --short --branch --untracked-files=all` confirmed no commits on main. Git warned that the sandbox could not read the user-level ignore file. The project ignore rules worked.
- Original assessment brief requested and pending. No application code, dependencies or services were needed for this phase. Next is Phase 2, database connection, migrations and persistence across restart.

### 21 December 2026 — Original assessment brief received

- The original assessment brief supplied by the user is available at [docs/assessment-brief.md](docs/assessment-brief.md). Its SHA-256 hash matches the supplied attachment. Phase 2 is pending.

### 23 December 2026 — Phase 2 verified locally

- Inspected Git status, the scaffold, the assessment brief and configuration before editing. Added Phase 39 Security Check to this roadmap and `docs/verification-checklist.md`. Final deployment is Phase 40 and optional work starts at 41.
- Added `compose.yaml` and `backend/migrations/001_baseline.sql`, updated `.env.example`, configured the ignored root `.env` and documented Windows startup and persistence verification in `README.md`. Docker PostgreSQL 17 uses `127.0.0.1:55432` and the named volume `krikbuzz-live_pgdata`. The separate Windows PostgreSQL service was already running.
- `docker compose up -d --wait db` created the volume and started a healthy database. The README migration command committed one baseline row. Windows `psql -XAtw -h 127.0.0.1 -p 55432 -U krikbuzz -d krikbuzz` read version 1 with application time `2026-12-22 18:43:47.208621+00`.
- `docker compose up -d --force-recreate --wait db` replaced the container and returned healthy. The same host query read the identical row before any migration rerun. Rerunning the migration reported `INSERT 0 0` and preserved the timestamp.
- The host connection rejected an incorrect password with exit code 2. `git check-ignore -- .env frontend/.env.local` matched both local files and `git ls-files --cached` returned no entries. The local bootstrap user has elevated database privileges. Deployment role permissions, TLS and the broader security review remain open.
- The sandbox initially denied Docker engine access. Approved local engine access resolved it. No Phase 2 blocker remains. The database is running for local development. Next is Phase 3, the health endpoint.

### 23 December 2026 — Phase 3 health endpoint

- Added `GET /api/health` in `backend/app/main.py` and a contract test in `backend/tests/test_health.py`. The test calls the route with redirects disabled and checks HTTP 200 and equality of the entire JSON object to `{"status": "ok"}`.
- Added runtime and test dependencies in `backend/requirements.txt` and `backend/requirements-test.txt`. Updated `README.md` with PowerShell setup, test and Uvicorn commands.
- `git status --short --branch` showed a clean starting tree on `main`. `python --version` reported 3.12.10. The installed packages matched the direct dependency pins. `python -m pytest -q backend/tests` reported **1 passed in 0.59s** using that interpreter.
- No blockers. Phase 3 changes are uncommitted at the user's request. Next is Phase 4, minimal deployment, subject to authorization.

### 23 December 2026 — Phase 4 prepared, hosted verification pending

- Rechecked Phase 3 with `python -m pytest -q backend/tests` (1 passed), committed it as `a5be4d0` and pushed it to `origin/main`. Phase 4 changes remain uncommitted.
- Added `render.yaml`, `docs/deployment.md` and a README link. Proposed one paid Python web instance and a private managed PostgreSQL 17 database in Singapore. The pre-deploy command applies the existing baseline using the injected database URL. The health route stays independent.
- Local checks: parsed the Blueprint with PyYAML and asserted the database reference, region match, internal-only database access list and health path. The first psql trial using a URI in PGDATABASE failed against the default local port. Switched to explicit `--dbname`. Running `psql --dbname=<local-db> -X -w -v ON_ERROR_STOP=1 -f backend/migrations/001_baseline.sql` committed with zero new rows. A separate SELECT returned version 1 and the original timestamp `2026-12-22 18:43:47.208621+00`. Final health contract test: 1 passed in 0.45s. `git check-ignore` confirmed both local env files are excluded.
- Inspected Git, hosting manifests, CLI availability and provider environment variable names. Found no configured Render CLI or Render API credential in the session, and the Render connector was unconnected. Need a Render workspace with create permissions, repository access and approval for paid compute and database storage. No public URL or hosted database was provisioned.
- Next: deploy and check HTTPS health, database access from the running service and persistence on the host. WSS is documented by the provider. Match socket behavior and continuous simulator timing require live tests once those features exist.

### 25 December 2026 — Phase 4 actual POC restart test

- Ran local Wrangler twice on port 18803 with the same fresh persistence directory and match `demo`. Ran `check_broadcast.py before` and `after` with one checkpoint. Both stages exited 0. All eight saved records survived the full restart.
- Each of three clients received 1–8 before and 17–24 after, matching HTTP history with zero missing, duplicate or out-of-order balls within each window. Median generation gap was 3001 ms in both windows. The restart gap (14→15) was 24755 ms.
- Confirmed stored timestamps are epoch seconds. The test already converts differences correctly. Wrangler reported a missing close handler. Both test runtimes exited and port closure was verified. The [audit](docs/phase-4-poc-audit.md) contains commands, storage path, interval samples and limitations. Hosted tests remain pending.

### 25 December 2026 — Phase 4 close and reconnect checks

- Added the missing close callback in the actual POC and set its deadline interval to 2500 ms. Added `poc/cloudflare-durable/check_socket.py`. Its close stage passed with normal code 1000, zero remaining sockets and a checked Wrangler log slice. Its reconnect stage failed: cursor 1, expected ball frames 2–4, received only 4 after a snapshot. Replay is unimplemented.
- The three-client broadcast test passed before and after a full restart. Steady generation median/max were 2496/2510 ms before and 2499/2517 ms after. The restart gap was 13902 ms. Commands, measured sequences and limitations are in the [Phase 4 audit](docs/phase-4-poc-audit.md).
- `wrangler whoami` reported unauthenticated. The user authorized the next independent core phase while hosting remains blocked. No migration to Cloudflare or public verification took place.

### 25 December 2026 — Phase 5 local fan signup

- Added `backend/app/signup.py`, signup routing and validation error handling, `backend/migrations/002_signup.sql`, runtime dependency pins, PostgreSQL integration coverage and README instructions. Signup creates a fan and expiring opaque session in one transaction. The database stores salted scrypt password hashes and token digests. Decisions: 201 for success, 409 for duplicate email, 422 for invalid input, 24-hour token lifetime.
- Docker Desktop was initially stopped. Ran `docker desktop start`, then `docker compose up -d --wait db` (healthy). The README's `psql -f /migrations/002_signup.sql` command committed successfully. Ran the README's pytest command with TEST_DATABASE_URL set from the local environment file: **2 passed in 1.40s**. Covered HTTP health, fan-only signup, hashed storage, token digest and expiry, simultaneous duplicate email attempts and validation failures.
- Next core phase is login. Hosted provisioning, WSS replay, sustained cadence and deployed load remain open.

### 25 December 2026 — Phase 6 login

- Before changing auth code, checked Git status, the assessment contract, the signup route, migration and tests. Ran the first command below: **1 passed in 1.35s**. Signup returned only an opaque token and public user fields, rejected an attempted admin role and stored an unexpired session matching the token digest.
- Added `POST /api/auth/login` in `backend/app/signup.py`. Login normalizes email as signup does, verifies the existing salted scrypt format and uses the same session issuer as signup. Wrong passwords and unknown emails receive the same 401 response. Successful login returns 200 with a fresh 24-hour opaque token and public user fields.
- Added `backend/tests/test_login.py`. The second command below ran health, signup and login against the local migrated PostgreSQL database: **3 passed in 4.43s**. The login test checked both credential failures, the exact success response, independent signup/login tokens, session count, expiry time, and database lookup of valid, unknown and expired tokens.

```powershell
python -c "import os,pytest; from dotenv import dotenv_values; os.environ['TEST_DATABASE_URL']=dotenv_values('.env')['DATABASE_URL']; raise SystemExit(pytest.main(['-q','backend/tests/test_signup.py']))"
python -c "import os,pytest; from dotenv import dotenv_values; os.environ['TEST_DATABASE_URL']=dotenv_values('.env')['DATABASE_URL']; raise SystemExit(pytest.main(['-q','backend/tests']))"
```

- Token validation was exercised directly against the digest and expiry in PostgreSQL. HTTP bearer extraction and protected-route enforcement remain Phase 7. No migration or new dependency was needed. Phase 6 is uncommitted.
- Phase 4 blockers remain separate: reconnect replay is missing, hosted deployment is pending, Neon connectivity is unverified, and the public 50-client test has not run.

### 26 December 2026 — Phase 7 local verification and Phase 4 POC retest

- Fixed typed user handling in the bearer routes and ensured the session lookup closes the database connection. Verified public user fields, role enforcement, anonymous and invalid requests, and expired sessions. The simulation and prediction routes serve as authorization probes for later phases.
- Applied the Render pre-deploy command to fresh local PostgreSQL 18 and reapplied both migrations successfully. Ran `python -m pytest -q backend/tests` with the temporary database URL. All four tests passed. Verified the Neon script's success, absent-configuration and connection-failure paths using local PostgreSQL.
- Added SQLite export configuration and reconnect replay within the Cloudflare POC's 500-ball retention window. Both Workers passed local health checks. The Durable Object passed normal close, ordered replay, a three-client restart probe and a 50-client loopback broadcast. The [local audit](docs/phase-4-poc-audit.md) has the measured results.
- Hosted Phase 4 verification, Neon connectivity, full-history replay and the public 50-client test remain open. Phase 8 is the next core phase.

### 26 December 2026 — Phase 8 match listing

- Added public `GET /api/matches` with a `matches` array of string `id` and `name` fields, ordered by ID. The [match listing contract](docs/contract.md#match-listing) records the response choices. Migration `003_matches.sql` seeds `demo` as `Demo Match` using a text primary key and an insert that skips an existing ID. Added the migration to Compose setup instructions and the Render pre-deploy command.
- Started with a clean working tree at `d6fefea`. Applied the Phase 8 migration to a temporary PostgreSQL 18 database with migrations 1 and 2 already applied. Reran the full pre-deploy migration command and verified that one demo row and all three migration timestamps persisted. `python -m pytest -q backend/tests` passed all six tests in 4.18 seconds, including listing an additional stored match and replaying the migration across separate connections.
- Stopped and restarted the temporary database. The demo row and migration timestamps matched the original query. `python -m pytest -q backend/tests/test_matches.py` passed both tests in 0.96 seconds after restart.
- Hosted deployment, Neon connectivity, replay beyond 500 balls and the public 50-client test remain open. Phase 8 changes are uncommitted. The next core phase is Phase 9.

### 26 December 2026 — Phase 9 persistent deliveries

- Preserved the uncommitted Phase 8 work. Added `backend/migrations/004_balls.sql` and `backend/app/balls.py`. The migration adds ball storage and a match-wide counter table. Both tables reference existing matches. The primary key on `(match_id, seq)` enforces unique sequences.
- `record_ball` assigns the next sequence and inserts the delivery in one PostgreSQL statement. Concurrent writes serialize on the counter row for that match. A failed insert leaves the counter at its prior value, and innings and cycle changes share the same counter.
- The caller supplies a positive cycle ID, one-based innings and over, batter and bowler text identifiers, batter and extra runs, one extras label when extra runs are present, and legal-ball and wicket flags. A supplied timestamp is stored with time zone, and PostgreSQL supplies the insertion time when omitted. Sequence is the ordering key.
- Applied migration 004 with `psql -X -w -v ON_ERROR_STOP=1 -f backend/migrations/004_balls.sql` against a temporary PostgreSQL 18 database at version 3. Verified the existing match and migration timestamps were preserved. Reapplied the full Render pre-deploy migration command and confirmed that the stored demo delivery and version 4 timestamp were unchanged.
- Ran `python -m pytest -q backend/tests` with `TEST_DATABASE_URL` set to the temporary database. **9 passed in 5.57s.** The new tests cover reconnect persistence, 24 concurrent writes using eight connections, ordering across innings and cycles, per-match independence, foreign-key and duplicate rejection, and counter rollback on a failed insert.
- Restarted PostgreSQL and verified the original demo row was unchanged and the first delivery in cycle 2 received sequence 2. Reran `python -m pytest -q backend/tests/test_balls.py`. **3 passed in 0.72s.**
- Hosted deployment, Neon connectivity, replay beyond 500 balls and the public 50-client test remain open. Phase 9 changes are uncommitted.

### 27 December 2026 — Baseline push and Phase 10 score calculation

- Before starting Phase 10, reapplied migrations 1–4 to temporary local PostgreSQL 18. The migration records and seeded demo ID were identical on rerun. With `TEST_DATABASE_URL` set to the temporary database, `python -m pytest -q backend/tests` reported **9 passed in 4.61s**. Both local Workers returned HTTP 200. Socket close and ordered replay passed, and three clients received balls 1–8 before restart and 10–17 afterward in order. The checkpoint through ball 8 persisted.
- Committed Phase 8 and 9 as `9f1459c`, pushed `main` to GitHub and verified that GitHub's `refs/heads/main` matched the local commit.
- Added `calculate_innings_score` in `backend/app/scoring.py`. One query aggregates stored deliveries by batter within the requested match, cycle and innings. The function returns total runs including extras, wickets, legal balls, overs as a string, run rate and batter totals. Batter totals credit only batter runs. The run rate uses total runs multiplied by six and divided by legal balls, with 0.0 when there are no legal balls. Forty-seven legal balls display as `7.5`.
- Reran `python -m pytest -q backend/tests` with `TEST_DATABASE_URL` set to a fresh temporary PostgreSQL 18 database migrated through version 4. **13 passed in 4.70s.** The four new tests cover an empty innings, extras before the first legal ball, normal runs and wickets, wides and no-balls, a legal bye, over boundaries and 47 legal balls, batter totals and isolation of matches, innings and cycles.
- Hosted deployment, Neon connectivity, replay beyond 500 balls and the public 50-client test remain open. Phase 10 changes are uncommitted.

### 27 December 2026 — Phase 11 ball history API

- Preserved the uncommitted Phase 10 score calculation and tests. Added public `GET /api/matches/{match_id}/balls` using the existing PostgreSQL schema and the match-wide sequence. The query returns every stored delivery after the cursor in sequence order with no retention or page limit.
- The [ball history contract](docs/contract.md#ball-history) specifies a default cursor of 0, HTTP 422 for invalid cursors, HTTP 404 for unknown matches with a valid cursor and HTTP 200 with an empty array when a known match has no deliveries after the cursor.
- Added two integration tests for omitted, zero, middle, latest, maximum and invalid cursors, an unknown match, match isolation and history across innings and cycles. The larger test commits 512 deliveries in one match, closes the writer and compares all fields in the API response with a fresh PostgreSQL query. A second request verifies the suffix after sequence 499.
- Applied migrations 1–4 twice on a temporary PostgreSQL 18 database and confirmed the migration records and demo ID matched. With `TEST_DATABASE_URL` pointing to that database, the final `python -m pytest -q backend/tests` run reported **15 passed in 6.54s**.
- Hosted deployment, Neon connectivity, WebSocket replay beyond 500 balls and the public 50-client test remain open. Phase 10 and 11 changes are uncommitted.

### 27 December 2026 — Phase 12 automatic simulator

- FastAPI lifespan starts the demo simulator. A session-level PostgreSQL advisory lock permits one automatic owner per match. Cancellation closes its connection and releases ownership. Each delivery uses the existing transactional writer.
- `python -m pytest -q -s backend/tests/test_simulator.py` against temporary PostgreSQL 18 reported **1 passed in 5.87s**. With a second contender running, the test observed ordered persisted sequences 1–3 and gaps of 2.502495s and 2.473335s. A full lifespan restart resumed at sequence 4. These are local samples.

### 27 December 2026 — Phase 13 innings and cycles

- Implemented two innings per cycle, each ending at 12 legal deliveries or two wickets. The simulator derives the next position from committed balls and locks the match while writing. Added migration 005 for the innings and over lookup, wired into local and Render migration commands.
- `python -m pytest -q backend/tests/test_simulator.py backend/tests/test_scoring.py` reported **6 passed in 6.21s**. The test completed a 12-ball innings, ended the second at two wickets with a wide, then reconnected and opened cycle 2 at sequence 16. Score totals stayed separate. Migrations applied twice with matching version records.

### 27 December 2026 — Phase 14 admin simulation

- The authenticated admin route generates one delivery through the same locked simulator and PostgreSQL writer as the automatic demo. It returns the stored ball with HTTP 200.
- `python -m pytest -q backend/tests/test_auth.py backend/tests/test_simulator.py` reported **3 passed in 7.71s**. Verified anonymous 401, fan 403, unknown match 404, and that the admin response matched stored history.

### 27 December 2026 — Phase 15 application WebSocket connections

- Added the public FastAPI WebSocket route, validating the match and cursor before accepting the upgrade. Connections are isolated by match and release their PostgreSQL session on disconnect. Added the runtime WebSocket dependency.
- `python -m pytest -q backend/tests/test_live.py` reported **1 passed in 1.32s**. Used real loopback Uvicorn sockets to verify invalid upgrade rejection and an independent connection remaining healthy after its peer closed.

### 27 December 2026 — Phase 16 live ball fan-out

- Each application socket reads committed deliveries in match sequence using bounded queries and its own send loop. Frames carry `type: ball` and the stored ball fields at the top level. Idle sockets poll every 200 ms and stalled sends time out independently.
- `python -m pytest -q backend/tests/test_live.py` reported **2 passed in 2.32s**. Two peers received the same three ordered balls while a third peer's send was deliberately paused. A different match received only its own delivery.

### 27 December 2026 — Phase 17 full reconnect replay

- The application WebSocket now starts from an explicit cursor and uses the same ordered PostgreSQL scan for replay and live delivery. Batches are limited for memory, with no history cap. Omitting the cursor follows live deliveries from subscription time.
- `python -m pytest -q backend/tests/test_live.py backend/tests/test_balls.py` reported **8 passed in 5.22s**. The real Uvicorn endpoint replayed 520 stored deliveries and three more committed while the first frame was paused. It delivered 1–523 exactly once in order. A subsequent reconnect from 520 returned 521–523.

### 27 December 2026 — Phase 18 prediction submission

- Added the fan-only prediction endpoint and migration 006. The request accepts the three specified buckets, stores the authenticated fan and current cycle, and returns HTTP 201 with the prediction receipt. Only the next unstarted over in the innings about to receive a delivery is eligible.
- `python -m pytest -q backend/tests/test_predictions.py backend/tests/test_auth.py` reported **2 passed in 3.56s**. Verified validation, roles, eligibility, unknown match, and storage of a cycle 2 prediction under the authenticated user.

### 27 December 2026 — Phase 19 prediction locking and uniqueness

- Prediction eligibility and insertion now share the same PostgreSQL match lock as delivery creation. The unique constraint permits one prediction per fan, match, cycle, innings and over. The first delivery locks its over even when it is illegal.
- `python -m pytest -q backend/tests/test_predictions.py backend/tests/test_balls.py` reported **8 passed in 5.71s**. Simultaneous duplicates returned 201 and 409. PostgreSQL confirmed a submission waited behind an uncommitted wide; after the wide committed the late submission returned 409. Existing delivery concurrency tests also passed.

### 27 December 2026 — Phase 20 settlement and final local verification

- Added migration 007. The closing transaction scores predictions from persisted runs including extras. Exact buckets score 10 and either adjacent bucket scores 3. An innings-ending partial over uses the runs actually scored and an unplayed over is voided for zero points. Settlement updates only unsettled rows.
- `python -m pytest -q backend/tests/test_settlement.py backend/tests/test_predictions.py` reported **8 passed in 4.88s**. Tests covered all nine bucket combinations, extras moving totals across boundaries, concurrent settlement retries, unchanged results after migration reapplication, incomplete and unplayed overs, and rollback of both the closing ball and points on a settlement failure.
- Reapplied migrations 1–7 twice against a disposable PostgreSQL 18 database. Version timestamps and the demo ID matched across runs. With `TEST_DATABASE_URL` set to that database and `RUN_LOCAL_LIVE_CHECK=1`, `python -m pytest -q -s backend/tests` reported **29 passed in 47.73s**. The real Uvicorn loopback fan journey rejected self-assigned admin and fan simulation, authenticated the fan, recorded an over-2 prediction, reconnected from sequence 1, rejected a late request after sequence 7, and settled 10 points at sequence 12.
- The local 50-client sample under Windows, Uvicorn and PostgreSQL 18 delivered four balls per client and 200 frames total. Missing, duplicate and out-of-order counts were zero. Generation-to-receipt latency was 67.1 ms median, 200.5 ms p95 and 200.5 ms maximum. The 11 measured demo generation gaps ranged from 2.485 to 2.531 seconds with a deterministic one-run outcome and the normal simulator timer. These measurements apply to the loopback sample.
- Verified local environment files are ignored, inspected tracked paths for local settings and key files, and scanned tracked text for selected credential patterns. No matches were found. Hosted deployment, Neon connectivity and the public 50-client test remain open. The next core phase is the leaderboard.

### 27 December 2026 — Phase 21 Persist cycle leaderboard updates

- Added settled-point totals with stable tied ranks and historical cycle selection. Closing deliveries publish an ordered leaderboard event when scoring changes.
- PostgreSQL command `python -m pytest -q backend/tests/test_leaderboard.py backend/tests/test_settlement.py backend/tests/test_live.py`: **9 passed, 1 opt-in check skipped in 5.42s**. Verified two overs, three fans, ties, empty and unknown matches, cycle scope, retry and loopback updates. Migrations reapplied.

### 27 December 2026 — Phase 22 Store and stream match chat

- Added authenticated chat posting, migration 009 and a match-specific WebSocket event in the same transaction as the message.
- PostgreSQL command `python -m pytest -q backend/tests/test_chat.py backend/tests/test_leaderboard.py backend/tests/test_auth.py`: **3 passed in 5.12s**. Two concurrent Uvicorn peers received the same message, another match received none, and a fresh database connection read the stored text. AI approval is introduced in Phase 24.

### 27 December 2026 — Phase 23 Enforce the rolling chat rate limit

- Added a PostgreSQL account row lock and a per-user rolling window across matches. Rate-limited requests return 429 and Retry-After.
- PostgreSQL command `python -m pytest -q backend/tests/test_chat.py backend/tests/test_leaderboard.py`: **3 passed in 5.10s**. Ten concurrent attempts across two matches accepted five and rejected five. The window reopened when the oldest message reached ten seconds.

### 27 December 2026 — Phase 24 Require AI approval before publishing chat

- Added a server-only provider client. OpenRouter defaults to its free router and a configurable compatible endpoint is available. Chat returns 422 for a block and 503 for a missing/unavailable provider or an invalid decision. Rejected text is absent from PostgreSQL and the event stream.
- PostgreSQL command `python -m pytest -q backend/tests/test_chat.py backend/tests/test_auth.py backend/tests/test_leaderboard.py`: **5 passed in 7.67s** with deterministic provider answers. A separate two-request OpenRouter free-router smoke allowed a synthetic cricket message and blocked a synthetic abusive message.

### 27 December 2026 — Phase 25 Generate durable commentary asynchronously

- Migration 010 queues existing and new deliveries. The opt-in worker claims rows with SKIP LOCKED, retries provider failures with backoff and stores one successful line and event per ball. Ball writes and WebSocket delivery continue while AI is pending. Replays include persisted commentary and can resume non-ball events with afterEvent. An interrupted provider call can be repeated before PostgreSQL records success.
- PostgreSQL command `python -m pytest -q backend/tests/test_commentary.py backend/tests/test_balls.py backend/tests/test_live.py backend/tests/test_simulator.py`: **11 passed, 1 opt-in check skipped in 11.38s**. Verified grounded input fields, failure and retry, competing workers, independent live deliveries, persistence and replay.
- Real zero-cost OpenRouter smoke succeeded with `liquid/lfm-3-1.7b:free` for a synthetic four-run ball. The free router returned no usable content and the free Gemma route returned 429 in earlier probes. Sustained provider capacity for continuous commentary remains open.

### 27 December 2026 — Phase 26 Calculate match facts from persisted innings

- Added a single-snapshot facts endpoint for the live or selected stored cycle and innings. It returns scoring totals, tied top scorers, completed-over runs and a match-wide cursor. Unseen historical scopes return 404.
- PostgreSQL command `python -m pytest -q backend/tests/test_facts.py backend/tests/test_scoring.py backend/tests/test_simulator.py`: **7 passed in 6.75s**. Covered empty, historical and current data, tied batter runs, extras, run rate, active overs and shortened final overs.

### 27 December 2026 — Phase 27 Answer supported questions from stored match facts

- Added the public ask endpoint. It scopes supported questions to the current innings, uses the model only for intent classification, and renders all figures from deterministic PostgreSQL facts. Unsupported questions are refused and provider failures return 503.
- PostgreSQL command `python -m pytest -q backend/tests/test_ask.py backend/tests/test_facts.py backend/tests/test_chat.py`: **5 passed in 5.05s**. Verified supported facts, tied scorers, completed-over runs, unsupported requests, invalid model output and provider failure. The free OpenRouter Liquid model classified a synthetic top-scorer question in a separate smoke test.

### 27 December 2026 — Phase 28 Build mobile signup and login

- Added the React/TypeScript account interface, labelled fields, loading and error states, and local API origin configuration. The session token stays in memory until sign-out or page reload.
- `npm --prefix frontend run build` passed. `node --test frontend/test/account.test.mjs` against Vite, real Uvicorn, Chrome and local PostgreSQL: **1 passed** at a 390 px viewport. Verified signup, sign-out, bad password feedback and login. The signup, login and auth PostgreSQL regression command reported **3 passed in 5.73s**.

### 27 December 2026 — Phase 7 bearer and role enforcement recheck

- The current checkout at `ae69bbd` already contains protected application routes. Kept the established dependency names used by those routes. Updated `backend/app/auth.py` to reject duplicate Authorization headers and malformed credentials before database lookup. Valid sessions still resolve the user's current database role and only public identity fields. Added HTTP regression cases in `backend/tests/test_authorization.py`.
- Local setup: `docker compose up -d --wait db` initially failed because the Docker engine was stopped. `docker desktop start` and a second `docker compose up -d --wait db` started the healthy local service. An initial suite run encountered import errors after the workspace advanced to the later checkout. Restoring its established auth interfaces resolved collection.
- Verified on a fresh uniquely named PostgreSQL test database using migrations 001–010 in filename order. Set `TEST_DATABASE_URL` to that database and ran `python -m pytest -q -rs backend/tests`: **44 passed, 1 skipped in 20.77s**. The optional live test at `backend/tests/test_live.py:165` has a separate opt-in requirement. The test database was removed afterward.
- Checked anonymous, malformed, duplicate, unknown and expired credentials (401 with a Bearer challenge), a fan attempting admin access with spoofed fields (403), and demotion taking effect on an already-issued session. Existing PostgreSQL HTTP tests exercised admin success and fan denial on the real simulate route, fan success and admin denial on predictions, public identity fields, and rejection of a role supplied during signup.
- Production admin provisioning remains pending. Tests promoted only disposable fixtures using a database connection. Verify account ownership and revoke existing sessions when granting admin rights; the current live role lookup would otherwise elevate existing sessions too. Hosted TLS, bearer-secret redaction and login rate limiting still require review.
- Phase 4 remains open for replay beyond the POC retention window, hosted deployment, Neon connectivity and the public 50-client test. No commit or paid resources were created.

- Before committing the auth hardening, reran `python -m pytest -q backend/tests/test_authorization.py backend/tests/test_auth.py backend/tests/test_signup.py backend/tests/test_login.py` on a fresh local PostgreSQL database migrated through 010: **12 passed in 3.84s**.

### 27 December 2026 — Phase 29 live scorecard

- Added a mobile scorecard for demo match facts with cycle, innings, runs, wickets, legal-ball overs and run rate. Polls are serialized. On failure the card retains the last score, labels the interruption and retries.
- `npm.cmd --prefix frontend run build` passed. `node --test frontend/test/scorecard.test.mjs` against Chrome, Uvicorn and disposable PostgreSQL passed (1 test, 8.98s). Compared the displayed score to a real facts response, forced an HTTP outage, verified stale-score retention and restored the connection.

### 27 December 2026 — Phase 30 ball-by-ball feed

- Added a public demo feed with separate contiguous ball and event cursors. Reconnect requests resume both streams; a sequence gap triggers replay from the last accepted ball. The view keeps the newest 50 deliveries and applies commentary updates by sequence. FastAPI retains the full persisted ball history. The display limit and the separate Cloudflare POC retention policy do not truncate that history.
- `npm.cmd --prefix frontend run build` passed. With a disposable migrated PostgreSQL database, `node --test --test-concurrency=1 frontend/test/feed.test.mjs frontend/test/scorecard.test.mjs frontend/test/account.test.mjs` passed all four Chrome tests (24.33s). A real socket delivery matched HTTP history. Controlled WebSocket frames verified gap recovery, duplicate suppression, both reconnect cursors and a delayed commentary update. The temporary database was removed.
- Public deployment, Neon connectivity, the public 50-client test and production admin provisioning remain open. The next core phase is Phase 31, prediction UI.

### Update template

- Date / phase:
- Work completed and files changed:
- Commands and actual results:
- Decisions / assumptions:
- Known failures / blockers:
- Next phase or action:
