export interface AuthUser {
  id: number;
  email: string;
  full_name: string;
  company_id: number | null;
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

export interface ProtectedResponse {
  message: string;
  user: string;
}
