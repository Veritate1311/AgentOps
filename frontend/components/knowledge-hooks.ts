"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";

export function useKnowledgeRead<T>(path: string | null) {
  const [refresh, setRefresh] = useState(0);
  const [state, setState] = useState<{ path: string | null; data: T | null; error: Error | null; loading: boolean }>({ path: null, data: null, error: null, loading: true });
  useEffect(() => {
    let cancelled = false;
    setState({ path, data: null, error: null, loading: !!path });
    if (path) {
      api<T>(path).then(data => {
        if (!cancelled) setState({ path, data, error: null, loading: false });
      }).catch(error => {
        if (!cancelled) setState({ path, data: null, error: error instanceof Error ? error : new Error("Knowledge information is unavailable."), loading: false });
      });
    }
    return () => { cancelled = true; };
  }, [path, refresh]);
  const reload = useCallback(() => setRefresh(value => value + 1), []);
  return { ...state, data: state.path === path ? state.data : null, error: state.path === path ? state.error : null, loading: !!path && (state.path !== path || state.loading), reload };
}

// Preserve a request UUID across transport failures; never save document content in browser storage.
export function useKnowledgeAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const locked = useRef(false), alive = useRef(false);
  const request = useRef<{ body: string; id: string } | null>(null);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  function requestId(body: unknown) {
    const signature = JSON.stringify(body);
    if (request.current?.body !== signature) request.current = { body: signature, id: crypto.randomUUID() };
    return request.current.id;
  }
  async function run<T>(action: () => Promise<T>, onSuccess: (result: T) => void) {
    if (locked.current) return;
    locked.current = true; setBusy(true); setError(null);
    try {
      const result = await action();
      if (alive.current) { request.current = null; onSuccess(result); }
    } catch (error) {
      if (alive.current) setError(error instanceof Error ? error : new Error("The request could not be completed. Please retry."));
    } finally {
      locked.current = false;
      if (alive.current) setBusy(false);
    }
  }
  return { busy, error, run, requestId, clearError: () => setError(null) };
}

export const accessLost = (error: Error | null) => error instanceof ApiError && [401, 403, 404].includes(error.status);
