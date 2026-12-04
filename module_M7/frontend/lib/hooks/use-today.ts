"use client";

import { useSyncExternalStore } from "react";

const subscribe = () => () => {};

/**
 * Date du jour (AAAA-MM-JJ) côté navigateur, `null` pendant le rendu serveur.
 * Évite d’appeler `new Date()` pendant le prérendu (Cache Components).
 */
export function useToday(): string | null {
  return useSyncExternalStore(
    subscribe,
    () => new Date().toISOString().slice(0, 10),
    () => null,
  );
}
