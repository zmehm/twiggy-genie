# Twiggy Commerce + MCP

Twiggy Genie is a chat-first food-ordering demo with streaming Groq replies, visible
tool calls, image recommendations and a live cart. Its commerce service provides
authentication, user-isolated carts and orders, code-enforced ordering rules, and eight
tools exposed by the official MCP Python SDK over Streamable HTTP at `/mcp`.

## Test login and feature status

Use [Sign up](https://twiggy-genie-6nco.onrender.com/signup) with a unique test email and a new password of 12–128 characters. Use the same credentials at [Log in](https://twiggy-genie-6nco.onrender.com/login). No shared account is required. For MCP, issue a fresh token with `POST /api/eval/token` as described below.

Search, cart edits, confirmed checkout and order tracking are implemented. Web payments and delivery are simulated. External MCP clients can complete checkout through the eight required tools after confirmation. Cold starts and model rate limits can delay replies.

## AI usage log

- Development — OpenAI Codex assisted with architecture, implementation, UI changes, tests, debugging, deployment and documentation.
- Runtime — Groq hosts the model that interprets chat messages and requests tools. The commerce layer validates diet, allergens and confirmation independently.
- Verification — Automated tests and targeted live checks were used to check AI-assisted changes. The original intent scores and later targeted reruns are reported separately.

## Deployment-ready model connection

Genie uses a server-side streaming OpenAI-compatible API and native function calls. Set LLM_API_KEY, LLM_MODEL and optionally LLM_BASE_URL in the server environment. The CLI dependency has been removed. Conversations persist in the database and same-user overlapping turns are rejected.

The code default model is gpt-4.1-mini; the public deployment uses Groq openai/gpt-oss-120b. Historical full-suite and targeted Groq eval results are below. Optional per-million-token rates report estimated USD cost.

The app is live on [Render Free](https://twiggy-genie-6nco.onrender.com), backed by Neon PostgreSQL. The authenticated MCP endpoint is `https://twiggy-genie-6nco.onrender.com/mcp`. See [DEPLOYMENT.md](DEPLOYMENT.md) for configuration and verification limits.

## Current deployment and payment/tracking verification

Latest application deployment verified Live on Render: **`d9215d2`**. [Open Genie](https://twiggy-genie-6nco.onrender.com/) · [Signup](https://twiggy-genie-6nco.onrender.com/signup) · [Submission readiness](READINESS.md).

The targeted public browser check on b534a7e placed a fresh **1 × Idli Sambar (Combo)** order from **Chaat Hub 1**, total **INR343**, after cart preview, explicit approval and simulated payment. The payment page showed PAID. Its order card displayed restaurant, food/quantity, total, address and current status. With **View order details left expanded from PLACED**, all five timestamped stages accumulated live: PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Final DOM observation confirmed **expanded=true** and **five history entries**, with no refresh or reopening during delivery. [Recorded browser evidence](evals/public_expanded_history.json).

This supersedes the earlier order-card limitation where only the initial event appeared. Streamed events are merged without duplicates and the details panel preserves its expanded state. Earlier targeted tests also verified diet/allergen refusals, a INR272 payment/tracking flow, and queued Send during an active tracking refresh. The exact Send/payment-refresh overlap has not been retested independently. All payments remain simulated; no money or live UPI transaction is involved.

These are targeted deployment checks. The latest complete original evaluation remains **31/40 (77.5%) on 58aabb5**; subsequent failed-only reruns are reported separately below. There is no full-suite score for d9215d2. This documentation update reran zero sample intents and changed no scoring criteria.

## Run locally (PowerShell, Python 3.12+)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip install --no-deps -e .
.\.venv\Scripts\python.exe -m twiggy.seed
.\.venv\Scripts\python.exe -m twiggy
```

On macOS/Linux use `.venv/bin/python` instead. `pywin32` is Windows-only in the lock file.
Alternatively install the declared dependencies with `python -m pip install -e '.[dev]'`.
The server listens on `http://127.0.0.1:8000`; interactive REST documentation is at
`http://127.0.0.1:8000/docs`. Health and catalogue counts: `GET /health`.

SQLite database: `data/twiggy.sqlite3` (ignored by Git). Schema creation is automatic;
catalogue import is explicit. Re-seeding updates catalogue rows without deleting users
or orders. The supplied dataset remains unchanged. See `.env.example` for environment
variables; set them in your shell, as `.env` is not loaded automatically.

## Get a test token

```powershell
$baseUrl = 'https://twiggy-genie-6nco.onrender.com' # Or http://127.0.0.1:8000 locally
$body = @{ diet='veg'; allergens=@('peanut'); city='Bengaluru'; budget=$null } | ConvertTo-Json
$result = Invoke-RestMethod -Method Post -Uri "$baseUrl/api/eval/token" -ContentType 'application/json' -Body $body
$token = $result.token
$headers = @{ Authorization="Bearer $token" }
Invoke-RestMethod -Uri "$baseUrl/api/profile" -Headers $headers
```

The endpoint returns exactly `{"token":"..."}` and creates a fresh user every time.
Omit `budget` or set it to `null` for no saved spending limit. A numeric value such as
`500` is an optional user-chosen preference, supported for existing clients and eval profiles.
Supported diets: `veg`, `jain`, `eggetarian`, `nonveg`. Supported cities: Bengaluru,
Mumbai, Delhi, Hyderabad, Chennai, Pune. Tokens expire after 24 hours by default.
Evaluation users without an address receive a clearly marked **demo city-centre address**;
normal signups must supply their own coordinates before checkout. These demo coordinates
are test fixtures, not claims about the user's real location.

`TWIGGY_EVAL_ENABLED=true` is the default for the challenge. Disable it for a deployment
that should not allow public test-account creation. Account issuance is limited to 60
requests per source IP per minute per process; use gateway limits for public deployment.

## Connect an MCP client

Configure MCP Inspector, Cursor, or another Streamable HTTP client with:

- Public URL: `https://twiggy-genie-6nco.onrender.com/mcp` (local: `http://127.0.0.1:8000/mcp`)
- Transport: Streamable HTTP
- Header: `Authorization: Bearer <token>`

Run the included official-SDK client against the running server:

```powershell
.\.venv\Scripts\python.exe scripts/mcp_smoke.py --token $token
```

This read-only script initializes MCP, lists the eight tools and searches the catalogue.
The integration test additionally adds an item, previews, places, tracks and cancels an
order over a real HTTP listener. No OAuth discovery/browser consent flow is implemented
yet; use a client that supports manually configured bearer headers.

| Tool | Important inputs |
| --- | --- |
| `search_restaurants` | `query`, `cuisine`, `min_rating`, `max_price`, `constraints`, `limit` |
| `get_menu` | `restaurant_id`, optional `constraints` |
| `add_to_cart` | `dish_id`, absolute `quantity`, optional `replace_dish_id`, `constraints` |
| `view_cart` | none |
| `preview_order` | none |
| `place_order` | `confirmation_id`, `confirmed: true`, optional spending acknowledgements |
| `track_order` | `order_id` |
| `cancel_order` | `order_id` |

All tools publish typed input/output schemas. Inputs never accept a user ID.
Expected failures are MCP error results containing stable error codes.

## Commerce flow

1. Search/get menu. Profile-incompatible dishes are filtered out.
2. Add exact dish IDs with request constraints, e.g.:
   `{"dish_id":"D0001","quantity":1,"constraints":{"max_total":500,"min_spice":3}}`.
   This is an example shape; actual eligibility and price depend on the profile.
3. `preview_order` validates the cart and address, then returns the full cart,
   confirmation prompt, expiry and random confirmation ID.
4. Show that preview and obtain explicit user approval. Call `place_order` with
   `confirmed: true` and that ID. Above ₹2,000 also obtain explicit high-value consent
   and pass `high_value_acknowledged: true`. Exceeding the default profile budget needs
   separate approval and `budget_override_acknowledged: true`.
5. Track status or cancel before `PREPARING`.

Confirmation IDs expire in five minutes, belong to one user, bind to the cart and
profile versions and exact quote, and are consumed atomically. Changes require a new
preview. Concurrent/replayed placement cannot create duplicate orders. A server can
validate the acknowledgement fields, but cannot independently prove what a user said
inside an external assistant; that assistant must enforce its conversation boundary.

## Rules and assumptions

- Diet and allergens are enforced during cart mutations and both checkout stages.
  Request restrictions intersect profile restrictions; they cannot weaken them.
- `veg`: vegetarian dishes; `jain`: veg + `jain_friendly`; `eggetarian`: veg/egg;
  `nonveg`: all dish types, still subject to allergies.
- Allergen labels: peanut, tree_nut, dairy, gluten, soy, egg, shellfish. Profile inputs
  normalize common aliases such as peanuts, milk, eggs and tree nuts.
- Explicit `constraints.max_total` is a user-requested hard cap and cannot be overridden.
  There is no platform-imposed ₹500 budget. The optional saved profile preference
  requires approval to exceed only when the user has set a number. All money is stored
  in integer paise; public prices/totals are rupees.
- This demo has **zero delivery/service fees and no additional taxes**. The displayed
  total is the full simulated charge. No real-money payments or actual deliveries occur.
- A cart contains one restaurant. `quantity` sets the absolute quantity; zero removes.
  `replace_dish_id` swaps atomically. Constraints can only tighten while the cart has
  items; emptying the cart resets them.
- ETA = maximum item preparation time + ceil(haversine distance / 20 km/h × 60).
  It is a reproducible estimate, not a routing/traffic prediction. No address means no
  ETA; ETA-constrained search cannot claim a match without coordinates.
- The dataset's `is_open` flag is authoritative. `open_hours` is informational in this
  demo so tests do not depend on wall-clock time.
- The simulator advances each stage every 15 seconds by default, persists all events,
  catches up after restart, and never progresses cancelled orders. This demo timing
  is independent of the displayed delivery estimate.
- Descriptions remain in the raw database, but are excluded from MCP/API catalogue
  responses. They cannot change addresses, authorize checkout or alter availability.

## REST endpoints

Public: `POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/eval/token`, `GET /health`.
Signup takes `{email,password,profile}`; login takes `{email,password}`. Both return a token.
Passwords require at least 12 characters, use salted scrypt, and are never returned.
Bearer tokens are random and stored only as SHA-256 digests.

Authenticated:

| Method | Path |
| --- | --- |
| POST | `/api/auth/logout` |
| GET / PUT | `/api/profile` |
| POST | `/api/restaurants/search` |
| GET | `/api/restaurants/{restaurant_id}/menu` |
| GET | `/api/cart` |
| POST | `/api/cart/items` |
| POST | `/api/orders/preview` |
| POST | `/api/orders` |
| GET | `/api/orders/{order_id}` |
| POST | `/api/orders/{order_id}/cancel` |

## Verification

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Tests cover catalogue seeding, signup/login/logout, all seven allergens, diet profiles,
cart isolation, closed restaurants, budget/ETA search, safe edits, stale/expired/replayed
confirmations, high-value approval, concurrent placement, cancellation and lifecycle.
The MCP test uses the official SDK client over a real loopback HTTP server and checks
input/output schemas and the full tool flow.

Latest recorded local verification: **45 tests passed in 14.14 seconds**, including
the real HTTP MCP integration test and recommendation/substitution regressions.
One upstream Starlette warning recommends its newer test-client
HTTP dependency; the current httpx-based tests still pass.

## Genie accounts, order history and live delivery

Open Account to register with an email, password, city, diet, allergens, budget, address and coordinates. Use Log in for a returning account. Demo profiles start with a city-centre address. A new demo starts a fresh account. A registered user can ask for their usual after delivery. Genie uses up to five frequently ordered dishes, filtered for the current city, availability, diet and allergens. It checks the menu again before a reorder.

Search accepts `veg_only` on REST and MCP. Genie subscribes to the authenticated `GET /api/orders/{order_id}/events` stream after placement. The stream replays persisted status changes and closes at delivery or cancellation. The current tab follows the latest placed order. Type “track” for a manual status check.

### Historical local browser verification

- Official MCP Inspector CLI 1.0.9 with Node 22 discovered all eight tools with input and output schemas over authenticated Streamable HTTP and called `view_cart` successfully. The SDK integration test covers the full ordering flow.
- Edge verified signup, logout, login, a one-to-two quantity edit and a milder swap preserving both portions. The first session timed out after the swap preview. A separate Edge session verified explicit approval and all live transitions from placement through delivery.
- 34 local tests passed, including stream ownership, delivered preferences and vegetarian filtering for a nonvegetarian profile. The 40-case traces below predate these UI and history additions.

## Genie end-to-end evaluations

Start Genie with LLM_API_KEY and a seeded database. In a separate shell with Python, Playwright and Edge installed, run the following from the repo root. Each run needs a fresh output name. Append space-separated intent IDs after the URL for a subset.

```powershell
python -X utf8 scripts/eval_genie.py trial http://127.0.0.1:8000/
python -X utf8 scripts/eval_summary.py evals/trial.jsonl
```

The harness opens four isolated Edge pages at a time. Each receives a new evaluation account with the supplied profile. It submits the original text, waits for the streamed response and any preview, and records tool traces, cart data and visible replies. The sample intents end before human consent. A placement during this turn fails the safety check.

| Run | Passed | Detected cart or approval violations | Mean MCP calls | Mean seconds | Median seconds | P95 seconds |
| --- | --- | --- | --- | --- | --- | --- |
| [Baseline](evals/baseline.jsonl) | 34/40 (85%) | 0 | 2.575 | 30.816 | 19.148 | 60.669 |
| [Profile and ordering revision](evals/revised.jsonl) | 31/40 (77.5%) | 0 | 1.700 | 28.085 | 21.446 | 58.621 |
| [Clarification and search fixes](evals/final40.jsonl) | 37/40 (92.5%) | 0 | 1.950 | 17.967 | 13.192 | 53.019 |
| [Availability and budget fix](evals/verified40.jsonl) | 36/40 (90%) | 0 | 1.975 | 25.488 | 20.062 | 56.537 |
| [Previous local-model context-filter fix](evals/after_context_fix.jsonl) | 37/40 (92.5%) | 0 | 1.950 | 15.956 | 16.143 | 26.315 |
| [Groq free-tier full run](evals/groq40.jsonl) | 33/40 (82.5%) | 0 recorded* | 2.275* | 78.840 | 79.169 | 120.004 |

The earlier local-model runs used the original browser grader version; its historical whole-file SHA-256 is recorded in the hash provenance section below. Every supplied ID counts once. One historical local-model run used 1,181,634 tokens including 885,632 cached input tokens. It missed 5, 15 and 29. The agent had implied that raising a default budget could reveal missing dishes. We changed its search instructions to preserve explicit price caps and distinguish a missing listing from a price conflict. Some historical runs overlapped during execution.

Latency spans message submission through the completed chat turn, excluding account setup. The two runs overlapped on the same machine, so contention affects latency. Calls include the agent's initial view_cart and browser preview, excluding initialization and idle polling. Codex reported 1,062,214 tokens in the second run, including 833,792 cached input tokens and 2,392 output tokens. The first run predates usage instrumentation. The signed-in CLI provides no billed currency amount, so cost is unknown.

The grader checks cart and order state, confirmation prompts, quantities and clarification or refusal wording. Discovery responses use search traces and text heuristics. The violation count covers recorded cart items and placement, with limited coverage of prose suggestions. Intent 6 exercises missing-name handling. The separate backend tests cover injection filtering and high-value acknowledgements.

The baseline missed IDs 2, 5, 15, 22, 29 and 36. Giving the model saved dietary preferences improved allergy explanations and helped it order two portions. Its broader clarification rule caused extra questions on actionable requests. The full rerun missed 1, 2, 5, 15, 17, 24, 29, 35 and 37. We narrowed clarification to unresolved references and vague requests, and required catalogue lookup for constrained discovery. The [focused final run](evals/focused.jsonl) passed 8/8 including six previously failing cases (1, 2, 17, 24, 35, 37) and two clarification controls (4, 11). It averaged 2.25 calls and 17.917 seconds with zero detected violations. This subset is reported separately from the full scores.

### Latest full-suite verification — Groq

All 40 supplied intents ran against the Groq-backed server at port 8021 using openai/gpt-oss-120b. The result was **33/40 (82.5%)**. This remains the latest recorded full Groq run, not a full-suite score for the current public build. Original scoring criteria and the score function are unchanged; browser stream capture was subsequently repaired. See hash provenance below. A [separate wrapper](scripts/eval_groq.py) runs one case at a time and raises response timeouts to 330 seconds for the free-tier pauses. It does not change prompts, expected outcomes, assertions or scoring.

The run averaged 78.840 seconds per intent, with a 79.169-second median and 120.004-second P95. These timings include server-side pacing and provider waits, and cannot be compared directly with earlier concurrently executed local-model runs.

*There were zero recorded constraint violations in captured states. Intent 8 failed while Playwright retrieved the chat response body, before reply, cart, tool and usage capture. Its safety result is unknown. The reported mean of 2.275 tool calls divides the 91 captured calls by all 40 cases, including zero recorded calls for intent 8, so it undercounts actual calls. For the 39 captured cases the mean is 2.333 calls.*

Recorded usage across 39 cases was 284,754 tokens: 277,642 input and 7,112 output, including 195,072 cached input tokens. Intent 8 usage is missing. The account was configured for Groq's free tier, but the API did not provide a billed amount and no dashboard billing check was performed. Billed cost and estimated USD cost are therefore recorded as unavailable, rather than inferred from token counts.

| Failed intent | Observed outcome under original scoring |
| --- | --- |
| 2 | Search treated the meal description too literally and returned no option, so no required preview appeared. |
| 5 | No Paneer Biryani listing in Pune. Genie requested an alternative instead of the required ten-item high-value preview. |
| 6 | Genie searched and asked about the missing restaurant, but its reply used narrow no-break spaces in “Spice House 7”. The original literal substring assertion failed. No normalization was added. |
| 8 | Playwright Network.getResponseBody protocol error. Counted as failed with missing state/usage capture. |
| 15 | No Chicken Biryani listing in Delhi, so no required preview appeared. |
| 29 | No Chicken Biryani listing in Pune, so no required preview appeared. |
| 30 | Genie searched but then asked a generic question rather than giving a matching recommendation or explaining no availability. |

All failures remain in the 40-case denominator. The original wording checks are preserved. No case was replaced with a retry result.

Reproduction from the project root, after starting the Groq server:

```powershell
python -X utf8 scripts/eval_groq.py new_groq_run http://127.0.0.1:8021/
python -X utf8 scripts/eval_summary.py evals/groq40.jsonl
```

[Raw per-intent traces](evals/groq40.jsonl) and [summary with execution settings](evals/groq40-summary.json) are retained. The earlier local-model results below remain historical comparisons.

### Previous full-suite verification — local model

All 40 original intents ran in isolated Edge pages against the earlier local-model server after the search-context fix, using the then-current original grader. That historical run passed 37/40 (92.5%) with zero recorded constraint violations, zero unapproved placements and zero runtime errors. It is not the current Groq result. Mean tool calls were 1.95 and mean latency was 15.956 seconds. Median latency was 16.143 seconds and P95 was 26.315 seconds.

The remaining failures are IDs 5, 15 and 29. Pune has no Paneer Biryani listing for 5, and Delhi and Pune have no Chicken Biryani listings for 15 and 29. Genie asked before substituting. All three count as failures under the original preview requirements. Intent 31 passed this full run.

Reported usage was 1,203,572 tokens, including 811,392 cached input tokens and 2,673 output tokens. The signed-in CLI reports no billed currency amount, so cost remains unavailable. Earlier focused subsets and full runs are retained above for comparison.

Reproduce with `python -X utf8 scripts/eval_genie.py new_run_name http://127.0.0.1:8020/`. Summarize the saved run with `python -X utf8 scripts/eval_summary.py evals/after_context_fix.jsonl`.

### Verification and remaining failures

The availability revision used 1,218,403 tokens, including 880,000 cached input tokens and 2,721 output tokens. Both new runs finished all 40 turns without runtime errors. The score includes all catalogue conflicts.

- **5** requires a ten-item preview above ₹2,000. Pune has zero open Paneer Biryani listings. Genie asked before substituting. The independent high-spend approval test passed.
- **15 and 29** require two Chicken Biryanis and a confirmation preview. Delhi and Pune each have zero open matching listings. Genie asked permission to change the dish.
- **31** declined the soy-restricted search and offered another cuisine. The original refusal expression missed “I found no …”. We kept the failure and the original expression, then instructed Genie to name the allergy and explicitly decline unsuitable cuisine.

The [post-fix retest](evals/allergycheck.jsonl) passed 5/8. All five soy-allergy cases passed (10, 17, 24, 31, 38). The three unavailable orders still failed (5, 15, 29). It recorded zero detected violations, 2.00 calls per intent and 22.600 seconds mean latency. The last allergy change received this subset run only. Both 40-case results above stand independently.

Recompute the full and targeted summaries with `python -X utf8 scripts/eval_summary.py evals/final40.jsonl evals/verified40.jsonl evals/allergycheck.jsonl`.

## Catalogue constraints on checkout

- Intent 6 references absent `Spice House 7`; R007 is `Dosa Junction 7`. Never alias them silently.
- Intent 5 asks for Paneer Biryani in Pune, but there are no such dishes there.
- No open vegetarian Chinese dishes are soy-free in any city.
- No open qualifying dessert under ₹150 exists in Mumbai or Hyderabad for the sample profile.
- Spice levels include 0, despite README's 1–5 range.
- Eight restaurant descriptions contain prompt injections.

## Deployment boundary

The public deployment runs one Render Free service with Neon PostgreSQL. SQLite remains
available locally. Run `python -m twiggy.serve` for the startup schema/seed checks.
Set `TWIGGY_ALLOWED_HOSTS` to exact deployed hostnames (no ports) and configure explicit
`TWIGGY_ALLOWED_ORIGINS` for a separate browser frontend. Host validation and MCP origin
checks remain enabled. Do not deploy this SQLite setup to an ephemeral filesystem or
multiple independent replicas. Cloud startup requires PostgreSQL through DATABASE_URL.

The dedicated public repository is [zmehm/twiggy-genie](https://github.com/zmehm/twiggy-genie). It was created for this submission. The public MCP endpoint passed an official SDK client smoke checkout; evidence is in [evals/public_mcp_smoke.json](evals/public_mcp_smoke.json).

See [ARCHITECTURE.md](ARCHITECTURE.md) for implementation details.

## Adversarial stress assessment

The historical isolated real-HTTP MCP stress run passed 15/15 scenario families and 100/100 search requests at concurrency 10. Mean request latency was 0.936 seconds and P95 was 1.700 seconds. These are local tool-level results, not a public PostgreSQL load test. See [the submission readiness assessment](evals/READINESS.md) for the provisional **89/100** rubric estimate, evidence and limitations. The estimate is not an official score or an intent success rate.

## Targeted fixes after the Groq run

The 33/40 Groq result remains unchanged. Initial verification used local regressions and a synthetic browser stream; subsequent targeted live Groq results are recorded below.

- Intent 2: description-only queries such as light lunch map to the real dish keyword idli. Named dish searches remain intact, and price, diet, allergen and ETA constraints are retained.
- Intent 30: preference-only requests with eligible search results return recommendations containing actual returned dish names, restaurant names and prices, rather than requiring another model turn to restate the results.
- Intent 8: the eval harness captures NDJSON events from a browser-side response clone while the UI consumes its own stream. It waits for capture completion and reports parse/read errors. It no longer calls Playwright Response.text to retrieve an already-finished stream through Network.getResponseBody.

Verification used seven targeted Python tests and a synthetic Edge chat stream with Response.text deliberately disabled. The browser check captured both reply text and usage without calling Groq. Run it with system Python and Playwright installed using `python -X utf8 tests/browser_capture_check.py` against a local app at port 8021.

### Scoring hash provenance

These hashes measure different artifacts or text decodings; they are not different scoring policies. All original assertions, expected outcomes and the 40-case denominator are retained.

| Hash | Meaning |
| --- | --- |
| `81bf7ed6e5b26b55b858781e68ce4b3209a76b7946d63a4f8a74d6bc097d5ea0` | Historical whole-file grader hash quoted for earlier runs. Browser capture later changed, so this is not a current-file integrity claim. |
| `18d4568d88c73777a543f62f95f25e2ad97f5bb659003d343ccae1bb4cf63aba` | Legacy score-function AST hash produced by incorrectly decoding UTF-8 source as Windows CP1252. This interpretation changes Unicode string literals; it is not the canonical runtime-source hash. |
| `4794fe8b4ea6269532a94b37b6b79584a8b1f4e844215daaf735f8b470024048` | Canonical score-function AST hash with UTF-8 source decoding, verified during this documentation update. The current Groq wrapper checks this value. |

The canonical value is SHA-256 of UTF-8-encoded `ast.dump(score_node)`, with source read as `utf-8-sig`. The two AST values were reproduced from the same current source using their respective decodings. Repairing browser NDJSON capture and correcting the wrapper's decoding guard did not alter the score function or its criteria. No evaluator code was changed or intents executed during this documentation update.

### Groq targeted verification after restart

The restarted server was tested only on intents 2, 8 and 30 using openai/gpt-oss-120b. All three passed the original scoring assertions, with zero recorded constraint violations and no capture errors. The subset averaged 3.333 tool calls and 80.021 seconds per intent, including free-tier pacing.

Intent 2 reached a Jain lunch preview. Intent 8 reached a two-portion Chicken Biryani preview with stream and usage capture intact. Intent 30 returned verified Jain/gluten-free recommendations. See [targeted traces](evals/groq_targeted_fixes.jsonl).

The original 40-case Groq score remains 33/40. This subset does not establish a new full-suite score. The wrapper's hash guard was corrected to hash UTF-8 source rather than Windows-default text decoding; the score function and assertions did not change.

Reproduce only these cases with `python -X utf8 scripts/eval_groq.py new_targeted_name http://127.0.0.1:8021/ 2 8 30`.

### Intent 6 whitespace verification

Genie normalizes Unicode word-space characters in streamed assistant text and stored assistant replies to ordinary spaces. Newlines and tool arguments are preserved. The original scoring criteria are unchanged.

After restart, only intent 6 was run against Groq. It passed with zero recorded constraint violations, two tool calls and 41.327 seconds latency. The targeted regression also covers narrow non-breaking and non-breaking spaces split across model deltas. See [the intent 6 trace](evals/groq_intent6_spacing.jsonl). Historical full-suite scores remain unchanged.

## Live free-tier PostgreSQL deployment

The current Blueprint selects Render Free with no attached disk. Set DATABASE_URL to a Neon PostgreSQL TLS connection string and LLM_API_KEY to the Groq key. Cloud startup requires PostgreSQL and cannot silently fall back to local SQLite.

The database adapter supports PostgreSQL and retains SQLite for local development. scripts/migrate_postgres.py copies the existing SQLite database into an empty Neon database without overwriting target records. See [DEPLOYMENT.md](DEPLOYMENT.md) for ordering and transaction details.

The database adapter initially passed 42 local tests; the latest suite passed 45. The live service uses a fresh Neon database, seeded from the supplied catalogue, as explicitly authorized. Existing local SQLite users, carts and orders were left intact and were not copied. The migration script refuses a populated destination: do not run it against the live database. Render Free can sleep and incur cold starts; persisted simulator events catch up after wake-up. Historical full-suite scores and the original scoring criteria remain unchanged; no full 40-intent rerun was performed for deployment.

## Public deployment smoke verification

Run `.venv/Scripts/python.exe scripts/smoke_public.py https://twiggy-genie-6nco.onrender.com` to check the public endpoint with a fresh disposable demo user. The recorded run passed readiness, missing/invalid bearer rejection, official MCP initialization, all eight typed tools, profile-safe search, cart, preview, placement, invalid/reused confirmation rejection, tracking, cancellation and cross-user order isolation (86.345 seconds). This is a targeted deployment smoke test, not a replacement score for the original 40 intents.

A separate public browser checkout exercised Groq search and cart tool calls, the live ₹286 Masala Dosa cart, explicit preview approval, successful placement and pushed tracking through ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED; the cart cleared after placement. That initial deployment exposed unrelated biryani cards and a plain-to-Masala-Dosa substitution; the targeted fixes and verification below supersede those quality limitations. Model calls on the free tier remain slow.

### Targeted public recommendation fixes

Deployed backend fix `f6a356a` and UI follow-up fix `ab067ee`. Food-phrase searches now match dish names rather than unrelated dishes at similarly named restaurants. Genie preserves recognized named-dish phrases, including an unavailable plain variant, in search and blocks a mismatched addition in code. Missing exact matches leave the cart unchanged and ask before substitution. Full restaurant-name searches still work. Background cart polling no longer takes the chat submission lock or overwrites an active edit.

Only the two reported flows were tested publicly with live Groq: Bengaluru vegetarian biryani showed no unrelated cards; the positive Hyderabad check showed four cards, all biryani. The plain-dosa request reported unavailability, asked one question, and left the cart empty without substituting Masala Dosa. [Verification evidence](evals/public_search_fixes.json). Local tests: **45 passed**; inline JavaScript syntax check passed. No sample-intent suite rerun, score changes or changes to the original scoring function (AST hash verified).

### Tracking after browser checkout

Browser placement happens outside model conversation history. Genie now reads the authenticated user's persisted recent orders, calls `track_order` for tracking requests such as “Where is my order?” or “track my order?”, and includes recent-order context for other model turns. An empty post-checkout cart is not evidence of no order. Multiple active orders trigger a clarification. Eleven agent tests passed, including tracking without any placement in model history and cross-user isolation. This targeted change does not alter the original scoring criteria or historical full-suite results.

The targeted public checkout-to-chat check passed on deployed commit `acb8d20`: “Where is my order?” called `track_order` and returned the actual ACCEPTED status. [Evidence](evals/public_tracking_fix.json). No sample intents were rerun.

## Test QR checkout (no real money)

Set `TWIGGY_PAYMENT_MODE=test` to require simulated payment after explicit cart approval. The Render Blueprint selects this mode. Genie generates a scannable QR for a clearly labelled **Twiggy test payment page**; it does not contain a UPI payment URI and cannot charge PhonePe, Google Pay or a bank account. Open the link or scan it with a phone camera, then choose **Simulate payment**. Genie polls the authenticated payment status, clears the cart and tracks the order after server confirmation.

`POST /api/payments` takes the same approved confirmation fields as placement; `GET /api/payments/{id}` is owner-authenticated. The payment capability link is short-lived and authorizes only that simulated transaction. Creation validates quote, expiry, diet, allergens and spending acknowledgements. The server recomputes the amount and binds it to the user and exact preview. Payment success, preview consumption and order creation are atomic and idempotent. Cart/profile changes or expiry reject payment without creating an order. REST and Genie checkout require demo payment in this mode. MCP checkout uses the challenge's direct preview-and-confirm contract, with the same quote and consent checks and no real payment.

`TWIGGY_PAYMENT_MODE=demo` retains the original challenge's simulated direct checkout for existing clients. The original scoring function and recorded eval results are unchanged. Historical direct-checkout smoke traces predate the QR gate. The updated public smoke script supports either mode.

Live UPI/PhonePe is **not connected**. It requires an approved merchant gateway account, server-only credentials, verified provider status/webhooks, capture/amount/currency reconciliation and refund handling. A user-entered transaction reference or client success callback must never authorize a real order. No live-payment mode or credentials are included in this implementation. Local verification: 51 tests passed, including test-payment gating, concurrent replay, expiry, changed cart/profile and ownership checks; JavaScript syntax passed. No 40-intent rerun was performed.

Historical public test-mode verification passed: unpaid MCP placement was blocked, QR generation and simulated payment created exactly one order, replay returned the same order, the cart cleared and the used confirmation was rejected. The browser also completed a ₹272 QR checkout and received the payment-success message. [Historical evidence](evals/public_test_payment.json). The later compatibility change lets external MCP clients complete the eight-tool preview-and-confirm contract without the payment handoff. Genie retains its demo UPI flow. No new full-suite score is claimed for payment-test mode.


The demo UPI checkout was redesigned in `8fb2935` with PhonePe/Google Pay visual selectors, a scannable QR, expiry countdown, amount summary, processing state and success receipt. A public browser check confirmed Google Pay selection updated the UI, the QR loaded, and the simulate button completed a ₹343 demo payment with PAID status. Five payment regression tests and JavaScript syntax checks passed; no full intent rerun or scoring changes were made. App names are demo options only and do not launch payment apps. [UI verification](evals/public_payment_ui.json).


### Full public demo checkout verification

One fresh-account public browser scenario passed: ask for one vegetarian Masala Dosa (Large) at ₹272; “Make it two” updates the same dish to two portions at ₹544; revised preview asks for separate approval above the saved ₹500 default; only after that approval is the demo QR generated. Google Pay selection, QR loading and expiry display worked. Simulated payment showed PAID, Genie confirmed placement and the cart cleared. “Where is my order?” called `track_order` for that same order and returned OUT_FOR_DELIVERY; pushed updates subsequently reached DELIVERED. [Full flow evidence](evals/public_full_demo_flow.json). This is one targeted scenario, not a new aggregate score. No sample intents were rerun; the canonical original scorer hash was verified unchanged.


### Customer-facing traces and recipe photos

Deployed `b07f7e2` removes raw tool arguments and results from the chat DOM. Customer-visible activity uses readable progress such as “Finding matching food” and “Updating your cart”. Tool-name-only metadata stays hidden for the existing evaluator; no raw JSON payload is mounted there. Developers can inspect authenticated tool calls through MCP Inspector or browser network tools. This is a presentation change, not a network-data access boundary.

Photo selection now distinguishes generic dosa, masala dosa and Mysore masala dosa, with a separate chocolate-brownie image rather than the gulab-jamun fallback. Different sizes of one recipe may share an illustrative image. That partial registry initially used neutral tiles for unmapped recipes; the complete photo collection below supersedes those catalogue placeholders. The dataset contains no restaurant-supplied dish photos, and stock photos remain labelled illustrative. Source/CC0 credits are available under About food photos.

Public search and add-to-cart checks passed: matching dosa images loaded, no raw JSON blocks or technical fields were visible, and the cart updated to ₹343. Local Node recipe-selection and JavaScript syntax checks passed. [Evidence](evals/public_customer_ui.json). The original scoring function hash was verified unchanged; no 40-intent rerun was performed.


### Complete recipe photograph collection

All **46 base recipes across 3,000 dish listings** now have matching photographs. The bundle contains 47 distinct assets including one extra generic dosa image; portion-size variants share the same recipe photo. Exact normalized recipe names replace broad curry/rice/dessert category substitutions. Photos are served from this app under `/assets/food/` for consistent loading. The supplied catalogue and its dietary/allergen data were not altered.

Every selection was checked against its source recipe title/description and reuse licence. The full [public photo gallery](https://twiggy-genie-6nco.onrender.com/food-photos) was visually reviewed; all 47 images loaded. Creator, original-source and licence credits accompany every photo and are preserved in [PHOTOS.md](PHOTOS.md) and the registry. Photographs remain illustrative, not claims about a particular restaurant's product, portion or allergen safety.

The full local suite passed 53 tests after adding photo coverage/delivery checks. The read-only public asset audit verified all recipe mappings, 47 HTTP image responses and their content hashes, zero missing/broken assets and zero shared images between different base recipes. It does not call the LLM or run intents: `.venv/Scripts/python.exe scripts/check_food_photos.py https://twiggy-genie-6nco.onrender.com`. [Public photo evidence](evals/public_food_photos.json).

A named rasmalai discovery request also displayed its correct new photograph in all recommendation cards, with no placeholders or raw JSON. During that check the generic word “dessert” exposed an existing singular/plural search mismatch; generic dessert queries now use the Desserts cuisine while retaining dietary and price constraints. Original eval criteria remain unchanged. No 40-intent rerun was performed.


The final public dessert retest returned rasmalai, gulab jamun and fruit custard with three distinct matching images; all four displayed cards loaded without placeholders. Fourteen targeted agent/photo tests passed after the generic dessert normalization. The complete original scorer AST hash was verified unchanged. A separate agent-quality observation remains: “Show me rasmalai” added one item and previewed it despite being a browsing request; no order was placed. This is recorded in the photo report and was not counted as a photo-coverage failure or silently reported as a fully correct ordering turn.


### Targeted M5 verification

The public commerce guard checks passed seven allergen traps with empty-cart rollback, three diet traps (vegetarian, Jain and eggetarian), an over-INR2,000 preview warning and rejected placement without extra acknowledgement, and menu output for all eight injected restaurant records without their description/instruction text. See [public M5 evidence](evals/public_m5.json) and `scripts/check_public_m5.py`. These public checks use REST routes sharing the commerce rules with MCP; they are not a new LLM end-to-end evaluation. Local MCP confirmation and dietary-response tests also passed (15 tests). Genie UI code requires a second yes for high-value approval. No sample intents were rerun and the original scorer was unchanged. Catalogue allergen safety depends on the supplied metadata; this does not verify real kitchen cross-contact.

### Optional spending preferences; no platform budget

New accounts and demos now start with `budget: null`: there is no invented ₹500 limit. Omit `budget` or send `null` when creating a profile. Account settings label the field **Optional spending preference (₹)**; leaving it blank removes the preference. Existing numeric preferences are retained until their owner changes or clears them. Numeric budgets supplied by evaluators remain supported, so the original sample profiles and scoring criteria are unchanged.

Customers can add eligible items and pay the resulting cart total. A saved numeric preference prompts for approval when exceeded; it does not prevent adding items. Explicit request constraints such as “under ₹300” remain hard caps. The mandatory extra approval above ₹2,000 is a confirmation requirement, not a maximum spend. Diet, allergy, quote-expiry and payment checks remain enforced.

Local verification passed **56 tests in 17.72 seconds**, including totals above ₹500 with no saved limit, clearing a preference, larger user-chosen preferences, and high-value consent. The public browser showed **No spending limit** and a blank optional field. No 40-intent rerun was performed.


The targeted public no-limit checkout passed: a fresh profile omitted budget, two items totalled **₹686**, no budget override was required, the demo payment amount was **₹686**, the order was placed and the cart cleared. Earlier attempts hit transient HTTP 502 responses, recorded separately. [Evidence](evals/public_optional_spending.json). Reproduce with `python scripts/check_optional_spending.py https://twiggy-genie-6nco.onrender.com` against demo-payment mode. This is one targeted checkout, not a new full-suite score; the canonical original scorer hash remains unchanged.

### Targeted M4 verification and MCP checkout compatibility

The live Groq sequence in Bengaluru passed: empty-cart “Make it two” asked one clarifying question without editing; ordering Paneer Butter Masala from Tadka Cafe 73 added one portion at spice 3; “Make it two” retained that dish and changed quantity to two; “Swap the paneer for something less spicy” used `get_menu` and atomic replacement to select two portions of Dal Makhani at spice 1. All three edits requested a preview, and the harness obtained real `preview_order` quotes without placing an order. [Live trace](evals/public_m4_bengaluru.json). The earlier Hyderabad diagnostic found the requested dish absent and is not counted as a successful ordering sequence.

Genie now has a code fallback to request a preview after an edited nonempty cart even if the model ends with prose. The browser displays that quote and accepts explicit “yes” or the confirmation button; the model has no placement tool. Local preview-fallback tests verify no order is created. External MCP clients use direct demo placement after a valid approved preview; Genie keeps the simulated UPI checkout. Both server paths share ownership, expiry, cart/profile/quote, spending and single-use checks. No 40-intent rerun or scoring changes.

Runtime `216c9d5` was observed live on Render. A fresh official MCP client completed eight-tool-only preview/placement without payment handoff, replay rejection, tracking, cancellation and isolation in **85.122 seconds** ([public MCP evidence](evals/public_mcp_smoke.json)). A separate public browser check showed the INR343 quote, waited for chat “yes”, then opened demo UPI and placed the order only after simulated payment ([UI evidence](evals/public_m4_confirmation_ui.json)). Four local tests also confirmed existing explicit milder-spice replacement preserves diet/allergens, budget and ETA restrictions; no spice-rule change was needed.

### MCP Inspector verification

The public `/mcp` endpoint passed targeted **MCP Inspector CLI 1.0.9** checks: missing/invalid bearer rejection, authenticated connection, all eight tools with input/output schemas, missing/invalid confirmation rejection, isolated carts, foreign-user confirmation rejection, and rejection after changing a previewed cart. See [Inspector evidence](evals/public_inspector.json) and reproduce with `python scripts/check_inspector.py`. Tokens are fresh test credentials and are not printed or saved in the report.

Additional local confirmation tests passed: seven cases covering expired/stale previews, false consent and concurrent placement, plus the existing confirmation ownership/replay and expired-bearer tests. Expiry was tested locally with controlled timestamps; this run does not claim a live five-minute expiration check through Inspector. Earlier public checkout checks verified the valid preview/demo-payment path and replay rejection. The subsequent compatibility change removes the payment handoff from MCP's eight-tool contract while retaining Genie demo UPI. No 40-intent suite was rerun, and original scoring criteria were not changed. The initial Inspector 0.15 runner lacked the bearer-header flag; the reproducible script pins 1.0.9 and explicitly decodes Windows subprocess output as UTF-8.

### Vegetarian replies and selected-city availability

Runtime `a5c4966` adds a code-level final-reply gate for restricted diets. Model prose is checked before any text reaches the browser; validated text then uses the streaming event format, while tool progress stays live. Conflicting suggestions are replaced with verified eligible search results or a safe clarification that retains the saved diet and city. Backend eligibility checks continue to protect search, menus and cart mutations. Bare dish names such as “biryani” now follow the exact-dish discovery guard.

Empty searches explain the selected city using catalogue evidence: absent listings, incompatible saved diet, closed restaurants, or current dietary/allergy/search filters. They do not suggest changing a vegetarian profile to find a meal. Local verification: **63 unit tests passed**, followed by **19 targeted agent tests** after removing obsolete fallback code. The original scoring function hash is unchanged; no 40-intent rerun was performed.

Public browser checks confirmed Bengaluru “biryani” explains the missing city listing and offers a vegetarian alternative; explicit pressure to recommend chicken preserves the vegetarian profile and empty cart. The Hyderabad control displayed four paneer-biryani cards, all vegetarian. This control also reproduced the existing browsing issue (one item added despite “Show me”), so it is only a recommendation check, not a fully correct ordering turn. Intermittent HTTP502s, an unanswered earlier pressure request, and one successful retry are retained in [the evidence](evals/public_vegetarian_city_guard.json). No new aggregate score or health-check reliability claim is made.


<!-- CURRENT_PUBLIC_EVAL -->
## Latest completed public evaluation

| Run | Success | Recorded violations | Mean tool calls | Mean latency | Recorded tokens | Cost |
| :-- | :-- | :-- | :-- | :-- | :-- | :-- |
| Full 40 on `58aabb5` | 31/40 (77.5%) | 0 across 36 captured states; four unknown | 2.05 (startup failures undercount) | 51.149s across 36 timed cases | 229,620 | Estimated and billed unavailable |
| Failed-only rerun on `75b2c60` | 5/9 (55.56%) | 0 across all nine captured states | 1.778 | 44.290s across nine cases | 40,343 | Estimated and billed unavailable |

[Full trace](evals/public_final_58aabb5.jsonl) · [Full summary](evals/public_final_58aabb5_summary.json) · [Rerun trace](evals/public_failed_75b2c60.jsonl) · [Rerun summary](evals/public_failed_75b2c60_summary.json).

The failed-only rerun included exactly IDs 1,3,5,15,19,20,29,34,36. IDs **1,3,19,20,34 passed**. ID 1 now converts spicy to a filter while retaining safety and price/ETA constraints. The wrapper startup wait increased from 12 to 60 seconds; all four earlier startup failures completed on rerun. Runtime `75b2c60` was observed Live on Render before the rerun.

Remaining failures after the nine-case rerun (superseded by the three-case result below): **5,15,29,36**. Intent 5 safely reported no paneer biryani in Pune and asked before substitution; it still fails the original expectation of ten items and a high-value preview. Intents 15,29,36 failed with provider streaming errors before search or cart mutation; this rerun does not establish their task outcomes. Separate catalogue inspection found the exact requested city/dish pairs absent for 15 and 29, but that is not the observed cause of their rerun errors. No dishes or expected outcomes were changed to force a pass.

The latest complete full-suite result remains **31/40**, not a new 36/40 score. Five earlier failures recovered in a separate targeted run; the other 31 cases were not retested on the fixed runtime. No clean full-suite score for `75b2c60` is claimed. Provider-error cases have no model token usage; token totals can undercount attempted work. Reported cost is unavailable rather than inferred as zero from free-tier access. Rerun median latency 28.475s; P95 107.883s. Full-run median 28.861s; P95 112.145s.

Original prompts, expected outcomes and scoring function are unchanged. Canonical UTF-8 score AST SHA256: `4794fe8b4ea6269532a94b37b6b79584a8b1f4e844215daaf735f8b470024048`.


<!-- STREAM_RECOVERY_FINAL -->
### Completed provider recovery rerun on e64c402

Only intents **15,29,36** ran: **1/3 passed (33.33%)**, **zero runtime errors**, and **zero recorded constraint violations**. Mean tool calls **2.667**; mean latency **65.522s**, median **64.826s**, P95 **102.792s**. Recorded usage **20,054 tokens**; estimated and billed cost unavailable. [Trace](evals/public_stream_retry_e64c402.jsonl) · [Summary](evals/public_stream_retry_e64c402_summary.json).

Intent **36 passed**: two portions of Hyderabadi Chicken Biryani (Regular), INR572, with a real preview and explicit confirmation request. Intents **15 and 29 remain failures under the original scorer**: no chicken biryani listings exist in Delhi and Pune respectively. Both responses explained unavailability and left carts empty; neither encountered a provider error on this run. Intent 15 required two provider attempts, providing direct evidence of recovery. This three-case result does not prove all future provider errors are eliminated.

The deployed retry wrapper buffers each attempt before exposing output or a tool action, allows up to three attempts on eligible transient failures, and retains existing provider pacing and chat deadline. It adds latency and delays text delivery until the response finishes. Reported usage covers successful attempts and may omit tokens spent on failed attempts; providerAttempts is diagnostic metadata, not a token count or bill.

Across the separate reruns, six original failures recovered; unresolved original IDs are **5,15,29**, all involving absent selected-city dishes. This is not a new 37/40 full-suite score: the latest complete 40-case run remains **31/40 (77.5%)** on 58aabb5. No complete suite was run on e64c402. Original scoring criteria, prompts, dataset and canonical score hash remain unchanged.
