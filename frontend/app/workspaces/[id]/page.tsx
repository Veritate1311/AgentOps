import { roleLabel } from "../../../components/roles";
import Link from "next/link";
import { serverApi } from "../../../components/server-session";
import { WorkspaceInfo } from "../../../components/api";
import { DashboardData, eventTime } from "../../../components/activity";
export default async function Dashboard({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [w, data] = await Promise.all([
    serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`),
    serverApi<DashboardData>(`/api/workspaces/${encodeURIComponent(id)}/dashboard`),
  ]);
  const base = `/workspaces/${id}`;
  return <><header className="page-heading"><div><p className="eyebrow">Dashboard</p><h1>{w.name}</h1><p className="subtitle">{w.description || "Your workspace at a glance."}</p></div><span className="role-badge">{roleLabel(w.role || "")}</span></header>
    <div className="dashboard-metrics" aria-label="Workspace summary">
      <article className="panel metric"><span>Active members</span><strong>{data.activeMembers}</strong>{data.canManageMembers && <Link href={`${base}/members`}>Manage members →</Link>}</article>
      <article className="panel metric"><span>Your role</span><strong className="metric-role">{roleLabel(w.role || "")}</strong><small>Access is specific to this workspace</small></article>
      {data.canManageMembers && <><article className="panel metric"><span>Pending invitations</span><strong>{data.pendingInvitations}</strong><Link href={`${base}/members`}>Review invitations →</Link></article><article className="panel metric"><span>Invitation emails needing attention</span><strong>{data.invitationsNeedingAttention}</strong><small>Failed, uncertain or restricted sends</small></article></>}
    </div>
    <div className="overview-grid dashboard-sections"><section className="panel"><h2>Your workspace</h2>
      <p>{data.canManageMembers ? "Invite your team, choose their roles and manage access to this workspace." : "Your workspace membership is active. Contact your admin if you need a different role or additional access."}</p>
      <div className="notice" role="status"><strong>Access verified</strong>Your role applies to this workspace. You can switch to another workspace you belong to.</div>
    </section><section className="panel"><h2>Quick actions</h2><div className="quick-actions"><Link className="secondary" href={`${base}/agents`}>Open agent registry →</Link>{w.canManage && <><Link className="secondary" href={`${base}/members`}>Invite people & manage access →</Link><Link className="secondary" href={`${base}/settings`}>Workspace settings →</Link></>}<Link className="secondary" href="/workspaces">Choose another workspace →</Link></div><p className="small-copy muted">Updated {eventTime(data.asOf)} UTC. Counts reflect recorded workspace data.</p></section></div>
  </>;
}
