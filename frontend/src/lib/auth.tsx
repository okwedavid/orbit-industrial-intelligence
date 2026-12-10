"use client";

import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, clearSession, getToken, setOrg, setSession } from "./api";

export type OrgRef = { id: string; name: string; role: string; is_demo: boolean };
export type Me = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  organisation_id: string;
  organisations: OrgRef[];
};

type AuthCtx = {
  me: Me | null;
  loading: boolean;
  /**
   * True only when a session is established and it is safe to call the API.
   *
   * `loading` alone is not enough: pages that fetch on mount ran their effects
   * while the token was still being restored from storage, sent requests with
   * no Authorization header, got 401 "Not authenticated", and rendered an error
   * box on a screen the user was in fact entitled to see. Every data page
   * should gate its first fetch on this flag.
   */
  ready: boolean;
  activeOrg: OrgRef | null;
  login: (email: string, password: string) => Promise<void>;
  register: (p: { email: string; password: string; full_name: string; organisation_name: string; industry?: string }) => Promise<void>;
  logout: () => Promise<void>;
  switchOrg: (orgId: string) => void;
  refresh: () => Promise<void>;
};

const Ctx = createContext<AuthCtx | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const router = useRouter();

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setMe(null);
      setLoading(false);
      return;
    }
    try {
      const data = await api<Me>("/auth/me");
      setMe(data);
    } catch {
      setMe(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const applySession = (res: any) => {
    setSession(res.access_token, res.active_organisation_id);
    setMe({
      id: res.user.id,
      email: res.user.email,
      full_name: res.user.full_name,
      role: res.organisations.find((o: OrgRef) => o.id === res.active_organisation_id)?.role ?? "",
      organisation_id: res.active_organisation_id,
      organisations: res.organisations,
    });
  };

  const login = async (email: string, password: string) => {
    const res = await api<any>("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
    applySession(res);
  };

  const register = async (p: { email: string; password: string; full_name: string; organisation_name: string; industry?: string }) => {
    const res = await api<any>("/auth/register", { method: "POST", body: JSON.stringify(p) });
    applySession(res);
  };

  const logout = async () => {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch {
      /* ignore */
    }
    clearSession();
    setMe(null);
    router.push("/login");
  };

  const switchOrg = (orgId: string) => {
    // Use the safe helper: a bare localStorage write throws inside sandboxed
    // frames, where the session lives in memory instead.
    setOrg(orgId);
    window.location.reload();
  };

  const activeOrg = useMemo(
    () => me?.organisations.find((o) => o.id === me.organisation_id) ?? me?.organisations[0] ?? null,
    [me],
  );

  return (
    <Ctx.Provider
      value={{
        me,
        loading,
        ready: !loading && me !== null,
        activeOrg,
        login,
        register,
        logout,
        switchOrg,
        refresh,
      }}
    >
      {children}
    </Ctx.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
