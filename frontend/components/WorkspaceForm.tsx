"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api, WorkspaceInfo } from "./api";

export default function WorkspaceForm({ existing }: { existing?: WorkspaceInfo }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [created, setCreated] = useState<WorkspaceInfo | null>(null);
  const requestId = useRef<string | null>(null);
  const fingerprint = useRef("");
  const router = useRouter();
  if (created) return <section className="empty created-panel" role="status"><span className="success-symbol" aria-hidden="true">✓</span><h2>Workspace created</h2><p>{created.name} is ready. You are its workspace administrator. You can now add members and assign their roles.</p><div className="button-row"><Link className="primary" href={`/workspaces/${created.id}${created.canEnter ? "" : "/settings"}`}>{created.canEnter ? "Open workspace" : "View workspace settings"}</Link><Link href="/workspaces">Back to workspaces</Link></div></section>;
  return <form className="form workspace-form" onSubmit={async event => {
    event.preventDefault(); setBusy(true); setError(""); setSaved(false);
    const data = new FormData(event.currentTarget);
    const body = { name: String(data.get("name") || "").trim(), description: String(data.get("description") || "").trim() };
    try {
      if (existing) {
        await api(`/api/workspaces/${existing.id}`, "PATCH", body); setSaved(true); router.refresh();
      } else {
        const payload = body;
        const current = JSON.stringify(payload);
        if (current !== fingerprint.current) { requestId.current = crypto.randomUUID(); fingerprint.current = current; }
        setCreated(await api<WorkspaceInfo>("/api/workspaces", "POST", { ...payload, request_id: requestId.current }));
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Could not save workspace"); }
    finally { setBusy(false); }
  }}><label>Workspace name<input name="name" defaultValue={existing?.name} maxLength={100} required placeholder="e.g. Bank contract review"/></label><label>Description (optional)<textarea name="description" defaultValue={existing?.description} maxLength={1000} rows={3} placeholder="Describe the project, team and access boundary."/></label>{!existing && <div className="notice"><strong>You’ll be the workspace administrator</strong>You can manage this workspace and assign roles to its members. This does not grant access to other workspaces.</div>}{error && <div className="notice" role="alert">{error}</div>}{saved && <div className="notice" role="status">Workspace settings saved.</div>}<div className="button-row"><button className="primary" disabled={busy}>{busy ? "Saving…" : existing ? "Save changes" : "Create workspace"}</button><Link href={existing ? (existing.canEnter ? `/workspaces/${existing.id}` : "/workspaces/manage") : "/workspaces"}>Cancel</Link></div></form>;
}
