import { roleLabel } from "../../../components/roles";
import Link from "next/link";
import { serverApi } from "../../../components/server-session";
import { WorkspaceInfo } from "../../../components/api";
import { DashboardData, actionLabel, eventTime, resultLabel } from "../../../components/activity";
export default async function Dashboard({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [w, data] = await Promise.all([
    serverApi<WorkspaceInfo>(`/api/workspaces/${encodeURIComponent(id)}`),
    serverApi<DashboardData>(`/api/workspaces/${encodeURIComponent(id)}/dashboard`),
  ]);
  const base = `/workspaces/${id}`;
  return <><header className="page-heading"><div><p className="eyebrow">Dashboard</p><h1>{w.name}</h1><p className="subtitle">{w.description || "Your workspace at a glance."}</p></div><span className="role-badge">{roleLabel(w.role || "")}</span></header>
    <div className="dashboard-metrics" aria-label="Workspace summary">
      <article className="panel metric"><span>Active members</span><strong>{data.activeMembers}</strong>{data.canViewAudit && <Link href={`${base}/members`}>Manage members →</Link>}</article>
      <article className="panel metric"><span>Your role</span><strong className="metric-role">{roleLabel(w.role || "")}</strong><small>Access is specific to this workspace</small></article>
      {data.canViewAudit && <><article className="panel metric"><span>Pending invitations</span><strong>{data.pendingInvitations}</strong><Link href={`${base}/members`}>Review invitations →</Link></article><article className="panel metric"><span>Invitation emails needing attention</span><strong>{data.invitationsNeedingAttention}</strong><small>Failed, uncertain or restricted sends</small></article></>}
    </div>
    <div className="overview-grid dashboard-sections"><section className="panel"><div className="section-heading"><h2>{data.canViewAudit ? "Recent activity" : "Your workspace"}</h2>{data.canViewAudit && <Link href={`${base}/audit`}>View audit →</Link>}</div>
      {data.canViewAudit ? <><p className="muted small-copy">Latest workspace events from the last 7 days · times in UTC</p>{data.recentActivity.length ? <ul className="activity-feed">{data.recentActivity.map(e => <li key={e.id}><div><strong>{actionLabel(e.action)}</strong><span>{e.actorName} · {eventTime(e.createdAt)}</span></div><span className="role-badge">{resultLabel(e.result)}</span></li>)}</ul> : <div className="activity-empty"><h3>No recent activity</h3><p>Workspace and membership changes will appear here when recorded.</p></div>}</> : <p>Your workspace access is active. An admin manages membership and reviews administrative audit events.</p>}
      <div className="notice" role="status"><strong>Access verified</strong>Agent creation and execution arrive in subsequent features.</div>
    </section><section className="panel"><h2>Quick actions</h2><div className="quick-actions">{w.canManage && <><Link className="secondary" href={`${base}/members`}>Invite people & manage access →</Link><Link className="secondary" href={`${base}/settings`}>Workspace settings →</Link></>}{data.canViewAudit && <Link className="secondary" href={`${base}/audit`}>Review audit history →</Link>}<Link className="secondary" href="/workspaces">Choose another workspace →</Link></div><p className="small-copy muted">Updated {eventTime(data.asOf)} UTC. Counts reflect recorded workspace data.</p></section></div>
  </>;
}
