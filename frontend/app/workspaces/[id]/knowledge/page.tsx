import { redirect } from "next/navigation";
import KnowledgeCatalog from "../../../../components/KnowledgeCatalog";
import { serverApi } from "../../../../components/server-session";
import type { WorkspaceInfo } from "../../../../components/api";

export default async function KnowledgePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const workspace = await serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`);
  if (!workspace.canEnter) redirect("/access-denied");
  return <KnowledgeCatalog key={id} workspaceId={id} canManage={workspace.role === "Workspace admin"}/>;
}
