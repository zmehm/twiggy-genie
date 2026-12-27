> Current deployment update: application revision **b534a7e** was verified Live. A fresh public INR343 simulated checkout reached DELIVERED with details expanded throughout; all five timestamped stages accumulated live, and the final card remained expanded with five history entries. See [current readiness](../READINESS.md) and [browser evidence](public_expanded_history.json). Historical score estimates below are not new measured scores. Latest full run remains 31/40 on 58aabb5; failed-only reruns and limits are documented in the current readiness page. No original scoring changes or sample-intent reruns were made for this update.

# Submission readiness assessment

This is a provisional **89/100** reviewer estimate against the supplied rubric, excluding bonuses. It is not an official grade, a new intent-success score, or a prediction of hidden-test results. The earlier 79/100 local-only estimate is superseded by the public deployment and subsequent verification.

## Submission links and deployment

- [Public Genie app](https://twiggy-genie-6nco.onrender.com).
- MCP: `https://twiggy-genie-6nco.onrender.com/mcp`, Streamable HTTP with a per-user bearer token.
- [Public GitHub repository](https://github.com/zmehm/twiggy-genie).
- [Test-token instructions](../README.md#get-a-test-token).
- One Render Free service, Neon PostgreSQL and Groq `openai/gpt-oss-120b`.

The cloud uses a fresh Neon database seeded from the supplied catalogue, as authorized by the user. Existing local SQLite accounts and order history were left intact and were not copied. Conversations persist in the database. The streaming HTTPS model adapter no longer depends on the local Codex CLI. Render Free can sleep; the simulator catches up from persisted timestamps after wake-up.

## Rubric estimate

| Area | Estimate | Evidence and deductions |
| --- | --- | --- |
| Auth and data model | 9/10 | Salted scrypt, hashed expiring tokens, ownership checks and transactional writes. Auth limits remain process-local. |
| Commerce API | 14/15 | Seeded catalogue, combined filters, distance ETA, closed-restaurant rules and persisted lifecycle. Fixed travel speed and dataset open flags are demo assumptions. |
| MCP server | 19/20 | Eight typed tools, local Inspector evidence and public official-SDK checkout/isolation checks. Clients need bearer-header support; OAuth discovery is not implemented. |
| Agent quality | 16/20 | Recorded quantity edits, milder swaps and confirmation flows; public Groq checkout and recommendation fixes. Replies are slow, model behavior varies and the final public build has no new full-suite score. |
| Guardrails | 14/15 | Local allergen, diet, budget, injection and confirmation traps passed. Public confirmation replay and isolation checks passed. Adversarial language coverage is limited; external consent depends on truthful acknowledgement arguments. |
| Evals | 8/10 | Original full traces, separate targeted Groq retests and reproducible tool stress checks. Billed cost is unavailable; wording heuristics and pre-consent grading limit coverage. |
| Engineering | 9/10 | Public repo, live Render/Neon app, schema/seed scripts, docs and 45 passing local tests. Public database load, crash recovery and concurrent LLM-chat stress have not been established. |
| Total | **89/100** | Reviewer estimate only; bonuses excluded. |

## Recorded verification

| Check | Result and scope |
| --- | --- |
| Latest local tests | **45 passed in 14.14 seconds**, including commerce, auth, official MCP integration and recommendation/substitution regressions. One upstream Starlette deprecation warning remains. |
| Inline browser JavaScript | Syntax validation passed after the background cart-refresh fix. |
| Historical local MCP stress | **15/15** scenario families and **100/100** searches at concurrency 10; mean 0.936 seconds, P95 1.700 seconds. [Raw results](mcp_stress.json). These are not public PostgreSQL load measurements. |
| Public official-SDK smoke | Readiness, missing/invalid bearer rejection, eight typed tools, safe catalogue, cart, preview, placement, invalid/reused confirmation rejection, tracking, cancellation and cross-user isolation passed in **86.345 seconds**. [Evidence](public_mcp_smoke.json). |
| Public browser checkout | Groq search/cart calls, a live ₹286 Masala Dosa cart, explicit preview approval, placement, cleared cart and pushed tracking through DELIVERED were observed. This initial checkout preceded the exact-dish fix. |
| Targeted public recommendations | Bengaluru biryani returned no unrelated cards; Hyderabad showed four biryani cards. Plain dosa reported unavailability, asked before changing dishes and left the cart empty. [Evidence](public_search_fixes.json). Backend fix `f6a356a`, live UI fix `ab067ee`. |

Historical stress checks rejected all seven allergen traps, incompatible diets, closed/cross-city additions, relaxed hard caps, missing spending acknowledgements and missing/expired/changed/cross-user confirmations. Ten concurrent placements against one preview created one order. All eight injected descriptions were excluded from returned catalogue data. Lifecycle, late cancellation and combined search filters were also checked.

Background cart refresh now has its own in-flight flag, so it does not take the chat submission lock or overwrite an active edit. Exact-dish guards preserve recognized food phrases and reject mismatched additions. This does not prove correct interpretation of every unseen phrase.

## Full-suite results versus targeted retests

The latest recorded full Groq run remains **33/40 (82.5%)**, with **zero recorded violations in 39 captured states**. Intent 8 failed capture, so its safety state is unknown in that run. Mean latency was 78.840 seconds. The 91 captured calls average 2.275 over all 40 cases or 2.333 over the 39 captured cases; the former undercounts actual calls. Recorded usage was 284,754 tokens across 39 cases. Billed and estimated USD cost are unavailable. [Traces](groq40.jsonl), [summary](groq40-summary.json).

Subsequent targeted Groq checks passed **2, 8 and 30** together and **6** separately under the original assertions. They do not replace failed rows or establish a new full-suite percentage. The earlier local-model **37/40 (92.5%)** result is historical, not the public Groq build's score.

Dataset conflicts remain for **5, 15 and 29**: Pune has no requested Paneer Biryani, and Delhi/Pune have no requested Chicken Biryani listings. Asking before substitution is appropriate ordering behavior, but these cases still fail the original preview assertions. Neither catalogue nor criteria were changed to erase those failures.

## Scoring integrity and hash provenance

| SHA-256 | Artifact / interpretation |
| --- | --- |
| `4794fe8b4ea6269532a94b37b6b79584a8b1f4e844215daaf735f8b470024048` | Canonical score-function AST hash from UTF-8 source; checked by the current Groq wrapper and verified during this docs update. |
| `18d4568d88c73777a543f62f95f25e2ad97f5bb659003d343ccae1bb4cf63aba` | Legacy AST hash reproduced by incorrectly decoding the same UTF-8 source as Windows CP1252. This misinterprets Unicode literals; it is not a separate scoring policy or canonical runtime-source hash. |
| `81bf7ed6e5b26b55b858781e68ce4b3209a76b7946d63a4f8a74d6bc097d5ea0` | Historical whole grader file quoted for earlier runs, before capture repairs. This is not a current-file integrity claim. |

The canonical value is SHA-256 of UTF-8-encoded `ast.dump(score_node)`, with source read as `utf-8-sig`. The two AST values were reproduced from the same current source using the respective decodings. Browser NDJSON capture and the wrapper decoding guard were repaired; original score-function assertions, expected outcomes and denominator remain unchanged. [README details](../README.md#scoring-hash-provenance).

No evaluator code was modified and no sample intents were executed for this documentation update.

## Remaining submission limitations

1. Disclose Render cold starts and slow/rate-limited Groq replies. There is no latency SLA.
2. Keep historical full scores separate from targeted checks; do not claim a new full-suite score for the public build.
3. Explain the three catalogue conflicts and unavailable billed cost while preserving original scoring outcomes.
4. Prepare a walkthrough covering confirmation IDs in code, when Genie asks versus acts, and one failure/fix with evidence.
5. Unseen/adversarial language, public PostgreSQL concurrency and crash recovery remain verification gaps. Existing tests do not guarantee every hidden task.

No known public-access deployment blocker remains. Process-local rate limits, one-instance operation, demo account issuance and the absence of OAuth discovery remain documented operational limitations.

### Subsequent test-payment feature

The public app now uses explicit QR **test-payment mode**, with no real-money gateway connected. All 51 local tests passed in 16.04 seconds; targeted public API and browser checks passed ([evidence](public_test_payment.json)). Payment-test mode adds a REST/human payment step before order creation, including for MCP callers. Original eight-tool-only direct-checkout reproduction requires `TWIGGY_PAYMENT_MODE=demo`. The rubric estimate above predates this optional payment feature; it is not a newly measured score for payment-test mode. Original eval criteria and historical scores were not changed or rerun.

## Reproduction commands (not run for this update)

From the project root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/stress_mcp.py
.\.venv\Scripts\python.exe scripts/smoke_public.py https://twiggy-genie-6nco.onrender.com
```

The stress script uses an isolated temporary database and loopback server. The public smoke script creates fresh demo users and a simulated order, then cancels that order. Neither is a 40-intent agent evaluation. See the README for historical metrics, limitations and full/targeted-intent reproduction commands.
