import api from "../../lib/api";
import type { LoginCredentials, LoginResponse, ProtectedResponse } from "./types";

export async function loginRequest(credentials: LoginCredentials): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>("/auth/login/", credentials);
  return data;
}

export async function validateSession(): Promise<ProtectedResponse> {
  const { data } = await api.get<ProtectedResponse>("/auth/protected/");
  return data;
}

export async function logoutRequest(): Promise<void> {
  await api.post("/auth/logout/");
}
