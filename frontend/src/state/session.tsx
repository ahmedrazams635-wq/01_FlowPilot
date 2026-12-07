import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createApi, type Api } from "../api/client.ts";
import type { Me } from "../api/types.ts";

const KEY = "flowpilot.token";
const read = () => { try { return sessionStorage.getItem(KEY); } catch { return null; } };
const write = (token: string | null) => {
  try { if (token) sessionStorage.setItem(KEY, token); else sessionStorage.removeItem(KEY); } catch { /* memory only */ }
};

export const API_URL: string = import.meta.env?.VITE_API_URL ?? "http://localhost:8000/api/v1";

export interface Session {
  api: Api;
  user: Me | null;
  restoring: boolean;
  notice: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  can: (permission: string) => boolean;
  /** Show a one-time webhook signing secret (survives page changes). */
  reveal: (secret: { workflow: string; value: string } | null) => void;
  revealed: { workflow: string; value: string } | null;
}

export const SessionContext = createContext<Session | null>(null);
export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("SessionContext is missing");
  return session;
}

export function SessionProvider({ children }: { children: ReactNode }) {
  const token = useRef<string | null>(read());
  const [user, setUser] = useState<Me | null>(null);
  const [restoring, setRestoring] = useState(Boolean(token.current));
  const [notice, setNotice] = useState<string | null>(null);
  const [revealed, reveal] = useState<{ workflow: string; value: string } | null>(null);

  const clear = useCallback((message: string | null) => {
    token.current = null;
    write(null);
    setUser(null);
    reveal(null);
    setNotice(message);
  }, []);

  const api = useMemo(
    () => createApi({ baseUrl: API_URL, getToken: () => token.current, onUnauthorized: () => clear("Your session ended. Sign in again.") }),
    [clear],
  );

  useEffect(() => {
    if (!token.current) return;
    api.me().then(setUser).catch((error: Error) => setNotice(error.message)).finally(() => setRestoring(false));
  }, [api]);

  const session: Session = {
    api, user, restoring, notice, revealed, reveal,
    async login(email, password) {
      const result = await api.login(email, password);
      token.current = result.access_token;
      write(result.access_token);
      setUser(await api.me());
      setNotice(null);
    },
    logout: () => clear(null),
    can: (permission) => user?.permissions.includes(permission) ?? false,
  };
  return <SessionContext.Provider value={session}>{children}</SessionContext.Provider>;
}
