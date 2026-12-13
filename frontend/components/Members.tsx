"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { roleLabel } from "./roles";
import { api, roles } from "./api";
type Invitation = {id:string;email:string;role:string;status:string;emailStatus:string;emailErrorCode:string|null};
type InvitationList = {invitations:Invitation[];emailMode:"disabled"|"resend_test"|"resend"};
function emailStatusText(i: Invitation) {
  if(i.emailErrorCode === "test_recipient_only") return "No additional email sent: test mode only allows the configured Resend account email.";
  if(i.emailErrorCode === "email_rate_limited") return "Email rate limit reached. Try sending again in a minute.";
  switch(i.emailStatus) {
    case "accepted": return "Accepted by Resend for sending. Inbox delivery is not yet confirmed.";
    case "restricted": return "No email sent: test mode only allows the configured Resend account email.";
    case "failed": return "Resend rejected this email. Check the API key, sender domain and recipient restrictions.";
    case "unknown": return "Email result unknown. Retry after a minute to safely check the same send attempt.";
    case "sending": return "Email attempt pending. If interrupted, retry after a minute.";
    default: return "No email sent: email delivery is not configured.";
  }
}
export type Member = { id: string; userId: string; name: string; email: string | null; role: string; status: string; accountActive: boolean };
export default function Members({ workspaceId, initial, userId, platformAdmin }: { workspaceId: string; initial: Member[]; userId: string; platformAdmin: boolean }) {
  const [members, setMembers] = useState(initial);
  const [email, setEmail] = useState("");
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [emailMode, setEmailMode] = useState<InvitationList["emailMode"]>("disabled");
  async function loadInvitations() { const data = await api<InvitationList>(`${base}/invitations`); setInvitations(data.invitations); setEmailMode(data.emailMode); }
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
  useEffect(() => { api<InvitationList>(`${base}/invitations`).then(data => { setInvitations(data.invitations); setEmailMode(data.emailMode); }).catch(() => setError("Could not load invitations. Reload to retry.")); }, [base]);
  useEffect(() => { if (editing && !dialog.current?.open) dialog.current?.showModal(); }, [editing]);
  async function reload() { setMembers((await api<{ members: Member[] }>(`${base}/members`)).members); router.refresh(); }
  return <><div className="notice">Membership is specific to this workspace. Changing access here does not change the person’s other workspaces or grant platform administration.</div><div className="member-layout"><section className="panel member-list"><h2>Members <span className="count-badge">{members.length}</span></h2>{message && <p className="notice" role="status">{message}</p>}<div className="table-scroll"><table><caption className="sr-only">Workspace membership and permissions</caption><thead><tr><th>Person</th><th>Role</th><th>Status</th><th>Actions</th></tr></thead><tbody>{members.map(m => <tr key={m.id}><td><strong>{m.name || "Registered user"}{m.userId === userId ? " (you)" : ""}</strong><span className="member-email">{m.email || "No email provided"}</span>{!m.accountActive && <small>Account disabled</small>}</td><td>{roleLabel(m.role)}</td><td><span className="role-badge">{m.status}</span></td><td><button className="secondary" onClick={() => { setEditing(m); setEditRole(m.role); setEditStatus(m.status); setDialogError(""); }}>Edit access<span className="sr-only"> for {m.name}</span></button></td></tr>)}</tbody></table></div></section><section className="panel"><h2>Invite a member</h2><p className="muted small-copy">Invite by email and choose what they can do in this workspace.</p><form className="form" onSubmit={async e => {
    e.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const invitation = await api<Invitation>(`${base}/invitations`, "POST", { email, role });
      await loadInvitations(); setMessage(`Invitation created for ${email} as ${roleLabel(role)}. They can sign in with this email and accept it from Workspaces. ${emailStatusText(invitation)}`); setEmail(""); setRole("Viewer");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not add member"); }
    finally { setBusy(false); }
  }}><label>Email address<input type="email" required maxLength={320} autoComplete="email" value={email} onChange={e => setEmail(e.target.value)}/></label><label>Role<select value={role} onChange={e => setRole(e.target.value)}>{roles.map(r => <option key={r} value={r}>{roleLabel(r)}</option>)}</select></label><p className="small-copy muted">Admin: settings and members. Agent developer: agent configuration and testing. Approver: review sensitive actions. Viewer: read-only access.</p>{error && <div className="notice" role="alert">{error}</div>}<button className="primary" disabled={busy}>{busy ? "Inviting…" : "Invite"}</button></form><p className="small-copy muted">Invitations expire after 7 days. Recipients must sign in with the invited email and accept. {emailMode === "disabled" ? "Email delivery is not configured." : emailMode === "resend_test" ? "Resend test mode: email can only be sent to the configured Resend account email. Other invitations remain available in-app." : "Invitation emails are sent through Resend. Recipients must still sign in and accept."}</p><div className="invitation-list"><h3>Invitations</h3>{invitations.length === 0 && <p className="muted">No invitations yet.</p>}{invitations.map(i => <div className="invitation-item" key={i.id}><strong>{i.email}</strong><p>{roleLabel(i.role)} · {i.status}</p><p className="muted">{emailStatusText(i)}</p>{i.status === "pending" && emailMode !== "disabled" && <button className="secondary" disabled={busy} onClick={async () => { setBusy(true); setError(""); try { const result = await api<Invitation>(`${base}/invitations/${i.id}/send-email`, "POST"); await loadInvitations(); setMessage(emailStatusText(result)); } catch(e) { setError(e instanceof Error ? e.message : "Could not send email"); } finally { setBusy(false); } }}>{i.emailStatus === "accepted" ? "Resend email" : "Send email"}<span className="sr-only"> to {i.email}</span></button>}{i.status === "pending" && <button className="secondary" disabled={busy} onClick={async () => { setBusy(true); setError(""); try { await api(`${base}/invitations/${i.id}/revoke`, "POST"); await loadInvitations(); } catch(e) { setError(e instanceof Error ? e.message : "Could not revoke invitation"); } finally { setBusy(false); } }}>Revoke invitation<span className="sr-only"> for {i.email}</span></button>}</div>)}</div></section></div><dialog ref={dialog} onClose={() => setEditing(null)}><form className="form" onSubmit={async e => {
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
  }}><h2>Edit workspace access</h2><p>{editing?.name}<br/><span className="muted">{editing?.email}</span></p><label>Role<select value={editRole} onChange={e => setEditRole(e.target.value)}>{roles.map(r => <option key={r} value={r}>{roleLabel(r)}</option>)}</select></label><label>Access status<select value={editStatus} onChange={e => setEditStatus(e.target.value)}>{["active", "pending", "denied", "revoked"].map(s => <option key={s}>{s}</option>)}</select></label><div className="notice">Revocation blocks subsequent workspace requests. The last active workspace administrator cannot be removed or demoted.</div>{dialogError && <div className="notice" role="alert">{dialogError}</div>}<div className="button-row"><button type="submit" className="primary" disabled={busy}>{busy ? "Saving…" : "Confirm access change"}</button><button className="secondary" type="button" onClick={() => dialog.current?.close()}>Cancel</button></div></form></dialog></>;
}
