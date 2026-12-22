"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "./api";
import type { KnowledgeSource } from "./knowledge-types";
import { useKnowledgeAction, useKnowledgeRead, useUnsavedKnowledgeChanges } from "./knowledge-hooks";
import { KnowledgeError } from "./KnowledgeShared";
import KnowledgePermissions from "./KnowledgePermissions";
import KnowledgeDocuments from "./KnowledgeDocuments";
import KnowledgeSearch from "./KnowledgeSearch";
import { displayDate, knowledgeHref, knowledgePath } from "./knowledge-utils";

function SourceSettings({ source, base, onSaved, onDirty }: { source: KnowledgeSource; base: string; onSaved: () => void; onDirty: (dirty: boolean) => void }) {
  const [name, setName] = useState(source.name), [description, setDescription] = useState(source.description), [enabled, setEnabled] = useState(source.enabled);
  const action = useKnowledgeAction();
  useEffect(() => { onDirty(name !== source.name || description !== source.description || enabled !== source.enabled); }, [name, description, enabled, source.name, source.description, source.enabled, onDirty]);
  useEffect(() => () => onDirty(false), [onDirty]);
  return <section className="panel knowledge-panel"><h2>Source settings</h2><form className="form knowledge-form" onSubmit={event => {
    event.preventDefault(); if (source.enabled && !enabled && !window.confirm("Disable this source? Document reads, uploads and retrieval will be blocked until it is enabled again.")) return;
    void action.run(() => api<KnowledgeSource>(base, "PATCH", { name: name.trim(), description: description.trim(), enabled, expected_revision: source.revision }), () => { onDirty(false); onSaved(); });
  }}><fieldset disabled={action.busy}><legend>Source details</legend><label>Source name<input required maxLength={100} value={name} onChange={event => setName(event.target.value)}/></label>
    <label>Description<textarea rows={3} maxLength={1000} value={description} onChange={event => setDescription(event.target.value)}/></label>
    <label className="checkbox-label"><input type="checkbox" checked={enabled} onChange={event => setEnabled(event.target.checked)}/>Enable this source</label></fieldset>
    <p className="small-copy muted">Disabling preserves stored documents and revision history.</p><KnowledgeError error={action.error}/>
    <button className="primary" disabled={action.busy || !name.trim()}>{action.busy ? "Saving…" : "Save source settings"}</button>
  </form></section>;
}

export default function KnowledgeSourceDetail({ workspaceId, sourceId }: { workspaceId: string; sourceId: string }) {
  const [tab, setTab] = useState("overview"), [message, setMessage] = useState("");
  const [dirty, setDirty] = useState(false);
  useUnsavedKnowledgeChanges(dirty);
  function discard() {
    if (dirty && !window.confirm("Discard unsaved source settings?")) return false;
    setDirty(false); return true;
  }
  const base = knowledgePath(workspaceId, sourceId), request = useKnowledgeRead<KnowledgeSource>(base), source = request.data;
  const tabs = [{ id: "overview", label: "Overview" }, ...(source?.canRead ? [{ id: "documents", label: "Documents" }, { id: "retrieval", label: "Test retrieval" }] : []), ...(source?.canManage ? [{ id: "permissions", label: "Permissions" }, { id: "settings", label: "Settings" }] : [])];
  const active = tabs.some(item => item.id === tab) ? tab : "overview";
  return <><Link href={knowledgeHref(workspaceId)}>← All knowledge sources</Link><KnowledgeError error={request.error} retry={request.reload}/>
    {request.loading ? <p role="status">Loading knowledge source…</p> : source && <>
      <header className="page-heading knowledge-heading"><div><p className="eyebrow">Knowledge source</p><h1>{source.name}</h1><p className="subtitle">{source.description || "Documents and cited context for your workspace."}</p></div><div className="button-row"><span className="role-badge">{source.enabled ? "Enabled" : "Disabled"}</span><button className="secondary" onClick={() => { if (discard()) { setMessage(""); request.reload(); } }}>Reload source</button></div></header>
      <nav className="agent-tabs" aria-label="Knowledge source sections">{tabs.map(item => <button key={item.id} aria-current={active === item.id ? "page" : undefined} className={active === item.id ? "selected" : ""} onClick={() => { if (item.id !== active && discard()) { setTab(item.id); setMessage(""); } }}>{item.label}</button>)}</nav>
      {message && <p className="notice" role="status">{message}</p>}
      {active === "overview" && <div className="overview-grid knowledge-panel"><section className="panel"><h2>Source overview</h2><dl className="event-details"><dt>Your content access</dt><dd>{source.canContribute ? "Contributor" : source.canRead ? "Reader" : "No content access"}</dd><dt>Administration</dt><dd>{source.canManage ? "You can manage source settings and permissions" : "Workspace Admin"}</dd><dt>Created</dt><dd>{displayDate(source.createdAt)}</dd><dt>Updated</dt><dd>{displayDate(source.updatedAt)}</dd><dt>Retrieval</dt><dd>Keyword search with source citations</dd></dl>
        {!source.enabled ? <p className="notice">This source is disabled. An Admin can enable it in Settings.</p> : !source.canRead ? <p className="notice">You can view source metadata. An explicit reader or contributor grant is required to open documents or search their content.{source.canManage && " Review Permissions to grant access."}</p> : <div className="button-row"><button className="primary" onClick={() => setTab("documents")}>Open documents</button><button className="secondary" onClick={() => setTab("retrieval")}>Test retrieval</button></div>}
      </section><section className="panel"><h2>Ingestion attempts</h2><dl className="event-details"><dt>Indexed</dt><dd>{source.ingestionCounts.succeeded || 0}</dd><dt>Processing</dt><dd>{source.ingestionCounts.processing || 0}</dd><dt>Failed</dt><dd>{source.ingestionCounts.failed || 0}</dd></dl><p className="small-copy muted">Counts include processing history and reindex attempts. Refresh to check for updated status.</p><p className="notice">Native agents can use approved source attachments in Playground. The runner must retain source access.</p></section></div>}
      {active === "documents" && source.canRead && <KnowledgeDocuments workspaceId={workspaceId} sourceId={sourceId} base={base} canContribute={source.canContribute}/>}
      {active === "retrieval" && source.canRead && <KnowledgeSearch workspaceId={workspaceId} sourceId={sourceId} base={base}/>}
      {active === "permissions" && source.canManage && <KnowledgePermissions workspaceId={workspaceId} base={base} onChange={() => { setMessage("Source permissions updated."); request.reload(); }}/>}
      {active === "settings" && source.canManage && <SourceSettings key={source.revision} source={source} base={base} onDirty={setDirty} onSaved={() => { setMessage("Source settings saved."); request.reload(); }}/>}
    </>}
  </>;
}
