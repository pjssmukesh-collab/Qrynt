import type {
  AuthTokenResponse,
  PublicRegisterRole,
  User,
  UserListResponse,
  UserRole,
} from "../types/auth";
import { apiRequest, setStoredToken } from "./apiClient";

export async function loginUser(
  email: string,
  password: string,
): Promise<AuthTokenResponse> {
  const { data } = await apiRequest<AuthTokenResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
  setStoredToken(data.access_token);
  return data;
}

export async function registerUser(
  email: string,
  password: string,
  role: PublicRegisterRole,
): Promise<AuthTokenResponse> {
  const { data } = await apiRequest<AuthTokenResponse>("/auth/register", {
    method: "POST",
    body: JSON.stringify({ email, password, role }),
  });
  setStoredToken(data.access_token);
  return data;
}

export async function fetchCurrentUser(): Promise<User> {
  const { data } = await apiRequest<User>("/auth/me");
  return data;
}

export function logoutUser(): void {
  setStoredToken(null);
}

export async function fetchUsers(): Promise<UserListResponse> {
  const { data } = await apiRequest<UserListResponse>("/auth/users");
  return data;
}

export async function updateUserByAdmin(
  userId: string,
  payload: { role?: UserRole; is_active?: boolean },
): Promise<User> {
  const { data } = await apiRequest<User>(`/auth/users/${userId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
  return data;
}
