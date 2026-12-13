"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import UserLookup, { Account } from "./UserLookup";
import { api, roles } from "./api";
export type Member = { id: string; userId: string; name: string; email: string | null; role: string; status: string; accountActive: boolean };
export default function Members({ workspaceId, initial, userId, platformAdmin }: { workspaceId: string; initial: Member[]; userId: string; platformAdmin: boolean }) {
  const [members, setMembers] = useState(initial);
  const [selected, setSelected] = useState<Account | null>(null);
  const [role, setRole] = useState("Viewer");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [editing, setEditing] = useState<Member | null>(null);
  const [editRole, setEditRole] = useState("Viewer");
  const [editStatus, setEditStatus] = useState("active");
  const [dialogError, setDialogError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const router = useRouter();
  const base = `/api/workspaces/${workspaceId}`;
  useEffect(() => { if (editing && !dialog.current?.open) dialog.current?.showModal(); }, [editing]);
  async function reload() { setMembers((await api<{ members: Member[] }>(`${base}/members`)).members); router.refresh(); }
  return <><div className="notice">Membership is specific to this workspace. Changing access here does not change the person’s other workspaces or grant platform administration.</div><div className="member-layout"><section className="panel member-list"><h2>Members <span className="count-badge">{members.length}</span></h2>{message && <p className="notice" role="status">{message}</p>}<div className="table-scroll"><table><caption className="sr-only">Workspace membership and permissions</caption><thead><tr><th>Person</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead><tbody>{members.map(m => <tr key={m.id}><td><strong>{m.name || "Registered user"}{m.userId === userId ? " (you)" : ""}</strong><span className="member-email">{m.email || "No email provided"}</span>{!m.accountActive && <small>Account disabled</small>}</td><td>{m.role}</td><td><span className="role-badge">{m.status}</span></td><td><button className="secondary" onClick={() => { setEditing(m); setEditRole(m.role); setEditStatus(m.status); setDialogError(""); }}>Edit access<span className="sr-only"> for {m.name}</span></button></td></tr>)}</tbody></table></div></section><section className="panel"><h2>Add a member</h2><p className="muted small-copy">Assign a registered person an explicit workspace role.</p><form className="form" onSubmit={async e => {
    e.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      if (!selected) throw Error("Select a registered account first.");
      await api(`${base}/members`, "POST", { user_id: selected.id, role });
      await reload(); setMessage(`${selected.name} was added as ${role}.`); setSelected(null); setRole("Viewer");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not add member"); }
    finally { setBusy(false); }
  }}><UserLookup endpoint={`${base}/eligible-users`} selected={selected} onSelect={setSelected}/><label>Role<select value={role} onChange={e => setRole(e.target.value)}>{roles.map(r => <option key={r}>{r}</option>)}</select></label><p className="small-copy muted">Workspace admins manage settings and members. Developers, Approvers and Viewers cannot manage membership.</p>{error && <div className="notice" role="alert">{error}</div>}<button className="primary" disabled={busy || !selected}>{busy ? "Adding…" : "Add member"}</button></form></section></div><dialog ref={dialog} onClose={() => setEditing(null)}><form className="form" onSubmit={async e => {
    e.preventDefault(); if (!editing) return; setBusy(true); setDialogError("");
    try {
      const changed = await api<Member>(`${base}/members/${editing.id}`, "PATCH", { role: editRole, status: editStatus });
      dialog.current?.close();
      if (changed.userId === userId && !platformAdmin && (changed.role !== "Workspace admin" || changed.status !== "active")) {
        router.replace(changed.status === "active" ? `/workspaces/${workspaceId}` : "/workspaces"); router.refresh(); return;
      }
      await reload(); setMessage(`Access updated for ${changed.name}.`);
    } catch (e) { setDialogError(e instanceof Error ? e.message : "Could not change access"); }
    finally { setBusy(false); }
  }}><h2>Edit workspace access</h2><p>{editing?.name}<br/><span className="muted">{editing?.email}</span></p><label>Role<select value={editRole} onChange={e => setEditRole(e.target.value)}>{roles.map(r => <option key={r}>{r}</option>)}</select></label><label>Access status<select value={editStatus} onChange={e => setEditStatus(e.target.value)}>{["active", "pending", "denied", "revoked"].map(s => <option key={s}>{s}</option>)}</select></label><div className="notice">Revocation blocks subsequent workspace requests. The last active workspace administrator cannot be removed or demoted.</div>{dialogError && <div className="notice" role="alert">{dialogError}</div>}<div className="button-row"><button type="submit" className="primary" disabled={busy}>{busy ? "Saving…" : "Confirm access change"}</button><button className="secondary" type="button" onClick={() => dialog.current?.close()}>Cancel</button></div></form></dialog></>;
}
