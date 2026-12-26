# Required contract

The assessment brief is authoritative. Do not invent unspecified response fields as requirements.

| Method | Path | Request / required response |
| --- | --- | --- |
| GET | /api/health | `{ "status": "ok" }` |
| POST | /api/auth/signup | `{email,password,name}` → `{token,user}` |
| POST | /api/auth/login | `{email,password}` → `{token,user}` |
| GET | /api/matches | List matches, including `demo`. Response envelope not specified. |
| GET | /api/matches/:id/balls?since=<seq> | `{ "balls": [...] }`, every ball strictly after `seq`, in increasing sequence order. |
| WebSocket | /ws?matchId=<id>&since=<seq> | Every ball message includes `type: "ball"` and increasing integer `seq`; replay missed balls in order before live ones. |
| POST | /api/matches/:id/predictions | `{innings,over,bucket}`; bucket is `0-5`, `6-10`, or `11+`. |
| GET | /api/matches/:id/leaderboard | Prediction leaderboard. |
| POST | /api/matches/:id/chat | `{text}`; abusive content blocked with HTTP 422. |
| POST | /api/matches/:id/ask | `{question}` → `{ "answer": "..." }`. |
| POST | /api/matches/:id/simulate | Admin only. Request body is unspecified. |

Protected operations require bearer token authentication. Further status codes and unspecified response structures are implementation decisions unless clarified by the organizers.

## Match listing

`GET /api/matches` is public and returns HTTP 200. The response is an object with a `matches` array. Each entry has a string `id` and a string `name`. Entries are ordered by ID. A freshly migrated database returns:

```json
{"matches":[{"id":"demo","name":"Demo Match"}]}
```

Migration `003_matches.sql` seeds `demo` by primary key and preserves the existing record when reapplied. The response envelope, display name and ordering are project choices.

## Ball history

`GET /api/matches/{match_id}/balls?since=<seq>` is public. It returns HTTP 200 with `{"balls":[...]}` containing every stored delivery whose sequence is strictly greater than `since`. Results are ordered by the match-wide sequence across innings and cycles. The endpoint applies no retention or page limit.

- Omit `since` or pass `since=0` to read the entire match history.
- A supplied cursor must contain only decimal digits and fit in a signed 64-bit integer. Empty, negative, fractional, malformed and out-of-range values return HTTP 422.
- An existing match with no deliveries after the cursor returns HTTP 200 with `{"balls":[]}`. An unknown match with a valid cursor returns HTTP 404 with `{"detail":"Match not found"}`.

Each record includes `match_id`, `seq`, `cycle_id`, `innings`, `over_number`, `batter`, `bowler`, `batter_runs`, `extra_runs`, nullable `extra_type`, `is_legal`, `is_wicket` and an ISO 8601 timestamp with a time zone.

## Demo match format

The application starts the demo simulator automatically. It targets one delivery every 2.5 seconds, with a PostgreSQL advisory lock selecting one automatic owner. Each demo cycle has two innings. Each innings ends after 12 legal deliveries or two wickets, whichever comes first. An over contains six legal deliveries, and a wide adds one extra without consuming a legal ball. The second innings uses the same limits regardless of the first innings score. After the second innings the next delivery begins cycle `cycle_id + 1`. Sequence numbers increase across every innings and cycle. The simulator derives the current position from persisted deliveries on restart.

An authenticated admin can request one additional delivery with `POST /api/matches/{match_id}/simulate`. HTTP 200 returns the persisted ball using the history record shape. The request needs no body. Anonymous callers receive 401, fans receive 403 and admins requesting an unknown match receive 404. Admin and automatic deliveries serialize on the match lock.

## WebSocket connection

`/ws?matchId=<id>&since=<seq>` is a public match subscription. It requires exactly one known match ID. An optional cursor uses the history endpoint's integer syntax and must be at or below the match's latest sequence. An invalid cursor or unknown match rejects the upgrade with HTTP 403.

