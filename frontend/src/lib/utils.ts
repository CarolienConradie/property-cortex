import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatCurrency(amount: number): string {
  return new Intl.NumberFormat("en-ZA", {
    style: "currency",
    currency: "ZAR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(amount);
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

import { useAuthStore } from "@/stores/useAuthStore";
import toast from "react-hot-toast";

export async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(apiUrl(path), {
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
    ...options,
  });
  if (response.status === 401) {
    const store = useAuthStore.getState();
    if (store.isAuthenticated) {
      store.logout();
      window.location.href = "/login";
      throw new Error("Session expired");
    }
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    const message = body.detail || `API Error: ${response.status} ${response.statusText}`;
    toast.error(message);
    throw new Error(message);
  }
  return response.json();
}
