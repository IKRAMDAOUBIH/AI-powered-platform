"use client";

import { useCallback, useEffect, useReducer, useRef } from "react";
import { ApiError } from "@/lib/api";

interface State<T> {
  key: string;
  data: T | null;
  error: ApiError | null;
}

type Action<T> =
  | { type: "success"; key: string; data: T }
  | { type: "failure"; key: string; error: ApiError };

function reducer<T>(state: State<T>, action: Action<T>): State<T> {
  if (action.type === "success") return { key: action.key, data: action.data, error: null };
  // En cas d’erreur on garde les dernières données affichées (pas de flash d’écran vide).
  return { key: action.key, data: state.data, error: action.error };
}

export interface QueryResult<T> {
  data: T | null;
  error: ApiError | null;
  /** `true` tant que la requête correspondant aux paramètres courants n’a pas abouti. */
  loading: boolean;
  reload: () => void;
}

/**
 * Charge des données via `fetcher` à chaque changement de `deps` (sérialisées en clé).
 * - Annule la requête précédente (AbortController) ; une réponse obsolète est ignorée.
 * - `reload()` relance la requête courante (après une création, suppression…).
 */
export function useApiQuery<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  deps: readonly unknown[],
  options: { enabled?: boolean } = {},
): QueryResult<T> {
  const { enabled = true } = options;
  const [version, bump] = useReducer((value: number) => value + 1, 0);
  const [state, dispatch] = useReducer(reducer<T>, { key: "", data: null, error: null });

  const fetcherRef = useRef(fetcher);
  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  const key = `${version}:${JSON.stringify(deps)}`;

  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    fetcherRef
      .current(controller.signal)
      .then((data) => dispatch({ type: "success", key, data }))
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        dispatch({
          type: "failure",
          key,
          error: error instanceof ApiError ? error : new ApiError("Une erreur inattendue est survenue.", 0),
        });
      });
    return () => controller.abort();
  }, [key, enabled]);

  const reload = useCallback(() => bump(), []);

  return {
    data: state.data,
    error: state.key === key ? state.error : null,
    loading: enabled && state.key !== key,
    reload,
  };
}
