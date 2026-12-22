import Link from "next/link";

export type RunCitation = { label: string; sourceId: string; documentId: string; filename: string; revision: number; revisionId: string; chunkId: string; startChar: number; endChar: number; score: number; referenced: boolean };
export default function KnowledgeRunCitations({ workspaceId, citations }: { workspaceId: string; citations?: RunCitation[] }) {
  if (!citations?.length) return null;
  return <section className="knowledge-panel"><h3>Retrieved context</h3><ul>{citations.map(item => <li key={item.label}><Link href={`/workspaces/${encodeURIComponent(workspaceId)}/knowledge/${encodeURIComponent(item.sourceId)}/citations/${encodeURIComponent(item.chunkId)}`}>[{item.label}] {item.filename} · revision {item.revision}</Link><span className="agent-description">{item.referenced ? "Referenced by the model" : "Retrieved, without a model reference"}</span></li>)}</ul><p className="small-copy muted">Links identify the retrieved source text. A model citation does not verify factual accuracy.</p></section>;
}
