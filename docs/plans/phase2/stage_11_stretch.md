# Stage 11: Stretch ideas

**Type:** stretch · Pick one item per session, and turn it into a full primer when you start it.

## A. Decision-model gate (Code Mode or tool-call gate)
**Idea:** before a tool call (or a Code Mode `execute` script) runs, a small local model decides: allow, deny or ask a human.
- **Hook points:**
  - a custom `Middleware` (`fastmcp.server.middleware.Middleware`, `on_call_tool`) that wraps every call
  - a wrapper around `CodeMode`'s execute tool
  - a custom `sandbox_provider` (`experimental/transforms/code_mode.py`)
- **Model access:** call LM Studio's OpenAI-compatible API directly from the server, or use server-side sampling. `fastmcp[openai]` + `OpenAISamplingHandler(model, client=AsyncOpenAI(base_url=<LM Studio>))` (https://gofastmcp.com/docs/servers/sampling.md).
- **Escalation:** "ask a human" reuses stage 08's elicitation / Approval.
- **Depends on:** 05, 08, 09 (LM Studio setup).
- **Measure:** latency per call, false allow/deny on a small labelled set of good and bad calls.

## B. Logging and observability
- **Server middleware:** `LoggingMiddleware`, `StructuredLoggingMiddleware` (`fastmcp.server.middleware.logging`), `TimingMiddleware` / `DetailedTimingMiddleware` (`.timing`), `ErrorHandlingMiddleware` (`.error_handling`).
- **Client-visible logs:** `ctx.info/debug/...` (https://gofastmcp.com/docs/servers/logging.md), a client `log_handler` (https://gofastmcp.com/docs/clients/logging.md).
- **OpenTelemetry:** fastmcp ships with `opentelemetry-api` only (https://gofastmcp.com/docs/servers/telemetry.md). Exporting traces needs `opentelemetry-sdk` (+ an exporter) as a dev dep. Try a local console or Jaeger exporter.
- **Retries:** `RetryMiddleware` (`.error_handling`).
- **Deliverable idea:** a shared `oc_fastmcp.observability` helper that every core server opts into, plus a JSONL tool-call log under `.cache/logs/` for comparing opencode model runs (09).

## C. Other capabilities worth exploring
- **Background tasks** (extra `tasks`): long CSV jobs with progress, and questions mid-run (https://gofastmcp.com/docs/servers/tasks.md, https://gofastmcp.com/docs/clients/tasks.md).
- **Session state and storage backends:** remembering the "current dataset" per session (https://gofastmcp.com/docs/servers/sessions.md).
- **Rate limiting / response limiting / caching middleware:** useful in front of small local models.
- **`fastmcp.json` project configuration:** portable server definitions for opencode (https://gofastmcp.com/docs/deployment/server-configuration.md).
- **Auth:** bearer-token verification on the HTTP servers, if they're ever exposed beyond localhost (https://gofastmcp.com/docs/servers/auth/token-verification.md).
- **`contrib/bulk_tool_caller`:** batching tool calls, compared with Code Mode.
- **Events** (extra `events`, experimental CLI `fastmcp experimental events`).
- **Tool fingerprinting:** detecting schema drift in the generated servers (03) (https://gofastmcp.com/docs/servers/tool-fingerprinting.md).