The application sends each delivery as a JSON message with `type: "ball"` and the same fields as the history API, including a top-level integer `seq`. Omit `since` to follow new deliveries from the point of subscription. Set `since=N` to replay every stored delivery after `N` and then follow live deliveries in the same stream. Each socket advances its own cursor only after sending a row. Bounded reads control batch size and the stream continues until it catches up, including histories longer than 500 deliveries.

## Predictions

An authenticated fan submits `{"innings":1,"over":1,"bucket":"0-5"}` to `POST /api/matches/{match_id}/predictions`. Innings and over are positive JSON integers. Allowed buckets are `0-5`, `6-10` and `11+`. HTTP 201 returns the prediction's `id`, `match_id`, `cycle_id`, `innings`, `over` and `bucket`. The server takes the fan identity from the bearer token and the cycle from the stored match state.

The only eligible over is the next unstarted over in the innings that will receive the next delivery. Once an over starts, only its immediate successor in that innings is eligible. When the final over is in progress, submissions reopen when the next innings or cycle is ready. An unknown match returns 404, invalid input returns 422, and an ineligible over or existing prediction returns 409.

The first stored delivery locks its over, including a wide or no-ball. A shared PostgreSQL match lock serializes that delivery with prediction submission. Each fan can submit only once per match, cycle, innings and over.

The delivery that closes an over settles its predictions in the same transaction. The actual bucket uses all runs scored in that over, including extras. A correct prediction earns 10 points, either adjacent bucket earns 3, and the remaining bucket earns 0. An over shortened by the end of an innings is scored using the deliveries actually bowled. Predictions for an over that never starts are voided with 0 points and no actual bucket. Retrying settlement preserves the original points and settlement timestamp.

## Leaderboard

`GET /api/matches/{id}/leaderboard` returns `{match_id,cycle_id,entries}`. It defaults to the latest persisted delivery's cycle, or cycle 1 before play. Pass `cycle_id` to request a historical cycle. Only settled points count. Entries include public user ID, name, points and rank, ordered by points descending and user ID ascending. Tied scores share the same competition rank. An over that changes settled predictions publishes the updated cycle leaderboard with WebSocket type `leaderboard` after its closing delivery.

## Chat

Authenticated users can post `{"text":"Great shot!"}` to `POST /api/matches/{id}/chat`. Text is trimmed and must contain 1–500 characters. HTTP 201 returns the stored message with its ID, match, public sender name and ID, text, and creation time. Connected peers of that match receive the same fields in a WebSocket `chat` event.

An account can publish up to five messages across all matches in a rolling ten-second window. HTTP 429 includes a `Retry-After` header in seconds. Concurrent requests share the same database-enforced window.

The configured AI provider must approve the text before it is stored or streamed. Abusive messages return HTTP 422. Provider failures, invalid decisions and missing configuration return HTTP 503 and leave no message or live event.

## Commentary

Each delivery queues one PostgreSQL commentary job. Enable the separate worker with `AI_COMMENTARY_ENABLED=1` after configuring a provider. It sends only delivery fields, retries provider failures with backoff, and stores one successful line per ball. Deliveries remain available while commentary is pending. The worker emits a `commentary` event with `match_id`, `seq` and `text`. Replayed balls also include any commentary already stored.

WebSocket clients can include `afterEvent=<event_id>` to recover missed non-ball events. Omitting it starts those events at the subscription point. Ball and event cursors advance independently so a commentary update can refer to an already processed ball.

## Match facts

`GET /api/matches/{id}/facts` returns an innings score, joint top scorers, completed-over runs and a match-wide `last_seq` from one database snapshot. It defaults to the latest stored cycle and innings. Optional `cycle_id` and `innings` select a stored scope. A fresh match shows a zero score for cycle 1, innings 1. Other unseen scopes return 404. A shortened final over counts as complete when the innings ends.

`POST /api/matches/{id}/ask` accepts `{"question":"Who is the top scorer?"}` and returns `{"answer":"..."}`. Supported current-innings questions cover the score, joint top scorers, wickets, run rate and runs in a completed over. The model classifies intent and the server renders all facts and numbers from PostgreSQL. Unsupported phrasing, unsupported facts and requests for other scopes receive an explanatory refusal. Provider failures on supported questions return HTTP 503.
