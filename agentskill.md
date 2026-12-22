# Krikbuzz Live — project context and working instructions

Last initialized: 21 December 2026. This is a project handoff and living progress record, not evidence that any feature is working. Read this file and the actual repository before making changes. The original assessment brief and newer explicit user instructions take precedence over assumptions below.

## Goal and working style

Build Krikbuzz Live, a mobile-first cricket match centre for a Full Stack Developer assessment due before 26 December. Confirm the exact deadline and time zone with the user or organizer. The user is Yash (Bits), an AI/ML student comfortable with Python, FastAPI, PostgreSQL, React and TypeScript. Explain work in simple language and be candid about risks and missing requirements. Do not claim tests passed or a feature is complete without evidence.

Work in small phases: each phase focuses on one primary function, includes appropriate verification, and is completed before proceeding to the next. The user can explicitly authorize a different scope. Preserve existing user work, inspect the repository first, and do not assume a milestone is complete simply because it appears in this document. Update the progress record below after each phase with actual results, changed paths, tests, decisions, blockers and the next step. Never record secrets. Make commits only when authorized or explicitly requested.

The user has authorized a Git commit after each completed phase. Include the phase changes, verification results and progress log in that commit. The project remote is `origin` at `https://github.com/Yash00109/Krikbuzz-Live.git`.

## Current known state

A starter ZIP named `Krikbuzz-Live.zip` was created in a separate cloud workspace. It contains `backend/app`, `backend/tests`, `frontend/src`, `docs/contract.md`, `docs/assumptions-and-questions.md`, `docs/verification-checklist.md`, `.env.example`, `.gitignore` and `README.md`. It is a planning scaffold, not an implemented application. It was offered for extraction to `Desktop/My-Projects/Krikbuzz-Live`; extraction and actual local contents were not verified. Inspect the current folder and Git status before acting. Phase 0 is drafted; organizer clarifications remain unresolved. No app, external deployment, provider account, test pass, or repository commit has been verified.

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

- **Last verified:** 21 December 2026, original cloud workspace.
- **Completed:** Phase 0 starter planning documents and folder scaffold were created and packaged in a ZIP; ZIP integrity was checked. No application implementation was verified.
- **Current local project:** unknown; user may have extracted the ZIP on Windows. Confirm by inspecting the opened folder.
- **Unresolved:** organizer clarifications, exact deadline/time zone, hosting, LLM quota/cost, admin provisioning, prediction rules and deployment permissions.
- **Next action:** inspect the repository and existing docs, establish actual status with the user, then start the user-requested next phase without overwriting work.
- **Test results:** ZIP integrity only. No application tests, performance tests, deployment or live link have been verified.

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

### Update template

- Date / phase:
- Work completed and files changed:
- Commands and actual results:
- Decisions / assumptions:
- Known failures / blockers:
- Next phase or action:
