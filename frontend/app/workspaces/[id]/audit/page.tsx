import { redirect } from "next/navigation";
import { serverApi } from "../../../../components/server-session";
import { WorkspaceInfo } from "../../../../components/api";
import AuditViewer from "../../../../components/AuditViewer";
export default async function AuditPage({params}:{params:Promise<{id:string}>}) {
  const {id} = await params;
  const workspace = await serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`);
  if (!workspace.canViewAudit) redirect("/access-denied");
  return <><header className="page-heading"><div><p className="eyebrow">Workspace administration</p><h1>Audit history</h1><p className="subtitle">Review who changed access, invitations and workspace settings.</p></div><span className="role-badge">Read-only evidence</span></header><AuditViewer workspaceId={id}/></>;
}
