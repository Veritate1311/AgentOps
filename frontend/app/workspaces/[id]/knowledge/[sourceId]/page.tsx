import KnowledgeSourceDetail from "../../../../../components/KnowledgeSourceDetail";

export default async function KnowledgeSourcePage({ params }: { params: Promise<{ id: string; sourceId: string }> }) {
  const { id, sourceId } = await params;
  return <KnowledgeSourceDetail key={`${id}/${sourceId}`} workspaceId={id} sourceId={sourceId}/>;
}
