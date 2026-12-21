export type KnowledgeSource = {
  id: string; workspaceId: string; name: string; description: string; ownerId: string;
  enabled: boolean; revision: number; canManage: boolean; canRead: boolean; canContribute: boolean;
  retrievalMethod: string; ingestionCounts: Partial<Record<IngestionStatus, number>>;
  createdAt: string; updatedAt: string;
};
export type SourcePage = { sources: KnowledgeSource[]; total: number };
export type SourceGrant = { userId: string; access: "reader" | "contributor"; enabled: boolean; revision: number };
export type GrantPage = { grants: SourceGrant[]; total: number };
export type IngestionStatus = "processing" | "succeeded" | "failed";
export type KnowledgeRevision = {
  id: string; number: number; byteSize: number; sha256: string;
  processorVersion: string; chunkerVersion: string; createdAt: string;
};
export type Ingestion = {
  id: string; status: IngestionStatus; errorCode: string | null; documentId: string;
  revision: KnowledgeRevision; startedAt: string; finishedAt: string | null;
};
export type KnowledgeDocument = { id: string; filename: string; currentRevision: number; latestRevision: number };
export type DocumentPage = { documents: KnowledgeDocument[]; total: number };
export type DocumentDetail = KnowledgeDocument & { ingestions: Ingestion[] };
export type RevisionContent = KnowledgeRevision & {
  documentId: string; filename: string; content: string;
  chunks: { id: string; ordinal: number; startChar: number; endChar: number }[];
};
export type Citation = {
  id: string; sourceId: string; documentId: string; filename: string;
  revision: number; revisionId: string; ordinal: number; startChar: number; endChar: number;
  content: string; isCurrent: boolean;
};
export type SearchResult = {
  citationId: string; sourceId: string; documentId: string; filename: string;
  revision: number; revisionId: string; ordinal: number; startChar: number; endChar: number;
  content: string; score: number; citationUrl: string;
};
export type SearchResponse = { method: string; results: SearchResult[] };
