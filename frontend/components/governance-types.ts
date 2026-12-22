export type ApprovalStatus = "pending" | "approved" | "rejected" | "expired" | "cancelled" | "invalidated" | "completed" | "failed";
export type Approval = {
  id: string; agentId: string; agentName: string; agentRevision: number; toolId: string; toolName: string; toolVersion: number;
  requesterId: string; isRequester: boolean; status: ApprovalStatus; revision: number; errorCode: string | null;
  createdAt: string; expiresAt: string; canReview: boolean; canResume: boolean; canCancel: boolean;
};
export type ApprovalDetail = Approval & {
  requesterName: string; arguments: Record<string, unknown>; actionFingerprint: string; policyVersion: string;
  grantRevision: number; maxArgumentBytes: number; result: Record<string, unknown> | null;
  decision: { decision: "approve" | "reject"; reason: string; reviewerId: string; reviewerName: string; decidedAt: string } | null;
};
export type ApprovalPage = { approvals: Approval[]; total: number; canRequest: boolean; canReview: boolean; policyVersion: string };
export const approvalStatuses: ApprovalStatus[] = ["pending", "approved", "rejected", "expired", "cancelled", "invalidated", "completed", "failed"];
export const approvalLabel = (status: ApprovalStatus) => ({ pending: "Awaiting review", approved: "Approved · not executed", rejected: "Rejected", expired: "Expired", cancelled: "Withdrawn", invalidated: "Context changed", completed: "Completed", failed: "Failed" }[status]);
export function approvalProof(item: Pick<ApprovalDetail, "revision" | "actionFingerprint">) {
  return { expected_revision: item.revision, action_fingerprint: item.actionFingerprint };
}
export const approvalError = (code: string | null) => code ? ({ deadline_elapsed: "The one-hour approval deadline elapsed.", requester_access_changed: "The requester’s active role or account access changed.", reviewer_access_changed: "The reviewer’s active approval authority changed.", tool_access_changed: "Tool, native-agent or grant access changed.", tool_changed: "The reviewed tool version changed.", agent_changed: "The proposed agent revision changed.", grant_changed: "The reviewed tool grant or its limits changed.", proposal_changed: "The proposal no longer matches the stored exact action.", builtin_failed: "The local built-in could not complete. Review the issue before creating a new request." }[code] || "The action is no longer eligible to resume.") : "";
