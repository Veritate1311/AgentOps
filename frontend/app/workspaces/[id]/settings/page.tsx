import Link from "next/link";
import { redirect } from "next/navigation";
import { serverApi } from "../../../../components/server-session";
import { WorkspaceInfo } from "../../../../components/api";
import WorkspaceForm from "../../../../components/WorkspaceForm";
export default async function Settings({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const w = await serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`);
  if (!w.canManage) redirect("/access-denied");
  return <><header className="page-heading"><div><p className="eyebrow">Workspace administration</p><h1>Workspace settings</h1><p className="subtitle">Update the name and description for {w.name}.</p></div><Link className="secondary" href={`/workspaces/${id}/members`}>Members &amp; roles</Link></header><section className="panel narrow-panel"><WorkspaceForm existing={w}/></section></>;
}
