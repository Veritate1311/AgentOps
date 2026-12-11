"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
type Session = { user: { name: string; email: string | null; onboarded: boolean }; csrfToken: string };
export function AccountIdentity({ session }: { session: Session }) {
  const [csrf, setCsrf] = useState(session.csrfToken);
  const [error, setError] = useState("");
  const router = useRouter();
  useEffect(() => {
    // Rotate only while the user is active. Polling must never extend server inactivity.
    let lastActivity = 0;
    let lastReported = 0;
    let lastRotated = Date.now();
    const activity = () => { lastActivity = Date.now(); };
    window.addEventListener("pointerdown", activity);
    window.addEventListener("keydown", activity);
    const interval = setInterval(async () => {
      if (document.visibilityState !== "visible" || lastActivity <= lastReported) return;
      try {
        const current = await fetch("/api/auth/session", { cache: "no-store" });
        if (current.status === 401) { router.replace("/signin?error=expired"); return; }
        if (!current.ok) return;
        const s = await current.json();
        const activity = await fetch("/api/auth/session/activity", { method: "POST", headers: { "X-CSRF-Token": s.csrfToken } });
        if (!activity.ok) return;
        lastReported = lastActivity;
        if (Date.now() - lastRotated < 5 * 60_000) return;
        const rotated = await fetch("/api/auth/session/rotate", { method: "POST", headers: { "X-CSRF-Token": s.csrfToken } });
        if (rotated.ok) { setCsrf((await rotated.json()).csrfToken); lastRotated = Date.now(); router.refresh(); }
        else if (rotated.status === 401) router.replace("/signin?error=expired");
      } catch { /* A network interruption must not destroy the user's page. */ }
    }, 60_000);
    return () => { clearInterval(interval); window.removeEventListener("pointerdown", activity); window.removeEventListener("keydown", activity); };
  }, [router]);
  async function logout() {
    try {
      const current = await fetch("/api/auth/session", { cache: "no-store" });
      if (current.status === 401) { router.replace("/signin?status=signedout"); return; }
      if (!current.ok) throw Error();
      const response = await fetch("/api/auth/logout", { method: "POST", headers: { "X-CSRF-Token": (await current.json()).csrfToken || csrf } });
      if (!response.ok) throw Error();
      router.replace("/signin?status=signedout"); router.refresh();
    } catch { setError("Could not sign out. Please retry."); }
  }
  return <div className="identity">{session.user.email || session.user.name}<button className="text-button" onClick={logout}>Sign out</button>{error && <p role="alert">{error}</p>}</div>;
}
export function ProfileForm({ session }: { session: Session }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const router = useRouter();
  return <form className="form" onSubmit={async event => {
    event.preventDefault(); setBusy(true); setError("");
    const fields = new FormData(event.currentTarget);
    try {
      const current = await fetch("/api/auth/session", { cache: "no-store" });
      if (current.status === 401) { router.replace("/signin?error=expired"); return; }
      if (!current.ok) throw Error("Account service unavailable. Please retry.");
      const response = await fetch("/api/me/profile", { method: "PATCH", headers: { "Content-Type": "application/json", "X-CSRF-Token": (await current.json()).csrfToken }, body: JSON.stringify({ name: fields.get("name"), job_title: fields.get("job_title") }) });
      if (response.status === 401) { router.replace("/signin?error=expired"); return; }
      if (!response.ok) throw Error("Could not save your profile. Please retry.");
      router.push("/workspaces"); router.refresh();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not connect. Please retry."); }
    finally { setBusy(false); }
  }}><label>Full name<input name="name" autoComplete="name" required maxLength={100} defaultValue={session.user.name}/></label>{session.user.email && <label>Account email<input value={session.user.email} readOnly/><small>Provided by your sign-in account</small></label>}<label>Job title (optional)<input name="job_title" autoComplete="organization-title" maxLength={100} placeholder="e.g. AI Engineer"/></label>{error && <div className="notice" role="alert">{error}</div>}<button className="primary" disabled={busy}>{busy ? "Saving…" : "Continue to workspaces"}</button><p className="access-note">Your workspace permissions are assigned by an administrator.</p></form>;
}
