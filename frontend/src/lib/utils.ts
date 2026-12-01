import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import { COUNTRIES, DEFAULT_COUNTRY, formatMoney } from "@/stores/useCountryStore";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/**
 * Money, in the currency of the country the app is scoped to.
 *
 * This used to be a hardcoded `R ${amount}`, which survived the narrowing to
 * England and Wales: every price in the application — sale prices, model
 * estimates, prediction intervals — was rendered with a South African rand
 * sign, so the median UK sale read "R 140 000". `formatMoney` already did this
 * correctly from the country metadata, so this delegates rather than keeping a
 * second answer to what a price looks like.
 */
export function formatCurrency(amount: number | null | undefined): string {
  if (amount == null) return "-";
  return formatMoney(amount);
}

export function formatNumber(num: number): string {
  return new Intl.NumberFormat(COUNTRIES[DEFAULT_COUNTRY].locale).format(num);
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
import { DEMO } from "@/demo/flag";

export async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  // The demo build has no backend. Answer from the exported bundle instead,
  // and refuse anything that would write. Dynamically imported so that neither
  // the adapter nor DuckDB-WASM reaches the real application's bundle.
  if (DEMO) {
    const { demoFetch } = await import("@/demo/adapter");
    return demoFetch<T>(path, options);
  }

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
