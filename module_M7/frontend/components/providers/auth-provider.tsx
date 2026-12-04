"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { ApiError, UNAUTHORIZED_EVENT, api } from "@/lib/api";
import type { LoginPayload, RegisterPayload, UserProfile } from "@/types/api";
import { useToast } from "./toast-provider";

/** `unavailable` : le Backend ne répond pas, la session ne peut être ni confirmée ni infirmée. */
export type AuthStatus = "loading" | "authenticated" | "unauthenticated" | "unavailable";

interface AuthState {
  status: AuthStatus;
  user: UserProfile | null;
}

interface AuthContextValue extends AuthState {
  login: (payload: LoginPayload) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => Promise<void>;
  /** Met à jour le nom affiché (PATCH /auth/me). */
  updateProfile: (fullName: string) => Promise<void>;
  /** Relance la vérification de session (après une indisponibilité du Backend). */
  retry: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

/**
 * Session pilotée par le Backend : le JWT vit dans un cookie HttpOnly (illisible côté navigateur),
 * l’identité vient de GET /auth/me. Un 401 sur n’importe quel appel déconnecte l’utilisateur.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
  const { notify } = useToast();
  const [state, setState] = useState<AuthState>({ status: "loading", user: null });

  /**
   * Interroge GET /auth/me. 401 = pas de session valide ; toute autre erreur (réseau, 5xx) =
   * Backend indisponible : on ne déconnecte PAS l’utilisateur (sinon boucle /login <-> /dashboard).
   */
  const check = useCallback(async (): Promise<AuthState> => {
    try {
      return { status: "authenticated", user: await api.me() };
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return { status: "unauthenticated", user: null };
      return { status: "unavailable", user: null };
    }
  }, []);

  // Chargement initial de la session.
  useEffect(() => {
    let cancelled = false;
    check().then((next) => {
      if (!cancelled) setState(next);
    });
    return () => {
      cancelled = true;
    };
  }, [check]);

  const retry = useCallback(() => {
    setState({ status: "loading", user: null });
    check().then(setState);
  }, [check]);

  // Session refusée par le Backend (jeton expiré, compte désactivé) pendant l’utilisation.
  useEffect(() => {
    const onUnauthorized = () => {
      setState((current) => {
        if (current.status !== "authenticated") return current;
        notify({
          tone: "warning",
          title: "Session expirée",
          description: "Reconnectez-vous pour continuer.",
        });
        return { status: "unauthenticated", user: null };
      });
    };
    window.addEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, onUnauthorized);
  }, [notify]);

  // Revalide la session quand l’onglet redevient visible (le jeton expire côté Backend).
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState !== "visible") return;
      check().then((next) => {
        // Un Backend momentanément injoignable ne doit pas déconnecter un utilisateur déjà connecté.
        if (next.status === "unavailable") return;
        setState((current) => (current.status === "authenticated" || next.status === "authenticated" ? next : current));
      });
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [check]);

  const login = useCallback(async (payload: LoginPayload) => {
    await api.login({ ...payload, email: payload.email.trim() });
    const user = await api.me();
    setState({ status: "authenticated", user });
  }, []);

  const register = useCallback(async (payload: RegisterPayload) => {
    await api.register({
      ...payload,
      full_name: payload.full_name.trim(),
      email: payload.email.trim(),
    });
    const user = await api.me();
    setState({ status: "authenticated", user });
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setState({ status: "unauthenticated", user: null });
    }
  }, []);

  const updateProfile = useCallback(async (fullName: string) => {
    const user = await api.updateMe({ full_name: fullName.trim() });
    setState({ status: "authenticated", user });
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({ ...state, login, register, logout, updateProfile, retry }),
    [state, login, register, logout, updateProfile, retry],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth doit être utilisé dans <AuthProvider>.");
  return context;
}
