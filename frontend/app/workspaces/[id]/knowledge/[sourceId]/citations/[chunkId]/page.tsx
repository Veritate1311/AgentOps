import KnowledgeCitation from "../../../../../../../components/KnowledgeCitation";

export default async function KnowledgeCitationPage({ params }: { params: Promise<{ id: string; sourceId: string; chunkId: string }> }) {
  const { id, sourceId, chunkId } = await params;
  return <KnowledgeCitation key={`${id}/${sourceId}/${chunkId}`} workspaceId={id} sourceId={sourceId} chunkId={chunkId}/>;
}
