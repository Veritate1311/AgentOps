# ADR-010 — Local LangGraph Playground runtime

Status: LangGraph approved by the engineering owner's “yes start” instruction, 20 December 2026. Paid Azure calls remain unapproved and disabled by default. The owner's workflow is one feature, verification, a conventional commit and push before the next feature.

Implement an initial R3 native Playground increment using local LangGraph and the maintained OpenAI Python SDK against the approved Azure OpenAI v1 endpoint contract. No hosted LangGraph/LangSmith or Phoenix service is provisioned. Explicitly disable LangSmith tracing around graph execution, including when ambient tracing environment variables are set. The graph has one model node; tools, RAG and approvals do not silently become executable.

Use PostgreSQL for private per-user sessions, pinned agent/model configuration and run records. A session selects a saved draft or immutable version; model connection IDs/revisions must match at creation and execution. Historical versions never silently use a newer connection. Registry drafts and deployment releases remain distinct.

Admin and Agent developer may create sessions/run/cancel. Active members can read only their own session histories. Global administration does not grant conversation access. Reuse session/CSRF/Origin checks, workspace-row admission locks, retry UUID uniqueness and safe audit metadata. No prompt/response content in audit events.

A request starts one bounded in-process asynchronous task after the run record commits. SSE observes persisted snapshots and reconnecting never starts another execution. One active run per user per workspace, two per workspace, twelve turns per session, an 8,000-character prompt and 32,000-character context/output bounds. Server output-token and time caps apply; SDK retries are zero. These are admission bounds, not an invoice cap or distributed queue.

Cancellation is a persisted flag. Workers recheck account/session/membership, connection revision/enabled state and agent archival while waiting for the model; denied or stale access closes the graph/provider stream. Graceful shutdown marks active work interrupted; hard-stop recovery marks stale heartbeats interrupted on subsequent scoped reads after 90 seconds. Never replay or automatically retry paid work after a crash.

This increment supports one process with bounded local tasks, not a durable distributed executor. Queueing, scheduled/webhook runs, tool-policy interrupts, native fallback, cross-worker scheduling and Phoenix integration remain later scoped work. No main merge or complete R3 acceptance is implied.
