# Assumptions and open questions

These are proposals, not confirmed evaluator rules. Organizer clarifications and official tests take priority.

1. Ball sequences start at 1; `since=0` requests the full history.
2. Overs are one-based in API requests and the UI.
3. `demo` repeats in cycles; the sequence keeps increasing across cycles. Records include a cycle identifier.
4. A prediction locks when the first delivery of the over starts, including an illegal delivery.
5. One prediction per user, match cycle, innings and over; reject duplicates.
6. Interpret 3 points for the “next one” as either adjacent bucket. Ask organizers to confirm.
7. Proposed scope: predictions only for the immediately upcoming eligible over. Clarify timing and whether other future overs are permitted.
8. Decide whether an innings-ending incomplete over is scored, and document the rule.
9. Decide whether leaderboard points reset per cycle or accumulate; make scope visible.
10. Match innings length must balance demonstrability and usable prediction windows; a ball every 3 seconds means roughly 18 seconds for a six-legal-ball over.
11. When AI moderation is unavailable, reject new chat with a service error rather than publish unmoderated messages.
12. Provision admins via a server-side setup process, never public signup.
13. Confirm submission deadline/time zone, live-link expectations, any additional response schemas, and permitted hosting/API budgets.
14. Which reads and WebSocket subscriptions allow anonymous fans? Confirm error responses for invalid cursors, unknown matches and denied access.
15. Define how to display overs and run rate before the first legal ball, how extras count toward each statistic, and how to rank tied fans.
16. Define simulator restart behavior and the admin simulate operation. An admin request during normal play must preserve delivery order.
17. Define how a client receives commentary that arrives after its ball and retrieves it after reconnecting. Check provider throughput and retry costs before selecting an LLM.
