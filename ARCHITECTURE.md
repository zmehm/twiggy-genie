# Architecture

```mermaid
flowchart LR
  A[External MCP client] --> B[Bearer and host boundary]
  C[Genie web chat / REST client] --> B
  B --> D[Official MCP SDK / FastAPI adapters]
  D --> E[Commerce service]
  E --> F[(Neon PostgreSQL / local SQLite)]
  G[Lifecycle simulator] --> F
```

`twiggy/models.py` defines validated request and response contracts. `auth.py` handles
password verification, token issuance/revocation and profiles. `commerce.py` is the
single implementation of eligibility, cart mutation, checkout and order ownership.
`mcp_server.py` and `app.py` translate transports into those service calls.

## Storage and atomicity

`schema.sql` defines users, hashed bearer tokens, catalogue, carts, cart items, previews,
orders and append-only lifecycle events. Foreign keys and checks constrain the model.
Profiles and immutable checkout snapshots use validated JSON. Order item quantities,
names and quoted prices are embedded in the immutable snapshot rather than resolved
from the current catalogue later. Cart prices remain live.

SQLite connections enable foreign keys and WAL. Each mutation uses `BEGIN IMMEDIATE`
so read/validate/write steps happen under one writer transaction. A failed unsafe swap
rolls back the entire edit. Placement validates the preview, rechecks current eligibility,
creates one order, consumes the preview and clears the cart in a single transaction.
The unique order `preview_id` is an additional duplicate-order constraint.

The deployed service uses `schema_postgres.sql` and psycopg. PostgreSQL writes take
a transaction-scoped advisory lock, preserving serialized validation and atomic
confirmation consumption. SQLite remains the local development option. Catalogue
seeding runs only against an empty catalogue; cloud startup requires DATABASE_URL.

## Confirmation boundary

A preview records a random opaque ID, owner, cart version, profile version, immutable
quote, expiry and consumed flag. Placement requires an exact match and explicit
acknowledgement flags. Changes to diet, address or budget increment the profile version.
Cart edits increment the cart version. Catalogue price/ETA changes are caught by quote
comparison; closures and new eligibility conflicts are caught by revalidation.

Code can enforce a valid preview and acknowledgement arguments. It cannot authenticate
human intent inside third-party assistant conversations. Genie exposes placement
through its explicit browser approval flow for the active preview.
Restaurant text and model claims must never supply that approval.

## Authentication and isolation

Bearer tokens have 256 bits of randomness, are hashed in storage and expire. Signup
passwords use the standard-library scrypt implementation and a unique random salt;
comparison uses a constant-time helper. Identity comes only from the authenticated
request scope. Tool arguments contain no user ID. Order/preview lookups include owner
in the SQL predicate, returning not-found for other users' resources.

The ASGI boundary also covers MCP initialization and tool listing. Stateless Streamable
HTTP avoids shared transport-session identity. The official SDK owns protocol handling
and schema publication. REST docs stay public, business endpoints require a token.
Authentication endpoint rate limits are process-local; a production gateway should
provide durable limits and request-size enforcement.

## Catalogue trust

The import preserves source IDs and descriptions. Descriptions are not necessary for
matching and are not returned to assistants. Search operates on structured fields and
dish names. Eligibility is recalculated in code, never inferred from description text.
Names are still untrusted strings, not commands. Future chat clients must maintain this
data/instruction separation for every tool result.

## Simulator and operational scope

The application lifespan runs a background simulator. Stage timestamps derive from
persisted placement time, so missed transitions are replayed in order after restart.
Cancellation and simulation use the same transaction boundary. The worker requires a
long-running host; it is not a serverless scheduler. Render Free can sleep; the simulator
catches up after wake-up. PostgreSQL stores cloud state independently of the web instance.

## Agent and deployment

The agent calls a configurable OpenAI-compatible HTTPS endpoint through httpx, streams text deltas, assembles fragmented native function arguments and executes validated actions over the authenticated internal /mcp ASGI transport. Tool results enter the next model turn as untrusted structured context. Placement remains controlled by the explicit browser approval flow.

Per-user conversation history persists in the conversations table. A process-local lock rejects overlapping turns for one user. Model timeouts bound provider calls and interrupted responses surface as errors. Reported token usage can produce an estimated cost when all three model rates are configured.

The container starts one worker on Render Free, seeds only an empty catalogue and stores cloud state in Neon PostgreSQL. Render or TWIGGY_PUBLIC_URL supplies the canonical host/origin. /ready checks catalogue and model-key configuration. Deployment details and verification limits are in DEPLOYMENT.md.

## Remaining verification

The public deployment passed a targeted official MCP client checkout test. Historical full-suite and targeted Groq results remain in README.md and evals/; the full 40 intents were not rerun for deployment. Existing local SQLite history was deliberately left intact, with a fresh Neon database authorized by the user.
