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
  /**
   * UI-only permission check used to hide navigation and actions.
   * Returns true while permissions are still unknown; services always enforce
   * permissions server-side.
   */
  can: (permission?: string) => boolean;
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
      return () => {
        active = false;
      };
    }

    validateSession()
      .then((session) => {
        if (!active) return;
        const validatedUser: AuthUser = {
          id: session.id,
          email: session.email,
          full_name: session.full_name,
          company_id: session.company_id,
          roles: session.roles ?? [],
          permissions: session.permissions ?? [],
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

    return () => {
      active = false;
    };
  }, []);

  const signIn = useCallback(async (credentials: LoginCredentials) => {
    const response = await loginRequest(credentials);
    storeSession(response.token, response.user);
    setUser(response.user);
    setStatus("authenticated");
    // Load roles and permissions for navigation; failure keeps the basic session.
    try {
      const session = await validateSession();
      const fullUser: AuthUser = {
        ...response.user,
        roles: session.roles ?? [],
        permissions: session.permissions ?? [],
      };
      storeSession(response.token, fullUser);
      setUser(fullUser);
    } catch {
      /* Navigation falls back to showing every section. */
    }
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

  const can = useCallback(
    (permission?: string) => !permission || !user?.permissions || user.permissions.includes(permission),
    [user],
  );

  const value = useMemo(() => ({ user, status, signIn, signOut, can }), [user, status, signIn, signOut, can]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}
