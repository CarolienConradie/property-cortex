import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatCurrency(amount: number | null | undefined): string {
  if (amount == null) return "-";
  return `R ${Math.round(amount).toLocaleString("en-US")}`;
}

export function formatNumber(num: number): string {
  return new Intl.NumberFormat("en-ZA").format(num);
}

export function formatPercentage(value: number): string {
  return `${value >= 0 ? "+" : ""}${value.toFixed(2)}%`;
}

export function apiUrl(path: string): string {
  return `/api/v1${path}`;
}

import type { TokenResponse } from "@/types/auth";
import { useAuthStore } from "@/stores/useAuthStore";
import { HttpStatusError } from "./httpError";

export async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const accessToken = useAuthStore.getState().accessToken;
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options?.headers as Record<string, string>),
  };
  if (accessToken) {
    headers["Authorization"] = `Bearer ${accessToken}`;
  }

  const url = apiUrl(path);
  let response = await fetch(url, { ...options, headers });

  if (response.status === 401 && accessToken) {
    const refreshToken = useAuthStore.getState().refreshToken;
    if (refreshToken) {
      const refreshRes = await fetch(apiUrl("/auth/refresh"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (refreshRes.ok) {
        const tokens: TokenResponse = await refreshRes.json();
        useAuthStore.getState().setTokens(tokens);
        headers["Authorization"] = `Bearer ${tokens.access_token}`;
        response = await fetch(url, { ...options, headers });
      } else {
        useAuthStore.getState().logout();
        window.location.href = "/login";
        throw new Error("Session expired");
      }
    } else {
      useAuthStore.getState().logout();
      window.location.href = "/login";
      throw new Error("Session expired");
    }
  }

  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    const message = body.detail || `API Error: ${response.status} ${response.statusText}`;
    // No toast here: a request is retried, and a caller may report its own
    // error. Queries are announced once in lib/queryClient.ts.
    throw new HttpStatusError(message, response.status);
  }
  return response.json();
}

/**
 * The message from a thrown value, whatever was actually thrown.
 *
 * Four handlers typed their error `any` purely to reach `.message`, which is
 * the one place `any` had survived in this codebase. `unknown` is what a catch
 * clause really binds, and narrowing it here keeps that honest without every
 * call site repeating the check.
 */
export function errorMessage(error: unknown, fallback = "Something went wrong"): string {
  if (error instanceof Error && error.message) return error.message;
  if (typeof error === "string" && error) return error;
  return fallback;
}
