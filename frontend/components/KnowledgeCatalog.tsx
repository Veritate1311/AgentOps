"use client";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "./api";
import { useKnowledgeAction, useKnowledgeRead } from "./knowledge-hooks";
import { KnowledgeError, KnowledgePagination } from "./KnowledgeShared";
import type { KnowledgeSource, SourcePage } from "./knowledge-types";
import { knowledgeHref, knowledgePath } from "./knowledge-utils";

export default function KnowledgeCatalog({ workspaceId, canManage }: { workspaceId: string; canManage: boolean }) {
  const [offset, setOffset] = useState(0), [editor, setEditor] = useState(false);
  const [name, setName] = useState(""), [description, setDescription] = useState("");
  const base = knowledgePath(workspaceId), router = useRouter();
  const catalog = useKnowledgeRead<SourcePage>(`${base}?limit=25&offset=${offset}`), action = useKnowledgeAction();
  return <>
    <header className="page-heading"><div><p className="eyebrow">Knowledge library</p><h1>Knowledge</h1><p className="subtitle">Manage source access, upload documents and find cited context.</p></div>
      {canManage && <button className="primary" disabled={action.busy} onClick={() => { setEditor(!editor); action.clearError(); }}>{editor ? "Close source form" : "+ Create source"}</button>}
    </header>
    <p className="notice">Search your permitted text and Markdown documents. Approved sources can also be attached from a native agent’s Knowledge tab.</p>
    {editor && canManage && <section className="panel knowledge-panel"><h2>Create knowledge source</h2>
      <form className="form knowledge-form" onSubmit={event => { event.preventDefault(); void action.run(async () => {
        const body = { name: name.trim(), description: description.trim() };
        return api<KnowledgeSource>(base, "POST", { ...body, request_id: action.requestId(body) });
      }, source => router.push(knowledgeHref(workspaceId, source.id))); }}>
        <fieldset disabled={action.busy}><legend>Source details</legend><label>Source name<input required maxLength={100} value={name} onChange={event => setName(event.target.value)} placeholder="e.g. Team handbook"/></label>
          <label>Description<textarea rows={3} maxLength={1000} value={description} onChange={event => setDescription(event.target.value)}/></label></fieldset>
        <p className="small-copy muted">You will receive contributor access. Other workspace members need an explicit source grant.</p>
        <KnowledgeError error={action.error}/><button className="primary" disabled={action.busy || !name.trim()}>{action.busy ? "Creating…" : "Create source"}</button>
      </form></section>}
    <KnowledgeError error={catalog.error} retry={catalog.reload}/>
    <section className="panel knowledge-panel" aria-busy={catalog.loading}><div className="section-heading"><h2>Your sources{catalog.data ? ` · ${catalog.data.total}` : ""}</h2><button className="secondary" disabled={catalog.loading} onClick={catalog.reload}>Refresh sources</button></div>
      {catalog.loading ? <p role="status">Loading knowledge sources…</p> : catalog.data && <>
        {catalog.data.sources.length ? <div className="table-scroll agent-table"><table><caption className="sr-only">Knowledge sources and access</caption><thead><tr><th>Source</th><th>Availability</th><th>Your access</th><th>Ingestion attempts</th></tr></thead><tbody>
          {catalog.data.sources.map(source => <tr key={source.id}><td><Link className="agent-name" href={knowledgeHref(workspaceId, source.id)}>{source.name}</Link><span className="agent-description">{source.description || "No description"}</span></td>
            <td>{source.enabled ? "Enabled" : "Disabled"}</td><td>{source.canContribute ? "Contributor" : source.canRead ? "Reader" : "Metadata only"}{source.canManage && <span className="agent-description">Source administration</span>}</td>
            <td>{source.ingestionCounts.succeeded || 0} indexed<span className="agent-description">{source.ingestionCounts.processing || 0} processing · {source.ingestionCounts.failed || 0} failed attempts</span></td></tr>)}
        </tbody></table></div> : <div className="agent-empty"><h3>No sources available</h3><p>{canManage ? "Create a source to upload approved text or Markdown documents." : "Ask your workspace Admin for access to a knowledge source."}</p></div>}
        <KnowledgePagination label="Sources" offset={offset} total={catalog.data.total} busy={catalog.loading} onChange={setOffset}/>
      </>}
    </section>
  </>;
}
