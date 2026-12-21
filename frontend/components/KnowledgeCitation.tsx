"use client";
import Link from "next/link";
import type { Citation } from "./knowledge-types";
import { useKnowledgeRead } from "./knowledge-hooks";
import { KnowledgeError } from "./KnowledgeShared";
import { knowledgeHref, knowledgePath } from "./knowledge-utils";

export default function KnowledgeCitation({ workspaceId, sourceId, chunkId }: { workspaceId: string; sourceId: string; chunkId: string }) {
  const request = useKnowledgeRead<Citation>(`${knowledgePath(workspaceId, sourceId)}/citations/${encodeURIComponent(chunkId)}`);
  const href = knowledgeHref(workspaceId, sourceId), citation = request.data;
  return <><Link href={href}>← Knowledge source</Link><KnowledgeError error={request.error} retry={request.reload}/>
    {request.loading ? <p role="status">Checking citation access…</p> : citation && <>
      <header className="page-heading knowledge-heading"><div><p className="eyebrow">Source citation</p><h1>{citation.filename}</h1><p className="subtitle">Revision {citation.revision} · chunk {citation.ordinal + 1}</p></div><button className="secondary" onClick={request.reload}>Recheck citation</button></header>
      <section className="panel knowledge-panel"><h2>Cited text</h2>{!citation.isCurrent && <p className="notice">This citation refers to a historical revision. New searches use the document’s current successful index.</p>}
        <pre className="knowledge-text knowledge-document-text" tabIndex={0} aria-label="Exact cited text">{citation.content}</pre><p className="small-copy muted">Characters {citation.startChar}–{citation.endChar}, with the end position excluded. Text is shown exactly as saved.</p>
        <Link className="secondary" href={`${href}/documents/${citation.documentId}`}>Open document history</Link>
      </section>
    </>}
  </>;
}
