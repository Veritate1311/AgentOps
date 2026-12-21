"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { api } from "./api";
import type { DocumentDetail, Ingestion, KnowledgeSource, RevisionContent } from "./knowledge-types";
import { accessLost, useKnowledgeAction, useKnowledgeRead } from "./knowledge-hooks";
import { IngestionBadge, KnowledgeError } from "./KnowledgeShared";
import { displayDate, encodeKnowledgeFile, formatBytes, ingestionError, knowledgeHref, knowledgePath } from "./knowledge-utils";

export default function KnowledgeDocumentDetail({ workspaceId, sourceId, documentId }: { workspaceId: string; sourceId: string; documentId: string }) {
  const [selection, setSelection] = useState<number | null>(null), [file, setFile] = useState<File | null>(null);
  const [replace, setReplace] = useState(false), [message, setMessage] = useState("");
  const fileInput = useRef<HTMLInputElement>(null), action = useKnowledgeAction();
  const base = knowledgePath(workspaceId, sourceId), href = knowledgeHref(workspaceId, sourceId);
  const source = useKnowledgeRead<KnowledgeSource>(base);
  const document = useKnowledgeRead<DocumentDetail>(source.data?.canRead ? `${base}/documents/${encodeURIComponent(documentId)}` : null);
  const data = document.data;
  const number = selection ?? (data?.currentRevision || data?.latestRevision || 0);
  const revision = useKnowledgeRead<RevisionContent>(data && number ? `${base}/documents/${encodeURIComponent(documentId)}/revisions/${number}` : null);
  const denied = accessLost(source.error) || accessLost(document.error) || accessLost(revision.error) || accessLost(action.error);
  const currentAttempt = data?.ingestions.find(attempt => attempt.revision.number === number);
  const processing = data?.ingestions.some(attempt => attempt.status === "processing") ?? false;
  function reload() { source.reload(); document.reload(); revision.reload(); action.clearError(); }
  if (denied) return <><Link href={href}>← Knowledge source</Link><KnowledgeError error={source.error || document.error || revision.error || action.error} retry={reload}/></>;
  return <><Link href={href}>← Knowledge source</Link><KnowledgeError error={source.error} retry={reload}/>
    {source.loading ? <p role="status">Checking source access…</p> : source.data && !source.data.canRead ? <section className="panel knowledge-panel"><h1>Document unavailable</h1><p className="notice">{source.data.enabled ? "An explicit source grant is required to open document content." : "This source is disabled."}</p><button className="secondary" onClick={reload}>Check access again</button></section> : <>
      <KnowledgeError error={document.error} retry={reload}/>
      {document.loading ? <p role="status">Loading document history…</p> : data && <>
        <header className="page-heading knowledge-heading"><div><p className="eyebrow">{source.data?.name} · document history</p><h1>{data.filename}</h1><p className="subtitle">{data.currentRevision ? `Search currently uses revision ${data.currentRevision}.` : "This document has no successful index yet."}</p></div><button className="secondary" disabled={action.busy} onClick={reload}>Refresh status</button></header>
        {message && <p className="notice" role="status">{message}</p>}
        {processing && <p className="notice" role="status">An ingestion attempt is processing. Refresh status to check its result before submitting another attempt.</p>}
        <section className="panel knowledge-panel"><h2>Revision and ingestion history</h2><div className="table-scroll agent-table"><table><caption className="sr-only">Document revisions and ingestion attempts</caption><thead><tr><th>Revision</th><th>Status</th><th>Size</th><th>Started</th><th>Finished</th><th>Details</th></tr></thead><tbody>
          {data.ingestions.map(attempt => <tr key={attempt.id}><td>{attempt.revision.number}{attempt.revision.number === data.currentRevision && <span className="agent-description">Current index</span>}</td><td><IngestionBadge status={attempt.status}/>{attempt.errorCode && <span className="agent-description">{ingestionError(attempt.errorCode)}</span>}</td><td>{formatBytes(attempt.revision.byteSize)}</td><td>{displayDate(attempt.startedAt)}</td><td>{displayDate(attempt.finishedAt)}</td><td><button className="secondary" disabled={action.busy} onClick={() => setSelection(attempt.revision.number)}>View revision {attempt.revision.number}</button></td></tr>)}
        </tbody></table></div></section>
        <section className="panel knowledge-panel"><div className="section-heading"><h2>Revision {number}</h2>{currentAttempt && <IngestionBadge status={currentAttempt.status}/>}</div><KnowledgeError error={revision.error} retry={revision.reload}/>
          {revision.loading ? <p role="status">Loading saved revision…</p> : revision.data && <>
            {number !== data.currentRevision && <p className="notice">This revision is not the current search index.</p>}
            <p className="small-copy muted">{formatBytes(revision.data.byteSize)} · saved {displayDate(revision.data.createdAt)} · {revision.data.chunks.length} indexed chunks</p>
            <pre className="knowledge-text knowledge-document-text" tabIndex={0} aria-label={`Saved document text, revision ${number}`}>{revision.data.content}</pre>
            {revision.data.chunks.length > 0 && <nav className="knowledge-chunks" aria-label={`Revision ${number} source citations`}>{revision.data.chunks.map(chunk => <Link key={chunk.id} className="secondary" href={`${href}/citations/${chunk.id}`}>Chunk {chunk.ordinal + 1}<span className="sr-only">, characters {chunk.startChar} to {chunk.endChar}</span></Link>)}</nav>}
          </>}
        </section>
        {source.data?.canContribute && <section className="panel knowledge-panel"><h2>Reindex or replace text</h2><p className="small-copy muted">Each submission creates a new revision. A failed replacement keeps the previous successful index. History is retained, with up to 100 revisions per document.</p>
          <form className="form knowledge-form" onSubmit={event => { event.preventDefault(); const replacement = replace || data.currentRevision === 0; if (replacement && !file) return; const expected = data.currentRevision; void action.run(async () => {
            const body = { expected_revision: expected, ...(replacement && file ? { content_base64: await encodeKnowledgeFile(file) } : {}) };
            return api<Ingestion>(`${base}/documents/${encodeURIComponent(documentId)}/reindex`, "POST", { ...body, request_id: action.requestId(body) });
          }, attempt => {
            setSelection(attempt.revision.number); setFile(null); if (fileInput.current) fileInput.current.value = "";
            setMessage(attempt.status === "succeeded" ? `Revision ${attempt.revision.number} is indexed.` : attempt.status === "processing" ? "Ingestion is processing. Refresh status to check the result." : ingestionError(attempt.errorCode));
            document.reload(); revision.reload();
          }); }}>
            <fieldset disabled={action.busy || processing}><legend>New ingestion attempt</legend>
              {data.currentRevision > 0 && <label className="checkbox-label"><input type="checkbox" checked={replace} onChange={event => { setReplace(event.target.checked); action.clearError(); }}/>Replace with a new text file</label>}
              {(replace || data.currentRevision === 0) ? <><label>Replacement file<input ref={fileInput} type="file" required accept=".txt,.md,text/plain,text/markdown" onChange={event => { setFile(event.target.files?.[0] || null); action.clearError(); }}/></label><p className="small-copy muted">UTF-8 .txt or .md, up to 256 KiB. The document keeps its name: {data.filename}.</p></> : <p>Reprocess the text from current revision {data.currentRevision}.</p>}
            </fieldset><KnowledgeError error={action.error}/><button className="primary" disabled={action.busy || processing || ((replace || data.currentRevision === 0) && !file)}>{action.busy ? "Processing…" : replace || data.currentRevision === 0 ? "Upload replacement and index" : "Create new index revision"}</button>
          </form>
        </section>}
      </>}
    </>}
  </>;
}
