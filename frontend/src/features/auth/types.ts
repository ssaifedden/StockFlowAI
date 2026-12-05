export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  company_id: number | null;
  /** Filled from GET /auth/me/. `undefined` until the session has been validated. */
  roles?: string[];
  permissions?: string[];
}

export interface LoginCredentials {
  email: string;
  password: string;
}

export interface LoginResponse {
  message: string;
  token: string;
  user: AuthUser;
}

export interface SessionResponse extends AuthUser {
  roles: string[];
  permissions: string[];
}
