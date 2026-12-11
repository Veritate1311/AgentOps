"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
type Workspace = { id: string; name: string; role: string; status: string };
export default function Workspaces() {
  const [items, setItems] = useState<Workspace[] | null>(null);
  const [error, setError] = useState("");
  const [opened, setOpened] = useState("");
  const [retry, setRetry] = useState(0);
  const router = useRouter();
  useEffect(() => {
    let active = true;
    fetch("/api/me/workspaces", { cache: "no-store" }).then(async r => {
      if (r.status === 401) { router.replace("/signin?error=expired"); return; }
      if (r.status === 403) { router.replace("/onboarding"); return; }
      if (!r.ok) throw Error();
      const data = await r.json(); if (active) { setItems(data.workspaces); setError(""); }
    }).catch(() => { if (active) setError("Could not load workspace access. Please retry."); });
    return () => { active = false; };
  }, [router, retry]);
  async function open(w: Workspace) {
    try {
      const r = await fetch(`/api/workspaces/${encodeURIComponent(w.id)}/access`, { cache: "no-store" });
      if (r.status === 401) { router.replace("/signin?error=expired"); return; }
      if (r.status === 403) { setError("Your workspace access has changed. Contact your administrator."); return; }
      if (!r.ok) throw Error();
      setOpened(w.name);
    } catch { setError("Could not verify access. Please retry."); }
  }
  return <>{error ? <div className="notice" role="alert">{error}<br/><button className="secondary" onClick={() => { setError(""); setItems(null); setRetry(retry + 1); }}>Retry</button></div> : null}{items === null && !error ? <div className="loading" role="status"><span className="spinner"/>Checking your workspace access…</div> : null}{items?.length === 0 ? <div className="empty"><h2>No workspace access yet</h2><p>Your account is ready. An administrator must assign workspace membership before you can continue.</p><a className="secondary" href="/access-denied">How to get access</a></div> : null}<div className="workspace-list">{items?.map(w => <article className="workspace" key={w.id}><h2>{w.name}</h2><p>{w.role} · {w.status === "active" ? "Access granted" : w.status === "pending" ? "Access pending" : "Access denied"}</p>{w.status === "active" ? <button className="primary" onClick={() => open(w)}>Open workspace</button> : <a href="/access-denied">Contact administrator</a>}</article>)}</div>{opened && <div className="notice" role="status"><strong>Access verified · {opened}</strong>Workspace features will be available in a subsequent release.</div>}</>;
}
