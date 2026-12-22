import GovernanceDetail from "../../../../../components/GovernanceDetail";
export default async function ApprovalPage({ params }: { params: Promise<{ id: string; approvalId: string }> }) {
  const { id, approvalId } = await params;
  return <GovernanceDetail key={`${id}/${approvalId}`} workspaceId={id} approvalId={approvalId}/>;
}
