import { redirect } from "next/navigation";
import WorkspaceShell from "../../../components/WorkspaceShell";
import { requireSession, serverApi } from "../../../components/server-session";
import { Permissions, WorkspaceInfo } from "../../../components/api";
export default async function Layout({ children, params }: { children: React.ReactNode; params: Promise<{ id: string }> }) {
  const { id } = await params;
  const session = await requireSession();
  if (!session.user.onboarded) redirect("/onboarding");
  const [workspace, permissions, data] = await Promise.all([
    serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`), serverApi<Permissions>("/api/me/permissions"),
    serverApi<{ workspaces: { id: string; name: string; status: string }[] }>("/api/me/workspaces"),
  ]);
  return <WorkspaceShell workspace={workspace} session={session} platformAdmin={permissions.platformAdmin} available={data.workspaces.filter(w => w.status === "active")}>{children}</WorkspaceShell>;
}
