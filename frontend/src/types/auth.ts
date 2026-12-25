export type UserRole = "admin" | "analyst" | "viewer";
export type PublicRegisterRole = "analyst" | "viewer";

export interface User {
  id: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface UserListResponse {
  items: User[];
  total: number;
}
