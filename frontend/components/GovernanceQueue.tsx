"use client";
import Link from "next/link";
import { useState } from "react";
import { useKnowledgeRead } from "./knowledge-hooks";
import { KnowledgeError, KnowledgePagination } from "./KnowledgeShared";
import type { ApprovalPage } from "./governance-types";
import { approvalLabel, approvalStatuses } from "./governance-types";
import { displayDate } from "./knowledge-utils";

export default function GovernanceQueue({ workspaceId }: { workspaceId: string }) {
  const [status, setStatus] = useState("pending"), [offset, setOffset] = useState(0);
  const query = new URLSearchParams({ limit: "25", offset: String(offset) });
  if (status) query.set("status", status);
  const request = useKnowledgeRead<ApprovalPage>(`/api/workspaces/${encodeURIComponent(workspaceId)}/governance/approvals?${query}`);
  return <>
    <header className="page-heading"><div><p className="eyebrow">Human review</p><h1>Governance &amp; Approvals</h1><p className="subtitle">Review exact proposed actions and track their decisions and execution.</p></div><Link className="secondary" href={`/workspaces/${workspaceId}/tools`}>Open tools</Link></header>
    <p className="notice">This increment supports approvals for the two local built-ins. HTTP/database/MCP execution and the wider policy/guardrail engine remain planned. Approval does not execute an action.</p>
    <section className="panel governance-panel"><div className="section-heading"><h2>Approval queue</h2><button className="secondary" disabled={request.loading} onClick={request.reload}>Refresh queue</button></div>
      <label className="governance-filter">Status<select value={status} disabled={request.loading} onChange={event => { setStatus(event.target.value); setOffset(0); }}><option value="">All statuses</option>{approvalStatuses.map(value => <option key={value} value={value}>{approvalLabel(value)}</option>)}</select></label>
      <KnowledgeError error={request.error} retry={request.reload}/>
      {request.loading ? <p role="status">Loading approval queue…</p> : request.data && <>
        <p className="small-copy muted">{request.data.canReview ? "Showing workspace requests. Your own requests need a different reviewer." : "Showing your requests. Active workspace Admins and Approvers can review submitted arguments."} Requests expire one hour after creation.</p>
        {request.data.approvals.length ? <div className="table-scroll agent-table"><table><caption className="sr-only">Proposed local tool actions and approval states</caption><thead><tr><th>Action</th><th>Agent</th><th>Status</th><th>Expires</th><th>Review</th></tr></thead><tbody>{request.data.approvals.map(item => <tr key={item.id}>
          <td><Link className="agent-name" href={`/workspaces/${workspaceId}/governance/${item.id}`}>{item.toolName}</Link><span className="agent-description">Tool v{item.toolVersion}{item.isRequester ? " · Your request" : ""}</span></td>
          <td>{item.agentName}<span className="agent-description">Revision {item.agentRevision}</span></td><td>{approvalLabel(item.status)}</td><td><time dateTime={item.expiresAt}>{displayDate(item.expiresAt)}</time></td>
          <td><Link href={`/workspaces/${workspaceId}/governance/${item.id}`}>{item.canReview ? "Review exact action" : item.canResume ? "Resume approved action" : "View request"}</Link></td>
        </tr>)}</tbody></table></div> : <div className="agent-empty"><h3>No requests in this view</h3><p>{request.data.canRequest ? "Open a built-in tool, select a granted native agent and request approval." : "Requests requiring your review will appear here."}</p></div>}
        <KnowledgePagination label="Approvals" offset={offset} total={request.data.total} busy={request.loading} onChange={setOffset}/>
      </>}
    </section>
  </>;
}
