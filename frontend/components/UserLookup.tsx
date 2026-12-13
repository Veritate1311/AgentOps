"use client";
import { useState } from "react";
import { api } from "./api";
export type Account = { id: string; name: string; email: string | null; providers: string[] };
export default function UserLookup({ endpoint, onSelect, selected }: { endpoint: string; onSelect: (u: Account) => void; selected: Account | null }) {
  const [email, setEmail] = useState("");
  const [results, setResults] = useState<Account[] | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function search() {
    setBusy(true); setError("");
    try { setResults((await api<{ users: Account[] }>(`${endpoint}?email=${encodeURIComponent(email.trim())}`)).users); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not search accounts"); }
    finally { setBusy(false); }
  }
  return <div className="account-lookup"><label>Registered user email<input type="email" value={email} placeholder="colleague@company.com" onChange={e => { setEmail(e.target.value); setResults(null); }} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); if (email.includes("@")) void search(); } }}/></label><button type="button" className="secondary" disabled={busy || !email.includes("@")} onClick={search}>{busy ? "Searching…" : "Find account"}</button><small>The person must first sign in and complete their profile. Search uses the exact email address.</small>{error && <p className="notice" role="alert">{error}</p>}{results?.length === 0 && <p className="notice" role="status">No eligible account found. Ask the person to sign in and complete their profile, then check the exact address.</p>}<div className="lookup-results">{results?.map(u => <button type="button" className={`account-choice ${selected?.id === u.id ? "chosen" : ""}`} key={u.id} onClick={() => onSelect(u)}><strong>{u.name || "Registered user"}</strong><span>{u.email} · {u.providers.join(", ") || "Registered account"}</span><small>Account ID: {u.id}</small></button>)}</div>{selected && <div className="selected-account" role="status"><strong>Selected: {selected.name}</strong><span>{selected.email}</span><small>Account ID: {selected.id}</small></div>}</div>;
}
