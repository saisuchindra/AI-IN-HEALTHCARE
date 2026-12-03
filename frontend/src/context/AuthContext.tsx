"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { api, getStoredToken, setStoredToken } from "@/lib/api";
import type { AuthUser } from "@/lib/types";

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  error: string | null;
  signIn: (email: string, role: "user" | "admin", adminSecret?: string) => Promise<void>;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const bootstrapSession = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const existing = getStoredToken();
      if (existing) {
        try {
          const me = await api.getMe();
          setUser(me);
          setLoading(false);
          return;
        } catch {
          setStoredToken(null);
        }
      }
      // Auto-initialize default researcher session against Neon backend
      const resp = await api.issueToken({
        email: "researcher@neuroseize.ai",
        role: "user",
        user_id: "system-researcher",
      });
      setStoredToken(resp.access_token);
      setUser(resp.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to connect to backend.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void bootstrapSession();
  }, [bootstrapSession]);

  const signIn = useCallback(async (email: string, role: "user" | "admin", adminSecret?: string) => {
    setError(null);
    const resp = await api.issueToken({
      email,
      role,
      user_id: role === "admin" ? "admin-researcher" : "system-researcher",
      admin_secret: adminSecret,
    });
    setStoredToken(resp.access_token);
    setUser(resp.user);
  }, []);

  const signOut = useCallback(() => {
    setStoredToken(null);
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, error, signIn, signOut }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
