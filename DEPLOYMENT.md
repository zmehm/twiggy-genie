# Public deployment

The Dockerfile and Render Blueprint run one free Render service backed by Neon PostgreSQL. The service hosts the simulator, /mcp, chat and status SSE. Keep a single instance and a single Uvicorn worker. SQLite remains available for local tests.

## Configure the model

Set LLM_API_KEY as a server-side secret, or use OPENAI_API_KEY. LLM_BASE_URL defaults to https://api.openai.com/v1 and LLM_MODEL defaults to gpt-4.1-mini in code. The submitted Render Blueprint selects Groq openai/gpt-oss-120b and https://api.groq.com/openai/v1. A compatible provider must support streaming Chat Completions with native function tools and include_usage. The adapter never launches the Codex CLI.

Optional LLM_INPUT_USD_PER_MILLION, LLM_CACHED_INPUT_USD_PER_MILLION and LLM_OUTPUT_USD_PER_MILLION produce estimated USD costs from reported token usage. Set rates using the pricing for the selected model. Omit them to report cost as unavailable. Estimates are distinct from billed charges.

Credentials remain in the backend environment. The browser receives text, commerce results and usage counts. No API key is requested or stored by the web UI.

## Render deployment

1. The dedicated public repository is https://github.com/zmehm/twiggy-genie.
2. Create a Render Blueprint from render.yaml. The configuration selects a free web service with no attached disk. Create a Neon Free project first and supply its TLS PostgreSQL connection string as DATABASE_URL.
3. Supply the Groq LLM_API_KEY and Neon DATABASE_URL in the Render dashboard. Neither value belongs in Git.
4. Render's external origin is added to the host and MCP-origin allowlists automatically. For another host set TWIGGY_PUBLIC_URL to its canonical HTTPS origin.
5. Verify /ready returns 200. It returns 503 if the catalogue is incomplete or the key is absent. It checks configuration, not provider billing or model access.
6. Fetch a fresh token with POST /api/eval/token. Connect Inspector to https://YOUR-HOST/mcp with that bearer token.
7. Run scripts/mcp_smoke.py --url https://YOUR-HOST/mcp --token TOKEN from another machine, then perform a browser checkout and rerun the 40-intent eval.

The challenge token endpoint stays enabled for evaluators. Its accounts are real isolated test accounts. Disable TWIGGY_EVAL_ENABLED outside the evaluation environment when public test-account creation is unnecessary.

## Copy existing SQLite data to Neon

Set DATABASE_URL privately to the Neon TLS connection string. Use an empty database. Before starting the cloud app, run:

```powershell
.\.venv\Scripts\python.exe scripts/migrate_postgres.py --source data/twiggy.sqlite3
```

The source is opened read-only in a snapshot transaction. The target must contain no records in any application table. All rows are copied in one PostgreSQL transaction, table counts are checked and the event identity sequence is advanced. User profiles, tokens, carts, previews, orders and conversation history are included. Run before cloud startup so automatic seeding does not populate the destination first. A failed copy rolls back. It never overwrites existing target records.

The app creates PostgreSQL schema when DATABASE_URL is set and seeds only a completely empty catalogue on startup. TWIGGY_REQUIRE_POSTGRES=true prevents accidentally falling back to ephemeral SQLite on the free web service.

PostgreSQL write operations use a transaction-scoped advisory lock to retain the existing serialized validation and mutation behavior, including confirmation consumption and cancellation. This intentionally prioritizes correctness for a single-instance challenge deployment. It is a throughput limitation.

## Generic Docker host

Build with docker build -t twiggy-genie .

Run with DATABASE_URL and the model settings in the server-side environment file, and the canonical origin:

docker run --env-file .env -e TWIGGY_PUBLIC_URL=https://twiggy.example.com -p 8000:8000 twiggy-genie

Supply HTTPS through the hosting platform or a reverse proxy. Disable proxy response buffering for /api/chat, /mcp and /api/orders/*/events, and allow long-lived responses for at least three minutes. Forward the public Host header. Configure TWIGGY_ALLOWED_ORIGINS only for explicitly supported separate browser origins.

Free hosting may sleep and incur cold starts. The simulator catches up from persisted order timestamps when it resumes. Do not claim continuous background processing while the service sleeps. Use Neon backups or PostgreSQL-native backup procedures for cloud data.

## Verification status

Local tests cover fragmented native function arguments, streamed text, provider errors without secret leakage, public-host chat routing, readiness and conversation persistence after app restart. The existing commerce and official MCP SDK tests run alongside them.

No live provider call or container build has been verified in this environment. A model API key and Docker runtime are unavailable. The dedicated public repository has been created. Hosting is pending the Render connection. Historical agent eval scores used the earlier local model connection and must be rerun against the selected API model before submission.

Official references used for configuration:
- https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
- https://render.com/docs/blueprint-spec

## Current migration status

PostgreSQL support and the guarded copy script are implemented. All 42 existing local tests passed on SQLite. Neon login, actual PostgreSQL execution, migration, free-tier deployment and public checks remain pending. No full intent rerun was performed.
