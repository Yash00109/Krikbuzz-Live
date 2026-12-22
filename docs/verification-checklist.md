# Verification checklist

Not yet implemented or tested.

## Assessment coverage

The [original assessment brief](assessment-brief.md) defines the requirements. Phase numbers refer to the roadmap in `agentskill.md`.

| Fan or evaluator action | Phases | Evidence to collect |
| --- | --- | --- |
| Connect to the deployed match centre | 2–4, 8, 36 | Health returns the exact JSON in the contract, and the match list includes `demo`. |
| Create an account and sign in | 5–7, 14, 28 | Both auth responses contain a token and user. Signup creates a fan. Only an authorized admin can trigger simulation. |
| Follow the score across overs and match cycles | 9–13, 29 | Recalculate score from stored deliveries including extras, check sequence continuity after restart and measure delivery intervals on the live link. |
| Lose connectivity and rejoin the feed | 11, 15–17, 30, 37 | Compare each client's received sequence with stored history while balls arrive during replay. Measure fan-out to all 50 clients. |
| Predict an over and see the standings change | 18–21, 31–32 | Race a prediction against the first delivery. Settle once and check 10 points for an exact bucket and 3 under the agreed “next one” rule. |
| Chat during the match | 22–24, 33 | Approved messages persist and reach fans. Check the sixth message within ten seconds and verify blocked abuse returns 422 without publication. |
| Read commentary and ask about the score | 25–27, 30, 34 | Trace each generated line to its ball, measure feed timing during AI delays, compare numeric answers with stored facts and exercise an unsupported question. |
| Use the app on a phone or by keyboard | 28–36 | Complete the fan journey at mobile width and verify focus, accessible labels, and loading, empty and error states. |

## Execution checklist

- [ ] M1: signup, login, bearer auth, fan/admin server enforcement.
- [ ] M2: persisted sequenced deliveries; runs, wickets, legal-ball overs and run rate correct.
- [ ] M3: WebSocket fan-out under 1 second to 50 live clients; race-free ordered reconnect replay.
- [ ] M4: next-over prediction, duplicate protection, transactional locking, once-only scoring, live leaderboard.
- [ ] M5: persistent realtime chat, 5 messages / 10 seconds, AI moderation and HTTP 422 for abuse.
- [ ] M6: AI commentary for every ball without delaying feed; Q&A grounded in stored facts and refuses unsupported questions.
- [ ] M7: mobile-responsive UI, loading/empty/error states, keyboard and screen-reader basics.
- [ ] Always-live `demo`: at least one delivery every three seconds; verify actual deployed behavior and restart handling.
- [ ] Every required API and WebSocket contract tested.
- [ ] Verify LLM throughput, quotas and cost for sustained commentary before selecting provider.
- [ ] Test legal and illegal deliveries, innings endings, repeated cycles and sequence continuity.
- [ ] Test concurrent prediction and first-ball requests, duplicate submissions and retry-safe scoring.
- [ ] Test reconnect while new balls are being generated.
- [ ] Test chat limit boundaries and moderation failure.
- [ ] Test 50 live connections and record latency, loss and replay results.
- [ ] Phase 39 Security Check: review the controls listed in the roadmap, retest in-scope fixes and record remaining risks with evidence.
- [ ] Deploy, document setup and assumptions, check secrets and complete submission.
- [ ] Optional only after mandatory checks: Redis two-instance fan-out, grounded innings summary, bonuses.
