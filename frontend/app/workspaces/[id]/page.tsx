import { roleLabel } from "../../../components/roles";
import Link from "next/link";
import { serverApi } from "../../../components/server-session";
import { WorkspaceInfo } from "../../../components/api";
export default async function Overview({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  await serverApi(`/api/workspaces/${encodeURIComponent(id)}/access`);
  const w = await serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`);
  return <><header className="page-heading"><div><p className="eyebrow">Workspace overview</p><h1>{w.name}</h1><p className="subtitle">{w.description || "Your project’s shared workspace."}</p></div><span className="role-badge">{roleLabel(w.role || "")}</span></header><div className="overview-grid"><section className="panel"><h2>Workspace ready</h2><p>Your membership is active. This workspace keeps its project access and administration separate.</p><div className="notice" role="status"><strong>Access verified</strong>Agent creation and execution will be added in subsequent features.</div></section><section className="panel"><h2>Your access</h2><dl><dt>Role</dt><dd>{roleLabel(w.role || "")}</dd><dt>Administrative access</dt><dd>{w.canManage ? "Workspace settings and membership" : "Workspace access only"}</dd></dl>{w.canManage && <div className="button-row"><Link className="secondary" href={`/workspaces/${id}/settings`}>Workspace settings</Link><Link className="secondary" href={`/workspaces/${id}/members`}>Members &amp; roles</Link></div>}</section></div></>;
}
