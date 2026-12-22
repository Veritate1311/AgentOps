import KnowledgeDocumentDetail from "../../../../../../../components/KnowledgeDocumentDetail";

export default async function KnowledgeDocumentPage({ params }: { params: Promise<{ id: string; sourceId: string; documentId: string }> }) {
  const { id, sourceId, documentId } = await params;
  return <KnowledgeDocumentDetail key={`${id}/${sourceId}/${documentId}`} workspaceId={id} sourceId={sourceId} documentId={documentId}/>;
}
