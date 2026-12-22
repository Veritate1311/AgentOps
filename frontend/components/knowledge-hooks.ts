"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { createKnowledgeRequestIds } from "./knowledge-utils";

export function useKnowledgeRead<T>(path: string | null) {
  const [refresh, setRefresh] = useState(0);
  const [state, setState] = useState<{ path: string | null; version: number; data: T | null; error: Error | null; loading: boolean }>({ path: null, version: -1, data: null, error: null, loading: true });
  useEffect(() => {
    let cancelled = false;
    setState({ path, version: refresh, data: null, error: null, loading: !!path });
    if (path) {
      api<T>(path).then(data => {
        if (!cancelled) setState({ path, version: refresh, data, error: null, loading: false });
      }).catch(error => {
        if (!cancelled) setState({ path, version: refresh, data: null, error: error instanceof Error ? error : new Error("Knowledge information is unavailable."), loading: false });
      });
    }
    return () => { cancelled = true; };
  }, [path, refresh]);
  const reload = useCallback(() => setRefresh(value => value + 1), []);
  return { ...state, data: state.path === path && state.version === refresh ? state.data : null, error: state.path === path && state.version === refresh ? state.error : null, loading: !!path && (state.path !== path || state.version !== refresh || state.loading), reload };
}

// Preserve a request UUID across transport failures; never save document content in browser storage.
export function useKnowledgeAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const locked = useRef(false), alive = useRef(false);
  const requests = useRef<ReturnType<typeof createKnowledgeRequestIds> | null>(null);
  if (!requests.current) requests.current = createKnowledgeRequestIds();
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  function requestId(body: unknown) { return requests.current!.forBody(body); }
  async function run<T>(action: () => Promise<T>, onSuccess: (result: T) => void) {
    if (locked.current) return;
    locked.current = true; setBusy(true); setError(null);
    try {
      const result = await action();
      if (alive.current) { requests.current!.clear(); onSuccess(result); }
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


export function useUnsavedKnowledgeChanges(dirty: boolean, message = "Discard unsaved source settings?") {
  useEffect(() => {
    if (!dirty) return;
    function leaving(event: BeforeUnloadEvent) { event.preventDefault(); event.returnValue = ""; }
    function followLink(event: MouseEvent) {
      const anchor = event.target instanceof Element ? event.target.closest("a[href]") : null;
      if (!(anchor instanceof HTMLAnchorElement) || event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey || anchor.target === "_blank" || anchor.hasAttribute("download")) return;
      if (anchor.href === window.location.href) return;
      if (!window.confirm(message)) { event.preventDefault(); event.stopImmediatePropagation(); }
    }
    window.addEventListener("beforeunload", leaving);
    document.addEventListener("click", followLink, true);
    return () => { window.removeEventListener("beforeunload", leaving); document.removeEventListener("click", followLink, true); };
  }, [dirty, message]);
}
