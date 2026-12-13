import Link from "next/link";
import Shell from "../../../components/Shell";
import { AccountIdentity } from "../../../components/Account";
import { requireSession, serverApi } from "../../../components/server-session";
import { WorkspaceInfo } from "../../../components/api";
export default async function ManageWorkspaces() {
  const session = await requireSession();
  const data = await serverApi<{ workspaces: WorkspaceInfo[] }>("/api/admin/workspaces");
  return <Shell identity={<AccountIdentity session={session}/>}><p className="eyebrow">Platform administrator</p><h1>Manage workspaces</h1><p className="subtitle">Manage project boundaries and administrative access.</p><div className="button-row workspace-actions"><Link className="primary" href="/workspaces/new">Create workspace</Link><Link href="/workspaces">My workspaces</Link></div><div className="workspace-list">{data.workspaces.length === 0 && <div className="empty">No workspaces have been created yet.</div>}{data.workspaces.map(w => <article className="workspace" key={w.id}><h2>{w.name}</h2><p>{w.description || "No description"}</p><Link href={`/workspaces/${w.id}/settings`}>Workspace settings</Link></article>)}</div></Shell>;
}
