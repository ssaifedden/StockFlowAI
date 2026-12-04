import api from "../../lib/api";
import type { LoginCredentials, LoginResponse, SessionResponse } from "./types";

export async function loginRequest(credentials: LoginCredentials): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>("/auth/login/", credentials);
  return data;
}

export async function validateSession(): Promise<SessionResponse> {
  const { data } = await api.get<ProtectedResponse>("/auth/me/");
  return data;
}

export async function logoutRequest(): Promise<void> {
  await api.post("/auth/logout/");
}
