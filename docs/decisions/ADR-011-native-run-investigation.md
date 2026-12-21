# ADR-011 — Private native run investigation

Status: engineering owner authorized the next Observability & Runs feature and its separate commit/push on 21 December 2026. This increment reuses the approved runtime records, stack and private-conversation policy; it does not approve Phoenix hosting, new telemetry ingestion or broader content permissions.

Expose searchable/paginated native run history and a detail investigation screen over PlaygroundRun/PlaygroundSession. Keep the ADR-010 boundary: onboarded active members may inspect only their own sessions/runs, including another Admin having no implicit conversation access. Platform administration alone grants no workspace access. Both run and session ownership/workspace are checked in queries.

Return lightweight list metadata without prompt/output content. Detailed input/output requires the same exact private ownership. Search execution-time agent name, run ID or session ID; filter agent, status and period. Derive counts and average recorded execution duration from the full matching set, rather than the visible page. Null/invalid token values remain Unknown; genuine reported zero is retained. Costs remain Not calculated.

Render actual run lifecycle timestamps and pinned configuration metadata. Trace ID remains null and span coverage Not collected. Do not synthesize a trace tree from start/end times. This is a first R4 investigation increment mapped partially to SRS FR-OB-01/03/04, not full observability acceptance. Phoenix/OTel emission, span ingestion, shared operational audiences, retention/export, alerts, comparison and replay remain separately scoped decisions.

Add an owner/time index for bounded native-history access; rollback removes only the index. Add validated private session links into Playground, so a run can reopen its exact conversation. Refresh is explicit; background polling must not defeat the existing inactivity timeout. No provider calls, new services or dependencies are introduced.
