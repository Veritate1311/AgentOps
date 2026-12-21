"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AccountIdentity } from "./Account";
import { Mark } from "./Shell";
import { WorkspaceInfo } from "./api";
import { productModules } from "./product-modules";
type Session = { user: { name: string; email: string | null; onboarded: boolean }; csrfToken: string };
export default function WorkspaceShell({ children, workspace, session, platformAdmin, available }: { children: React.ReactNode; workspace: WorkspaceInfo; session: Session; platformAdmin: boolean; available: { id: string; name: string }[] }) {
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  const [menu, setMenu] = useState(false);
  const [nav, setNav] = useState(false);
  const path = usePathname();
  const router = useRouter();
  const base = `/workspaces/${workspace.id}`;
  const selectedModule = (slug:string) => path === `${base}/${slug}` || path.startsWith(`${base}/${slug}/`);
  return <div className={`product-shell ${nav ? "nav-open" : ""}`}><aside className="product-sidebar"><button className="secondary nav-close" disabled={!ready} onClick={() => setNav(false)}>Close navigation</button><Link href="/workspaces" className="brand"><Mark/>AgentOps</Link><div className="sidebar-context"><label className="workspace-switcher">Workspace<select aria-label="Workspace" disabled={!ready} value={available.some(w => w.id === workspace.id) ? workspace.id : ""} onChange={e => router.push(`/workspaces/${e.target.value}`)}>{!available.some(w => w.id === workspace.id) && <option value="">Administrative view</option>}{available.map(w => <option key={w.id} value={w.id}>{w.name}</option>)}</select></label></div><nav aria-label="Workspace navigation">{workspace.canEnter && <Link className={path === base ? "selected" : ""} href={base}>Dashboard</Link>}{workspace.canEnter && <Link className={path.startsWith(`${base}/agents`) ? "selected" : ""} href={`${base}/agents`}>Agents &amp; Registry</Link>}{workspace.canEnter && productModules.map(module => <Link key={module.slug} className={`module-nav-link ${selectedModule(module.slug) ? "selected" : ""}`} aria-current={selectedModule(module.slug) ? "page" : undefined} href={`${base}/${module.slug}`}><span>{module.label}</span><small className={`module-status ${module.status === "Next" ? "next" : ""}`}>{module.status}</small></Link>)}<Link href="/workspaces">Switch workspace</Link></nav><div className="profile-area">{menu && <nav className="account-menu" aria-label="Account options">{workspace.canManage && <><Link href={`${base}/settings`}>Workspace settings</Link><Link href={`${base}/members`}>Members &amp; roles</Link></>}{platformAdmin && <Link href="/workspaces/manage">Manage workspaces</Link>}<Link href="/workspaces">My workspaces</Link></nav>}<button className="profile-toggle" disabled={!ready} aria-label="Account menu" aria-expanded={menu} onClick={() => setMenu(!menu)}><span className="avatar" aria-hidden="true">{session.user.name.charAt(0).toUpperCase() || "U"}</span><span><strong>{session.user.name}</strong><small>{workspace.role === "Workspace admin" ? "Admin" : workspace.role || "Platform administrator"}</small></span><span aria-hidden="true">···</span></button></div></aside><section className="product-body"><header className="product-topbar"><button className="secondary nav-toggle" disabled={!ready} aria-label="Toggle navigation" aria-expanded={nav} onClick={() => setNav(!nav)}>☰</button><AccountIdentity session={session}/></header><main className="workspace-main" id="main"><div className="breadcrumb"><Link href="/workspaces">Workspaces</Link><span>/</span><span>{workspace.name}</span></div>{children}</main></section></div>;
}
