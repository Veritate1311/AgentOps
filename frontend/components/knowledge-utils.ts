import type { IngestionStatus } from "./knowledge-types";

export const knowledgePath = (workspaceId: string, sourceId?: string) =>
  `/api/workspaces/${encodeURIComponent(workspaceId)}/knowledge/sources${sourceId ? `/${encodeURIComponent(sourceId)}` : ""}`;
export const knowledgeHref = (workspaceId: string, sourceId?: string) =>
  `/workspaces/${encodeURIComponent(workspaceId)}/knowledge${sourceId ? `/${encodeURIComponent(sourceId)}` : ""}`;

export const statusLabel = (status: IngestionStatus) => ({ processing: "Processing", succeeded: "Indexed", failed: "Failed" }[status]);
export function ingestionError(code: string | null) {
  switch (code) {
    case "interrupted": return "Processing was interrupted. You can submit a new reindex attempt.";
    case "access_changed": return "Access changed during processing. Review source permissions before trying again.";
    case "processing_failed": return "Text processing failed. The previous successful revision remains available, if one exists.";
    default: return code ? "Ingestion failed. Review the document and try again." : "";
  }
}
export const displayDate = (value: string | null) => value ? new Date(value).toLocaleString() : "Not finished";
export const formatBytes = (bytes: number) => `${(bytes / 1024).toFixed(1)} KiB`;

export function validateKnowledgeFile(file: Pick<File, "name" | "size">) {
  if (!/\.(txt|md)$/i.test(file.name) || file.name.startsWith(".") || file.name.length > 180 || /[/\\\x00-\x1f\x7f]/.test(file.name)) {
    throw new Error("Choose a .txt or .md file with a plain filename of at most 180 characters.");
  }
  if (file.size < 1 || file.size > 256 * 1024) throw new Error("Choose a nonempty file up to 256 KiB.");
}

export async function encodeKnowledgeFile(file: File) {
  validateKnowledgeFile(file);
  const bytes = new Uint8Array(await file.arrayBuffer());
  if (bytes.byteLength < 1 || bytes.byteLength > 256 * 1024) throw new Error("Choose a nonempty file up to 256 KiB.");
  let text: string;
  try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes); }
  catch { throw new Error("Save the document as UTF-8 text before uploading."); }
  if (!text.trim() || /[\x00-\x08\x0b\x0c\x0e-\x1f]/.test(text)) throw new Error("The document must contain readable text without unsupported control characters.");
  let binary = "";
  for (let offset = 0; offset < bytes.length; offset += 8192) {
    binary += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  }
  return btoa(binary);
}
