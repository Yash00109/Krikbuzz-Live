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
