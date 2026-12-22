"use client";
import Link from "next/link";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "./api";
import type { DocumentPage, Ingestion } from "./knowledge-types";
import { useKnowledgeAction, useKnowledgeRead, accessLost } from "./knowledge-hooks";
import { KnowledgeError, KnowledgePagination } from "./KnowledgeShared";
import { encodeKnowledgeFile, formatBytes, knowledgeHref } from "./knowledge-utils";

export default function KnowledgeDocuments({ workspaceId, sourceId, base, canContribute }: { workspaceId: string; sourceId: string; base: string; canContribute: boolean }) {
  const [offset, setOffset] = useState(0), [file, setFile] = useState<File | null>(null);
  const documents = useKnowledgeRead<DocumentPage>(`${base}/documents?limit=25&offset=${offset}`);
  const action = useKnowledgeAction(), router = useRouter(), href = knowledgeHref(workspaceId, sourceId);
  const denied = accessLost(documents.error) || accessLost(action.error);
  if (denied) return <section className="panel knowledge-panel"><KnowledgeError error={documents.error || action.error}/><p>Reload the source to check your current access.</p></section>;
  return <>
    {canContribute && <section className="panel knowledge-panel"><h2>Upload a document</h2><p className="small-copy muted">UTF-8 .txt or .md, up to 256 KiB. A source retains up to 100 documents and 5 MiB of text across revisions and chunks. Use a document’s history page to replace existing content.</p>
      <form className="form knowledge-form" onSubmit={event => { event.preventDefault(); if (!file) return; void action.run(async () => {
        const body = { filename: file.name, content_base64: await encodeKnowledgeFile(file) };
        return api<Ingestion>(`${base}/documents`, "POST", { ...body, request_id: action.requestId(body) });
      }, result => router.push(`${href}/documents/${result.documentId}`)); }}>
        <label>Document file<input type="file" required accept=".txt,.md,text/plain,text/markdown" disabled={action.busy} onChange={event => { setFile(event.target.files?.[0] || null); action.clearError(); }}/></label>
        {file && <p className="small-copy muted">{file.name} · {formatBytes(file.size)}</p>}
        <KnowledgeError error={action.error}/><button className="primary" disabled={action.busy || !file}>{action.busy ? "Uploading and processing…" : "Upload document"}</button>
      </form></section>}
    <section className="panel knowledge-panel" aria-busy={documents.loading}><div className="section-heading"><h2>Documents{documents.data ? ` · ${documents.data.total}` : ""}</h2><button className="secondary" disabled={documents.loading || action.busy} onClick={documents.reload}>Refresh documents</button></div>
      <KnowledgeError error={documents.error} retry={documents.reload}/>
      {documents.loading ? <p role="status">Loading documents…</p> : documents.data && <>
        {documents.data.documents.length ? <div className="table-scroll agent-table"><table><caption className="sr-only">Source documents and indexed revisions</caption><thead><tr><th>Document</th><th>Current index</th><th>Latest attempt</th><th>Details</th></tr></thead><tbody>
          {documents.data.documents.map(document => <tr key={document.id}><td><Link className="agent-name" href={`${href}/documents/${document.id}`}>{document.filename}</Link></td><td>{document.currentRevision ? `Revision ${document.currentRevision}` : "No successful index"}</td><td>Revision {document.latestRevision}{document.latestRevision > document.currentRevision && <span className="agent-description">View history for processing status</span>}</td><td><Link href={`${href}/documents/${document.id}`}>View history</Link></td></tr>)}
        </tbody></table></div> : <div className="agent-empty"><h3>No documents yet</h3><p>{canContribute ? "Upload your first text or Markdown file." : "A contributor can upload documents to this source."}</p></div>}
        <KnowledgePagination label="Documents" offset={offset} total={documents.data.total} busy={documents.loading || action.busy} onChange={setOffset}/>
      </>}
    </section>
  </>;
}
