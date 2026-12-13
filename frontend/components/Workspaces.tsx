"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError, Permissions } from "./api";
type Workspace = { id: string; name: string; role: string; status: string };
export default function Workspaces() {
  const [items, setItems] = useState<Workspace[] | null>(null);
  const [permissions, setPermissions] = useState<Permissions | null>(null);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const router = useRouter();
  useEffect(() => {
    let active = true;
    Promise.all([api<{ workspaces: Workspace[] }>("/api/me/workspaces"), api<Permissions>("/api/me/permissions")]).then(([data, p]) => {
      if (active) { setItems(data.workspaces); setPermissions(p); setError(""); }
    }).catch(e => { if (!active) return; if (e instanceof ApiError && e.status === 403) router.replace("/onboarding"); else setError("Could not load workspace access. Please retry."); });
    return () => { active = false; };
  }, [router, retry]);
  return <>{permissions?.canCreateWorkspace && <div className="button-row workspace-actions"><Link className="primary" href="/workspaces/new">Create workspace</Link><Link href="/workspaces/manage">Manage workspaces</Link></div>}{error && <div className="notice" role="alert">{error}<br/><button className="secondary" onClick={() => { setError(""); setItems(null); setRetry(retry + 1); }}>Retry</button></div>}{items === null && !error && <div className="loading" role="status"><span className="spinner"/>Checking your workspace access…</div>}{items?.length === 0 && <div className="empty"><h2>{permissions?.canCreateWorkspace ? "Create your first workspace" : "No workspace access yet"}</h2><p>{permissions?.canCreateWorkspace ? "Workspaces organize agents, members and access. Create a workspace and explicitly appoint its administrator." : "Your account is ready. An administrator must assign workspace membership before you can continue."}</p>{!permissions?.canCreateWorkspace && <Link className="secondary" href="/access-denied">How to get access</Link>}</div>}<div className="workspace-list">{items?.map(w => <article className="workspace" key={w.id}><h2>{w.name}</h2><p>{w.role} · {w.status === "active" ? "Access granted" : w.status === "pending" ? "Access pending" : w.status === "revoked" ? "Access revoked" : "Access denied"}</p>{w.status === "active" ? <Link className="primary" href={`/workspaces/${w.id}`}>Open workspace</Link> : <Link href="/access-denied">Contact administrator</Link>}</article>)}</div></>;
}
