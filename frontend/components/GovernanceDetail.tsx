"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "./api";
import { useKnowledgeAction, useKnowledgeRead } from "./knowledge-hooks";
import { KnowledgeError } from "./KnowledgeShared";
import type { ApprovalDetail } from "./governance-types";
import { approvalError, approvalLabel, approvalProof } from "./governance-types";
import { displayDate } from "./knowledge-utils";

export default function GovernanceDetail({ workspaceId, approvalId }: { workspaceId: string; approvalId: string }) {
  const [reason, setReason] = useState(""), [message, setMessage] = useState("");
  const base = `/api/workspaces/${encodeURIComponent(workspaceId)}/governance/approvals/${encodeURIComponent(approvalId)}`;
  const request = useKnowledgeRead<ApprovalDetail>(base), action = useKnowledgeAction(), item = request.data;
  function perform(operation: "decision" | "resume" | "cancel", decision?: "approve" | "reject") {
    if (!item) return;
    if (decision === "reject" && !reason.trim()) { setMessage("Provide a reason before rejecting this request."); return; }
    const confirmation = operation === "resume" ? "Run this exact approved local built-in once?" : operation === "cancel" ? "Withdraw this request? It cannot be resumed after withdrawal." : decision === "approve" ? "Approve the exact tool, agent and arguments displayed below?" : "Reject this exact action?";
    if (!window.confirm(confirmation)) return;
    const body = { ...approvalProof(item), ...(decision ? { decision, reason: reason.trim() } : {}) };
    void action.run(() => api<ApprovalDetail>(`${base}/${operation}`, "POST", { ...body, request_id: action.requestId({ operation, ...body }) }), result => {
      setMessage(result.status === "completed" ? "Approved local test completed." : result.status === "approved" ? "Approval recorded. The requester may now resume this exact action before its deadline." : `Request updated: ${approvalLabel(result.status)}.`);
      setReason(""); request.reload();
    });
  }
  return <><Link href={`/workspaces/${workspaceId}/governance`}>← Approval queue</Link>
    <KnowledgeError error={request.error} retry={request.reload}/>{request.loading ? <p role="status">Loading exact proposed action…</p> : item && <>
      <header className="page-heading knowledge-heading"><div><p className="eyebrow">Exact-action approval</p><h1>{item.toolName}</h1><p className="subtitle">Local built-in test for {item.agentName}</p></div><div className="button-row"><span className="role-badge">{approvalLabel(item.status)}</span><button className="secondary" disabled={action.busy} onClick={request.reload}>Refresh request</button></div></header>
      {message && <p role="status" className="notice">{message}</p>}<KnowledgeError error={action.error}/>
      {item.errorCode && <p className="notice">{approvalError(item.errorCode)}</p>}
      <div className="overview-grid"><section className="panel"><h2>Proposed action</h2><dl className="event-details"><dt>Requester</dt><dd>{item.requesterName}</dd><dt>Agent</dt><dd>{item.agentName} · revision {item.agentRevision}</dd><dt>Tool version</dt><dd>{item.toolVersion}</dd><dt>Grant review</dt><dd>Revision {item.grantRevision}</dd><dt>Created</dt><dd>{displayDate(item.createdAt)}</dd><dt>Expires</dt><dd>{displayDate(item.expiresAt)}</dd><dt>Policy</dt><dd>{item.policyVersion}</dd></dl><p className="small-copy muted">Tool and grant changes, access changes, agent edits or expiry block resume. Approval never extends the deadline or enables external tools.</p></section>
        <section className="panel"><h2>Exact arguments</h2><p className="small-copy muted">These submitted arguments are retained for the requester and workspace Admin/Approver review. Reviewers cannot edit them; changed inputs need a new request.</p><pre className="knowledge-text knowledge-document-text" tabIndex={0} aria-label="Exact proposed tool arguments">{JSON.stringify(item.arguments, null, 2)}</pre></section></div>
      {item.isRequester && item.status === "pending" && <p className="notice governance-panel">Another active workspace Admin or Approver must review this request. Self-approval is blocked.</p>}
      {item.canReview && <section className="panel governance-panel"><h2>Review decision</h2><div className="form knowledge-form"><label>Decision reason<textarea rows={3} maxLength={500} disabled={action.busy} value={reason} onChange={event => setReason(event.target.value)}/><small>Required for rejection. Visible with this request; keep the explanation relevant to this action.</small></label><div className="button-row"><button className="primary" disabled={action.busy} onClick={() => perform("decision", "approve")}>Approve exact action</button><button className="secondary" disabled={action.busy || !reason.trim()} onClick={() => perform("decision", "reject")}>Reject request</button></div></div></section>}
      {item.decision && <section className="panel governance-panel"><h2>Recorded decision</h2><dl className="event-details"><dt>Reviewer</dt><dd>{item.decision.reviewerName}</dd><dt>Decision</dt><dd>{item.decision.decision === "approve" ? "Approved" : "Rejected"}</dd><dt>Decided</dt><dd>{displayDate(item.decision.decidedAt)}</dd><dt>Reason</dt><dd>{item.decision.reason || "No additional reason supplied"}</dd></dl></section>}
      {item.status === "approved" && <p className="notice governance-panel">This action is approved and has not executed. The requester must explicitly resume it before the deadline.</p>}
      <div className="button-row governance-panel">{item.canResume && <button className="primary" disabled={action.busy} onClick={() => perform("resume")}>{action.busy ? "Resuming…" : "Run approved local test"}</button>}{item.canCancel && <button className="secondary" disabled={action.busy} onClick={() => perform("cancel")}>Withdraw request</button>}<Link className="secondary" href={`/workspaces/${workspaceId}/tools/${item.toolId}`}>Open tool</Link></div>
      {item.status === "completed" && item.result && <section className="panel governance-panel"><h2>Local built-in result</h2><pre className="knowledge-text" aria-label="Approved local test result">{JSON.stringify(item.result, null, 2)}</pre><p className="small-copy muted">This approval was consumed. A new action requires a new request and decision.</p></section>}
    </>}
  </>;
}
