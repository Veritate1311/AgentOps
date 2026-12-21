"use client";
import type { IngestionStatus } from "./knowledge-types";
import { statusLabel } from "./knowledge-utils";

export function KnowledgeError({ error, retry }: { error: Error | null; retry?: () => void }) {
  if (!error) return null;
  return <div className="notice knowledge-error" role="alert"><p>{error.message}</p>{retry && <button type="button" className="secondary" onClick={retry}>Reload</button>}</div>;
}
export function KnowledgePagination({ offset, total, busy, onChange, label, size = 25 }: {
  offset: number; total: number; busy: boolean; onChange: (offset: number) => void; label: string; size?: number;
}) {
  return <nav className="audit-pagination" aria-label={`${label} pagination`}>
    <button className="secondary" disabled={busy || offset === 0} onClick={() => onChange(Math.max(0, offset - size))}>Previous</button>
    <span>{total && offset < total ? `${offset + 1}–${Math.min(offset + size, total)} of ${total}` : `0 ${label.toLowerCase()}`}</span>
    <button className="secondary" disabled={busy || offset + size >= total} onClick={() => onChange(offset + size)}>Next</button>
  </nav>;
}
export function IngestionBadge({ status }: { status: IngestionStatus }) {
  return <span className={`knowledge-status knowledge-status-${status}`}>{statusLabel(status)}</span>;
}
