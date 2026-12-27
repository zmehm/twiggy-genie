# Submission readiness

## Deployment

Public app: https://twiggy-genie-6nco.onrender.com/  
Signup: https://twiggy-genie-6nco.onrender.com/signup  
Authenticated Streamable HTTP MCP: https://twiggy-genie-6nco.onrender.com/mcp  
Public repository: https://github.com/zmehm/twiggy-genie

Latest verified application deployment: **d9215d2** (Render Free + Neon PostgreSQL). Documentation-only commits after this revision do not imply a new application deployment.

## Focused checks on d9215d2

Earlier overlapping requests encountered HTTP 502 errors. After moving synchronous MCP database work to worker threads, four overlapping public checks passed once. This does not guarantee uptime.

- [Official SDK](evals/public_mcp_smoke.json) completed the eight-tool workflow in 80.739 seconds, including invalid authorization, replay rejection, isolation, tracking and cancellation.
- [Chat browsing](evals/public_browse_only.json) returned options with an empty cart. Diet and allergen normalization passed separately.
- REST signup and login, MCP cart, simulated payment and tracking reached DELIVERED with all five persisted stages.
- Local tests passed 81/81. [Local MCP stress](evals/mcp_stress.json) passed 15/15 scenarios and 100/100 searches at concurrency 10. These are separate from the supplied intent evaluation.

## Public browser payment and tracking check on b534a7e

A fresh one-item order from Chaat Hub 1, Idli Sambar (Combo), INR343, completed cart review, explicit approval and simulated payment. Payment showed PAID; the cart cleared and the order card retained recognizable food, restaurant, amount and address information.

Details remained expanded from order placement through delivery. Five timestamped entries appeared live without refreshing or reopening: PLACED 11:06:38 PM; ACCEPTED 11:06:53 PM; PREPARING 11:07:08 PM; OUT_FOR_DELIVERY 11:07:23 PM; DELIVERED 11:07:38 PM. Final browser observation: expanded=true, history entries=5. [Evidence](evals/public_expanded_history.json). No real payment gateway is connected.

## Evaluation provenance

Original scoring criteria remain unchanged. Latest complete 40-case result: **31/40 (77.5%) on 58aabb5**, zero recorded violations across 36 captured cart states; four missing captures are unknown. Nine-case failed-only rerun on 75b2c60: **5/9 passed**. Three-case provider-recovery rerun on e64c402: **1/3 passed**, no runtime errors or violations. Six original failures recovered across separate runs. IDs 5,15,29 remain failed under the original expectations because their requested city/dish combinations are absent. This is not a new 37/40 full-suite score.

Billed and estimated costs remain unavailable. Usage may omit failed provider attempts. [README metrics and traces](README.md#latest-completed-public-evaluation). Canonical UTF-8 score AST SHA256: `4794fe8b4ea6269532a94b37b6b79584a8b1f4e844215daaf735f8b470024048`. No sample intents were rerun for this documentation update.

## Remaining limits before submission

- Render free-tier startup and Groq pacing/retries can delay requests. Targeted passes do not guarantee availability.
- Provider retries buffer each response until completion; tool progress is live, but text is not delivered token by token.
- Exact Send overlap with payment-status refresh remains unverified; shared busy-state queuing passed with tracking refresh.
- Browser current-location acquisition failed in the test environment; synthetic coordinate persistence passed. Automatic city/street reverse geocoding is not implemented.
- Confirm repository creation is after the actual brief unlock time. Public visibility alone does not prove this.
- Existing older README sections describe historical runs; current deployment and the dated/revision-specific evidence above take precedence.
