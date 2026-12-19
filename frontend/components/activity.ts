export type AuditEvent = {
  id: string; workspaceId: string; createdAt: string; actorId: string | null; actorName: string;
  action: string; result: string; resourceId: string | null; correlationId: string | null;
  changes: Record<string, Record<string, string>>; fieldsChanged: string[]; references: Record<string, string>;
};
export type DashboardData = {workspaceId:string; activeMembers:number; pendingInvitations:number|null;
  invitationsNeedingAttention:number|null; recentActivity:AuditEvent[]; canViewAudit:boolean; asOf:string};
export const actions: Record<string,string> = {
  "workspace.create":"Workspace created", "workspace.update":"Workspace settings changed",
  "membership.add":"Member added", "membership.change":"Member access changed", "membership.lookup":"Account lookup",
  "invitation.create":"Invitation created", "invitation.revoke":"Invitation revoked",
  "invitation.accept":"Invitation accepted", "invitation.email":"Invitation email",
  "auth.workspace_access":"Workspace access", "workspace.dashboard":"Dashboard access", "audit.read":"Audit access",
  "workspace.read":"Workspace settings access", "membership.list":"Member list access", "invitation.list":"Invitation list access",
};
export const actionLabel = (action:string) => actions[action] || action;
export const resultLabel = (result:string) => ({success:"Succeeded",denied:"Denied",accepted:"Accepted by provider",failed:"Failed",unknown:"Unknown",restricted:"Restricted",last_admin_protected:"Last admin protected",rate_limited:"Rate limited",pending:"Pending"}[result] || result);
export const eventTime = (value:string) => new Intl.DateTimeFormat("en-GB", {dateStyle:"medium",timeStyle:"short",timeZone:"UTC"}).format(new Date(value));
