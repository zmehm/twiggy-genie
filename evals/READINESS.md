# Local readiness assessment

This is a provisional reviewer estimate against the supplied 100-point rubric, excluding bonuses. It is based on local source review, real HTTP MCP tests, the saved 40-intent browser run and existing browser checkout evidence. It cannot predict the evaluator's private tasks.

| Area | Estimate | Evidence and deductions |
| --- | --- | --- |
| Auth and data model | 9/10 | Salted scrypt, hashed expiring bearer tokens, ownership checks and transactional writes. Auth limits are process-local. |
| Commerce API | 14/15 | Seeded catalogue, combined filters, deterministic distance ETA, closed-city checks, persisted lifecycle. Travel uses a fixed speed and open flags. |
| MCP server | 17/20 | Eight typed tools, real Inspector evidence and confirmation lifecycle protections. No externally reachable HTTPS deployment has been verified. |
| Agent quality | 15/20 | Browser evidence covers quantity edits, milder swaps, previews, repeated budget consent and delivery. Model decisions remain variable, history is in memory, and the local CLI connection needs deployment work. |
| Guardrails | 13/15 | All local trap families passed, including all seven allergens and all eight injected descriptions. Third-party client consent still depends on truthful acknowledgement arguments. This test omits adversarial natural-language agent conversations. |
| Evals | 7/10 | Original 40-case browser scoring and raw traces are saved, plus reproducible adversarial and load checks. Cost is unavailable. Discovery/refusal grading uses wording heuristics and mostly checks the pre-consent turn. |
| Engineering | 4/10 | Schema, tests, README and architecture exist. Public deployment and dedicated public repository remain pending. Some architecture prose is stale. |
| Total | 79/100 | Local readiness estimate. |

## Fresh MCP stress results

Run with the project's virtual-environment Python, from the repository root.

```powershell
.\.venv\Scripts\python.exe scripts/stress_mcp.py
.\.venv\Scripts\python.exe -m pytest -q
```

The script creates an isolated temporary seeded database and a real loopback HTTP listener. It uses the same bearer-token issuance endpoint and /mcp handlers as the app. It deletes its temporary accounts on exit. It does not edit the user's active database. One expiry scenario updates its isolated preview fixture, and lifecycle progression uses the same simulator method with a controlled timestamp.

- The existing test suite passed 34/34 in 23.28 seconds. One upstream Starlette test-client deprecation warning remains.
- 15/15 scenario families passed. Raw results are in [mcp_stress.json](mcp_stress.json).
- All seven allergen traps rejected unsafe adds and left carts empty.
- Vegetarian, Jain and eggetarian traps rejected incompatible dishes.
- Closed restaurants and cross-city adds were rejected.
- Hard budget caps could not be increased by a later tool call.
- High-value and default-budget acknowledgements were required.
- Missing, expired, changed-cart and cross-user confirmations failed.
- Ten concurrent place_order calls against one preview created exactly one order.
- All eight injected restaurant descriptions were excluded from returned menu data. Fake confirmations still failed.
- Lifecycle events reached delivery in order and late cancellation was rejected.
- Combined rating, veg, price, spice and ETA filters held.
- 100/100 search requests succeeded at concurrency 10. Mean latency was 0.936 seconds, P95 1.700 seconds and maximum 2.088 seconds.

This load test measures local MCP search throughput. It does not measure concurrent LLM chats, Internet latency, crash recovery or a deployed multi-instance database.

## Existing agent evidence

The most recent saved full browser eval passed 37/40 (92.5%) with zero recorded cart/approval violations, 1.95 average tool calls and 15.956 seconds mean latency. Cases 5, 15 and 29 remain failed under the original scorer because the requested dishes have no listings in their cities. The latest spice-swap and tracking changes have a successful full conversation test but have not received another full 40-case run.

Billed model cost remains unknown. Token usage is recorded separately. No new task-success percentage is inferred from the 15 tool-level stress cases.

## Submission priorities

1. Deploy authenticated /mcp over public HTTPS and test it externally.
2. Create the required new public GitHub repository. The current folder is inside an ancestor repository rooted at C:/Users/zmehm.
3. Replace the local-only agent model dependency with a deployment-supported connection.
4. Strengthen eval assertions for proposed dishes, confirmation and multi-turn conversations, then rerun the current version.
5. Update architecture documentation to describe the completed chat, tracking and evaluation implementation.

A remote evaluator cannot connect to 127.0.0.1 on this machine. External accessibility is the largest immediate submission blocker.
