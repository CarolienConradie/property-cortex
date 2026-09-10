import { useAuthStore } from "@/stores/useAuthStore";
import type {
  User,
  TokenResponse,
  ApiKey,
  ApiKeyCreated,
  LoginRequest,
  RegisterRequest,
} from "@/types/auth";

const BASE_URL = window.location.origin;

class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function refreshAccessToken(): Promise<TokenResponse | null> {
  const refreshToken = useAuthStore.getState().refreshToken;
  if (!refreshToken) return null;

  try {
    const res = await fetch(`${BASE_URL}/api/v1/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) {
      useAuthStore.getState().logout();
      return null;
    }
    const tokens: TokenResponse = await res.json();
    useAuthStore.getState().setTokens(tokens);
    return tokens;
  } catch {
    useAuthStore.getState().logout();
    return null;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const accessToken = useAuthStore.getState().accessToken;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };

  if (accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }

  let res = await fetch(`${BASE_URL}${path}`, { ...options, headers });

  if (res.status === 401 && accessToken) {
    const tokens = await refreshAccessToken();
    if (tokens) {
      headers["Authorization"] = `Bearer ${tokens.access_token}`;
      res = await fetch(`${BASE_URL}${path}`, { ...options, headers });
    }
  }

  if (!res.ok) {
    const body = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(body.detail || res.statusText, res.status);
  }

  if (res.status === 204) return undefined as T;
  return res.json();
}

export const auth = {
  register: (data: RegisterRequest) =>
    apiRequest<TokenResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  login: (data: LoginRequest) =>
    apiRequest<TokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  refresh: () =>
    apiRequest<TokenResponse>("/api/v1/auth/refresh", {
      method: "POST",
      body: JSON.stringify({ refresh_token: useAuthStore.getState().refreshToken }),
    }),
  // The refresh token has to travel with the request: without it the server
  // cannot identify which session to revoke.
  logout: () =>
    apiRequest<void>("/api/v1/auth/logout", {
      method: "POST",
      body: JSON.stringify({
        refresh_token: useAuthStore.getState().refreshToken,
      }),
    }),
  me: () => apiRequest<User>("/api/v1/auth/me"),
  changePassword: (currentPassword: string, newPassword: string) =>
    apiRequest<void>("/api/v1/auth/me/password", {
      method: "PUT",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
  listApiKeys: () =>
    apiRequest<ApiKey[]>("/api/v1/auth/api-keys"),
  createApiKey: (name: string, scopes: string[] = []) =>
    apiRequest<ApiKeyCreated>("/api/v1/auth/api-keys", {
      method: "POST",
      body: JSON.stringify({ name, scopes }),
    }),
  deleteApiKey: (keyId: string) =>
    apiRequest<void>(`/api/v1/auth/api-keys/${keyId}`, {
      method: "DELETE",
    }),
};
