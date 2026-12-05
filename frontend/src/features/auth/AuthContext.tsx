import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { clearStoredSession, getAccessToken, getStoredUser, storeSession } from "./authStorage";
import { loginRequest, logoutRequest, validateSession } from "./authService";
import type { AuthUser, LoginCredentials } from "./types";
import { UNAUTHORIZED_EVENT } from "../../lib/api";

type AuthStatus = "checking" | "authenticated" | "unauthenticated";
interface AuthContextValue {
  user: AuthUser | null;
  status: AuthStatus;
  signIn: (credentials: LoginCredentials) => Promise<void>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [status, setStatus] = useState<AuthStatus>("checking");

  useEffect(() => {
    const handleUnauthorized = () => {
      clearStoredSession();
      setUser(null);
      setStatus("unauthenticated");
    };
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, []);

  useEffect(() => {
    let active = true;
    const token = getAccessToken();
    const storedUser = getStoredUser();

    if (!token || !storedUser) {
      clearStoredSession();
      setStatus("unauthenticated");
      return () => { active = false; };
    }

    validateSession()
      .then((session) => {
        if (!active) return;
        const validatedUser: AuthUser = {
          id: session.id,
          email: session.email,
          full_name: session.full_name,
          company_id: session.company_id,
        };
        storeSession(token, validatedUser);
        setUser(validatedUser);
        setStatus("authenticated");
      })
      .catch(() => {
        if (!active) return;
        clearStoredSession();
        setUser(null);
        setStatus("unauthenticated");
      });

    return () => { active = false; };
  }, []);

  const signIn = useCallback(async (credentials: LoginCredentials) => {
    const response = await loginRequest(credentials);
    storeSession(response.token, response.user);
    setUser(response.user);
    setStatus("authenticated");
  }, []);

  const signOut = useCallback(async () => {
    try {
      if (getAccessToken()) await logoutRequest();
    } finally {
      clearStoredSession();
      setUser(null);
      setStatus("unauthenticated");
    }
  }, []);

  const value = useMemo(() => ({ user, status, signIn, signOut }), [user, status, signIn, signOut]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
