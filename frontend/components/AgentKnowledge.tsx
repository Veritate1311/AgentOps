"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "./api";
import type { AgentRecord } from "./agent-types";
import { useKnowledgeAction, useKnowledgeRead } from "./knowledge-hooks";
import { KnowledgeError, KnowledgePagination } from "./KnowledgeShared";

type Binding = { source_id: string; grant_revision: number };
type Source = { sourceId: string; name: string; sourceEnabled: boolean; canRead: boolean; grant: { enabled: boolean; revision: number } | null };
type Options = { sources: Source[]; total: number; bindings: Binding[]; agentRevision: number; canManage: boolean; canEdit: boolean };

export default function AgentKnowledge({ agent, onSaved, onDirty }: { agent: AgentRecord; onSaved: (agent: AgentRecord) => void; onDirty: (dirty: boolean) => void }) {
  const [offset, setOffset] = useState(0), [selected, setSelected] = useState<Binding[] | null>(null), [message, setMessage] = useState("");
  const base = `/api/workspaces/${agent.workspaceId}/agents/${agent.id}`;
  const options = useKnowledgeRead<Options>(`${base}/knowledge?limit=25&offset=${offset}`), action = useKnowledgeAction();
  const [expected, setExpected] = useState(agent.revision);
  useEffect(() => {
    if (options.data && selected === null) { setSelected(options.data.bindings); setExpected(options.data.agentRevision); }
  }, [options.data, selected]);
  useEffect(() => {
    if (options.data && selected !== null) onDirty(JSON.stringify(selected) !== JSON.stringify(options.data.bindings));
  }, [selected, options.data, onDirty]);
  useEffect(() => () => onDirty(false), [onDirty]);
  const choices = selected || options.data?.bindings || [];
  function toggle(source: Source, checked: boolean) {
    setSelected(checked ? [...choices.filter(item => item.source_id !== source.sourceId), { source_id: source.sourceId, grant_revision: source.grant!.revision }] : choices.filter(item => item.source_id !== source.sourceId));
    setMessage("");
  }
  function capability(source: Source, enabled: boolean) {
    if (!enabled && !window.confirm("Revoke this agent’s source capability? Existing knowledge sessions using it will become inaccessible.")) return;
    void action.run(() => api(`${base}/knowledge/grants/${source.sourceId}`, "PUT", { enabled, expected_revision: source.grant?.revision }), () => {
      setMessage(enabled ? "Agent capability approved. Review and save the attachment separately." : "Agent capability revoked. Remove or review the attachment before new sessions."); options.reload();
    });
  }
  return <section className="panel knowledge-panel"><div className="section-heading"><h2>Agent knowledge</h2><button className="secondary" disabled={action.busy || options.loading} onClick={() => { if (selected && JSON.stringify(selected) !== JSON.stringify(options.data?.bindings || []) && !window.confirm("Discard unsaved knowledge attachments?")) return; setSelected(null); options.reload(); }}>Reload sources and bindings</button></div>
    <p className="small-copy muted">An Admin approves each source for this agent. Editors and runners also need their own source reader/contributor grants. Sessions pin the current successful document revisions; start a new session after reindexing to use new text.</p>
    {message && <p className="notice" role="status">{message}</p>}<KnowledgeError error={options.error} retry={options.reload}/><KnowledgeError error={action.error}/>
    {options.loading ? <p role="status">Loading agent source capabilities…</p> : options.data && <>
      <div className="table-scroll agent-table"><table><caption className="sr-only">Approved source capabilities and agent attachments</caption><thead><tr><th>Attach</th><th>Source</th><th>Your content access</th><th>Agent capability</th>{options.data.canManage && <th>Approval</th>}</tr></thead><tbody>
        {options.data.sources.map(source => { const binding = choices.find(item => item.source_id === source.sourceId); const stale = binding && (!source.grant?.enabled || binding.grant_revision !== source.grant.revision); const eligible = source.canRead && source.sourceEnabled && source.grant?.enabled; return <tr key={source.sourceId}>
          <td><input type="checkbox" aria-label={`Attach ${source.name}`} checked={!!binding} disabled={action.busy || !options.data?.canEdit || (!binding && (!eligible || choices.length >= 3))} onChange={event => toggle(source, event.target.checked)}/></td>
          <td><Link href={`/workspaces/${agent.workspaceId}/knowledge/${source.sourceId}`}>{source.name}</Link>{!source.sourceEnabled && <span className="agent-description">Source disabled</span>}</td><td>{source.canRead ? "Granted" : "Requires your own source grant"}</td>
          <td>{source.grant?.enabled ? `Approved r${source.grant.revision}` : "Not approved"}{stale && <><span className="agent-description">Attachment needs review</span>{eligible && <button className="secondary" disabled={action.busy || !options.data?.canEdit} onClick={() => toggle(source, true)}>Review current grant</button>}</>}</td>
          {options.data?.canManage && <td><button className="secondary" disabled={action.busy || (!source.grant?.enabled && (!source.sourceEnabled || agent.lifecycle === "archived"))} onClick={() => capability(source, !source.grant?.enabled)}>{source.grant?.enabled ? "Revoke capability" : "Approve capability"}</button></td>}
        </tr>; })}
      </tbody></table></div>
      {options.data.sources.length === 0 && <p className="notice">No sources available. Create a knowledge source or ask an Admin for source access.</p>}
      <KnowledgePagination label="Agent sources" offset={offset} total={options.data.total} busy={action.busy} onChange={setOffset}/>
      <div className="snapshot-panel"><h3>Selected attachments · {choices.length}/3</h3>{choices.length ? <ul>{choices.map(binding => <li key={binding.source_id}>Source {options.data?.sources.find(source => source.sourceId === binding.source_id)?.name || binding.source_id} · grant r{binding.grant_revision}{options.data?.canEdit && <button className="text-button" disabled={action.busy} onClick={() => setSelected(choices.filter(item => item.source_id !== binding.source_id))}>Remove<span className="sr-only"> {binding.source_id}</span></button>}</li>)}</ul> : <p className="small-copy muted">This agent has no knowledge attachments.</p>}</div>
      {options.data.canEdit && <button className="primary" disabled={action.busy || selected === null || choices.length > 3} onClick={() => void action.run(async () => {
        await api(`${base}/knowledge/bindings`, "PUT", { expected_revision: expected, knowledge_sources: choices });
        return api<AgentRecord>(base);
      }, saved => { setSelected(null); setExpected(saved.revision); setMessage("Knowledge attachments saved. Create an immutable version or start a new Playground session."); onDirty(false); onSaved(saved); options.reload(); })}>{action.busy ? "Saving…" : "Save knowledge attachments"}</button>}
      <p className="notice">Keyword retrieval is bounded to the first 200 characters of each prompt, at most three chunks and the existing total context limit. No matching context produces a controlled error before a model call.</p>
    </>}
  </section>;
}
