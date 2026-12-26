# Public deployment

The Dockerfile and Render Blueprint run one long-lived service with SQLite on a persistent disk. This also hosts the simulator, /mcp, chat and status SSE. Keep a single instance and a single Uvicorn worker.

## Configure the model

Set LLM_API_KEY as a server-side secret, or use OPENAI_API_KEY. LLM_BASE_URL defaults to https://api.openai.com/v1 and LLM_MODEL defaults to gpt-4.1-mini in code. The submitted Render Blueprint selects Groq openai/gpt-oss-120b and https://api.groq.com/openai/v1. A compatible provider must support streaming Chat Completions with native function tools and include_usage. The adapter never launches the Codex CLI.

Optional LLM_INPUT_USD_PER_MILLION, LLM_CACHED_INPUT_USD_PER_MILLION and LLM_OUTPUT_USD_PER_MILLION produce estimated USD costs from reported token usage. Set rates using the pricing for the selected model. Omit them to report cost as unavailable. Estimates are distinct from billed charges.

Credentials remain in the backend environment. The browser receives text, commerce results and usage counts. No API key is requested or stored by the web UI.

## Render deployment

1. The dedicated public repository is https://github.com/zmehm/twiggy-genie.
2. Create a Render Blueprint from render.yaml. The configuration requests a paid service and 1 GB persistent disk. Review the platform's quoted price before activating it.
3. Supply LLM_API_KEY in the Render dashboard.
4. Render's external origin is added to the host and MCP-origin allowlists automatically. For another host set TWIGGY_PUBLIC_URL to its canonical HTTPS origin.
5. Verify /ready returns 200. It returns 503 if the catalogue is incomplete or the key is absent. It checks configuration, not provider billing or model access.
6. Fetch a fresh token with POST /api/eval/token. Connect Inspector to https://YOUR-HOST/mcp with that bearer token.
7. Run scripts/mcp_smoke.py --url https://YOUR-HOST/mcp --token TOKEN from another machine, then perform a browser checkout and rerun the 40-intent eval.

The challenge token endpoint stays enabled for evaluators. Its accounts are real isolated test accounts. Disable TWIGGY_EVAL_ENABLED outside the evaluation environment when public test-account creation is unnecessary.

Render attaches a persistent disk at /data. The entrypoint creates schema and imports an empty catalogue. Restarting an existing database preserves users, carts, orders, previews and conversation history. To update an existing catalogue run python -m twiggy.seed deliberately.

## Generic Docker host

Build with docker build -t twiggy-genie .

Run with a persistent volume, server-side environment file and the canonical origin:

docker run --env-file .env -e TWIGGY_PUBLIC_URL=https://twiggy.example.com -p 8000:8000 -v twiggy-data:/data twiggy-genie

Supply HTTPS through the hosting platform or a reverse proxy. Disable proxy response buffering for /api/chat, /mcp and /api/orders/*/events, and allow long-lived responses for at least three minutes. Forward the public Host header. Configure TWIGGY_ALLOWED_ORIGINS only for explicitly supported separate browser origins.

Use database-native SQLite backup or stop the writer before copying the database and WAL files. Keep backups outside the running volume. Migrate to PostgreSQL before adding replicas.

## Verification status

Local tests cover fragmented native function arguments, streamed text, provider errors without secret leakage, public-host chat routing, readiness and conversation persistence after app restart. The existing commerce and official MCP SDK tests run alongside them.

No live provider call or container build has been verified in this environment. A model API key and Docker runtime are unavailable. The dedicated public repository has been created. Hosting is pending the Render connection. Historical agent eval scores used the earlier local model connection and must be rerun against the selected API model before submission.

Official references used for configuration:
- https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
- https://render.com/docs/blueprint-spec
