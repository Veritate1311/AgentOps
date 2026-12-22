import GovernanceQueue from "../../../../components/GovernanceQueue";
export default async function GovernancePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <GovernanceQueue key={id} workspaceId={id}/>;
}
