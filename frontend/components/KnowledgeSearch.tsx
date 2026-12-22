"use client";
import Link from "next/link";
import { useState } from "react";
import { api } from "./api";
import type { SearchResponse } from "./knowledge-types";
import { useKnowledgeAction, accessLost } from "./knowledge-hooks";
import { KnowledgeError } from "./KnowledgeShared";
import { knowledgeHref } from "./knowledge-utils";

export default function KnowledgeSearch({ workspaceId, sourceId, base }: { workspaceId: string; sourceId: string; base: string }) {
  const [query, setQuery] = useState(""), [limit, setLimit] = useState(5);
  const [result, setResult] = useState<SearchResponse | null>(null), [submitted, setSubmitted] = useState("");
  const action = useKnowledgeAction(), href = knowledgeHref(workspaceId, sourceId);
  const denied = accessLost(action.error);
  return <section className="panel knowledge-panel"><h2>Test retrieval</h2>
    <p className="small-copy muted">Search the current indexed revisions in this source. This is keyword retrieval with citations. Native agents can use approved attachments in Playground; semantic search remains planned.</p>
    <form className="form knowledge-form" onSubmit={event => { event.preventDefault(); setResult(null); setSubmitted(""); void action.run(() => api<SearchResponse>(`${base}/search`, "POST", { query: query.trim(), limit }), data => { setResult(data); setSubmitted(query.trim()); }); }}>
      <fieldset disabled={action.busy || denied}><legend>Search this source</legend><label>Search query<input required maxLength={200} value={query} onChange={event => { setQuery(event.target.value); setResult(null); }}/></label>
        <label>Maximum results<select value={limit} onChange={event => { setLimit(Number(event.target.value)); setResult(null); }}>{[5, 10, 20].map(value => <option key={value} value={value}>{value} chunks</option>)}</select></label></fieldset>
      <button className="primary" disabled={action.busy || denied || !query.trim()}>{action.busy ? "Searching…" : "Search documents"}</button>
    </form><KnowledgeError error={action.error}/>{denied && <p className="notice">Reload the source to check your current access.</p>}
    {!denied && result && <div className="knowledge-results" aria-live="polite"><h3>{result.results.length} {result.results.length === 1 ? "result" : "results"} for “{submitted}”</h3>
      {result.results.length ? result.results.map(item => <article className="knowledge-result" key={item.citationId}><div className="section-heading"><h4>{item.filename}</h4><span className="role-badge">Revision {item.revision} · chunk {item.ordinal + 1}</span></div>
        <pre className="knowledge-text knowledge-snippet">{item.content}</pre><Link className="secondary" href={`${href}/citations/${item.citationId}`}>Open source citation<span className="sr-only"> for {item.filename}, chunk {item.ordinal + 1}</span></Link>
      </article>) : <p className="notice">No matching chunks. Try fewer or different keywords, or check that a document has a successful index.</p>}
    </div>}
  </section>;
}
