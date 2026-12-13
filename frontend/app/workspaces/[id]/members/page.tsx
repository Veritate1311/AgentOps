import Link from "next/link";
import { serverApi, requireSession } from "../../../../components/server-session";
import Members, { Member } from "../../../../components/Members";
import { Permissions } from "../../../../components/api";
export default async function MembersPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [session, data, permissions] = await Promise.all([requireSession(), serverApi<{ members: Member[] }>(`/api/workspaces/${encodeURIComponent(id)}/members`), serverApi<Permissions>("/api/me/permissions")]);
  return <><header className="page-heading"><div><p className="eyebrow">Workspace administration</p><h1>Members &amp; roles</h1><p className="subtitle">Manage who belongs to this workspace and what they can do.</p></div><Link className="secondary" href={`/workspaces/${id}/settings`}>Workspace settings</Link></header><Members workspaceId={id} initial={data.members} userId={session.user.id} platformAdmin={permissions.platformAdmin}/></>;
}
