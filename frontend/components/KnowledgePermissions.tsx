"use client";
import { useEffect, useState } from "react";
import { api } from "./api";
import type { Member } from "./Members";
import type { GrantPage, SourceGrant } from "./knowledge-types";
import { useKnowledgeAction, useKnowledgeRead } from "./knowledge-hooks";
import { KnowledgeError, KnowledgePagination } from "./KnowledgeShared";

export default function KnowledgePermissions({ workspaceId, base, onChange }: { workspaceId: string; base: string; onChange: () => void }) {
  const [offset, setOffset] = useState(0), [userId, setUserId] = useState("");
  const [access, setAccess] = useState<SourceGrant["access"]>("reader"), [enabled, setEnabled] = useState(true);
  const [selection, setSelection] = useState<{ userId: string; grant: SourceGrant | null; loading: boolean; error: Error | null }>({ userId: "", grant: null, loading: false, error: null });
  const [lookupRevision, setLookupRevision] = useState(0), [message, setMessage] = useState("");
  const grants = useKnowledgeRead<GrantPage>(`${base}/grants?limit=25&offset=${offset}`);
  const members = useKnowledgeRead<{ members: Member[] }>(`/api/workspaces/${encodeURIComponent(workspaceId)}/members`);
  const action = useKnowledgeAction();
  // Look through every grant page when selecting a person, so editing never assumes an unseen grant is new.
  useEffect(() => {
    let cancelled = false;
    setSelection({ userId, grant: null, loading: !!userId, error: null });
    action.clearError();
    if (userId) void (async () => {
      let offset = 0, found: SourceGrant | null = null;
      while (!cancelled) {
        const page = await api<GrantPage>(`${base}/grants?limit=100&offset=${offset}`);
        found = page.grants.find(grant => grant.userId === userId) || null;
        if (found || page.grants.length === 0 || offset + page.grants.length >= page.total) break;
        offset += page.grants.length;
      }
      if (!cancelled) {
        setSelection({ userId, grant: found, loading: false, error: null });
        setAccess(found?.access || "reader"); setEnabled(found?.enabled ?? true);
      }
    })().catch(error => { if (!cancelled) setSelection({ userId, grant: null, loading: false, error: error instanceof Error ? error : new Error("Could not load this member’s grant.") }); });
    return () => { cancelled = true; };
  }, [base, userId, lookupRevision]);
  const activeMembers = members.data?.members.filter(member => member.status === "active" && member.accountActive) || [];
  const names = new Map(members.data?.members.map(member => [member.userId, member.name || member.email || member.userId]));
  const knownUsers = new Set(activeMembers.map(member => member.userId));
  const isActive = knownUsers.has(userId);
  const ready = !!userId && selection.userId === userId && !selection.loading && !selection.error;
  const selected = selection.userId === userId ? selection.grant : null;
  return <section className="panel knowledge-panel"><h2>Source permissions</h2>
    <p className="small-copy muted">Readers can search and open documents. Contributors can also upload and reindex. Source grants apply independently of workspace roles. Admins need an explicit grant to read content.</p>
    {message && <p className="notice" role="status">{message}</p>}
    <KnowledgeError error={grants.error} retry={grants.reload}/><KnowledgeError error={members.error} retry={members.reload}/>
    {grants.loading || members.loading ? <p role="status">Loading source permissions…</p> : grants.data && members.data && <>
      <div className="table-scroll agent-table"><table><caption className="sr-only">Source member grants</caption><thead><tr><th>Member</th><th>Access</th><th>State</th><th>Action</th></tr></thead><tbody>
        {grants.data.grants.map(grant => <tr key={grant.userId}><td>{names.get(grant.userId) || `Former member (${grant.userId.slice(0, 8)})`}</td><td className="capitalize">{grant.access}</td><td>{!grant.enabled ? "Revoked" : knownUsers.has(grant.userId) ? "Granted" : "Member inactive"}</td><td><button className="secondary" disabled={action.busy} onClick={() => { setUserId(grant.userId); setLookupRevision(value => value + 1); setMessage(""); }}>Review access</button></td></tr>)}
      </tbody></table></div>
      <KnowledgePagination label="Grants" offset={offset} total={grants.data.total} busy={action.busy} onChange={setOffset}/>
      <form className="form knowledge-form" onSubmit={event => {
        event.preventDefault(); if (!ready || (selected?.enabled && !enabled && !window.confirm("Revoke this member’s source access? Future content requests will be denied."))) return;
        void action.run(() => api<SourceGrant>(`${base}/grants/${encodeURIComponent(userId)}`, "PUT", { access, enabled, expected_revision: selected?.revision }), () => {
          setMessage(enabled ? "Source access saved." : "Source access revoked."); grants.reload(); setLookupRevision(value => value + 1); onChange();
        });
      }}><h3>Review member access</h3><fieldset disabled={action.busy}><legend>Grant details</legend>
        <label>Workspace member<select required value={userId} onChange={event => { setUserId(event.target.value); setMessage(""); }}><option value="">Select a member</option>{activeMembers.map(member => <option key={member.userId} value={member.userId}>{member.name || member.email || member.userId}</option>)}
          {userId && !knownUsers.has(userId) && <option value={userId}>{names.get(userId) || "Former member"} (inactive)</option>}</select></label>
        {selection.loading && <p role="status">Checking existing grant…</p>}
        <KnowledgeError error={selection.error} retry={() => setLookupRevision(value => value + 1)}/>
        <label>Content access<select value={access} disabled={!ready} onChange={event => setAccess(event.target.value as SourceGrant["access"])}><option value="reader">Reader</option><option value="contributor">Contributor</option></select></label>
        <label className="checkbox-label"><input type="checkbox" checked={enabled} disabled={!ready} onChange={event => setEnabled(event.target.checked)}/>Allow source access</label>
        {userId && !isActive && <p className="notice">This member is inactive. You can revoke an existing grant.</p>}
      </fieldset><KnowledgeError error={action.error}/><button className="primary" disabled={action.busy || !ready || (enabled && !isActive)}>{action.busy ? "Saving…" : enabled ? "Save source access" : "Revoke source access"}</button></form>
    </>}
  </section>;
}
