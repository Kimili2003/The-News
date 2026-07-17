import type { ApiErrorBody } from "@/types/common";

export class ApiError extends Error {
  status: number;
  body: ApiErrorBody | null;

  constructor(status: number, message: string, body: ApiErrorBody | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

export function buildApiUrl(path: string, params?: Record<string, string | number | undefined | null>): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = API_BASE_URL ? new URL(normalizedPath, API_BASE_URL) : new URL(normalizedPath, "http://local.next");
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") {
      url.searchParams.set(key, String(value));
    }
  }
  return API_BASE_URL ? url.toString() : `${url.pathname}${url.search}`;
}

export async function fetchJson<T>(path: string, params?: Record<string, string | number | undefined | null>): Promise<T> {
  const response = await fetch(buildApiUrl(path, params), {
    headers: { Accept: "application/json" },
    cache: "no-store"
  });
  const body = await response.json().catch(() => null);

  if (!response.ok) {
    const apiBody = body && typeof body === "object" && "error" in body ? (body as ApiErrorBody) : null;
    // Fallback: extract FastAPI's default {detail: "..."} shape when the
    // backend did not go through the structured error_body() handler.
    const detailFallback =
      body && typeof body === "object" && "detail" in body && typeof (body as { detail: unknown }).detail === "string"
        ? ((body as { detail: string }).detail)
        : null;
    const message = apiBody?.error.message ?? detailFallback ?? `Request failed with status ${response.status}`;
    throw new ApiError(response.status, message, apiBody);
  }

  return body as T;
}

export async function sendJson<T>(path: string, init: RequestInit): Promise<T>;
export async function sendJson<T>(path: string, method: "POST" | "PATCH" | "DELETE", payload?: unknown): Promise<T>;
export async function sendJson<T>(path: string, initOrMethod: RequestInit | "POST" | "PATCH" | "DELETE", payload?: unknown): Promise<T> {
  const init: RequestInit =
    typeof initOrMethod === "string"
      ? { method: initOrMethod, body: payload === undefined ? undefined : JSON.stringify(payload) }
      : initOrMethod;
  const response = await fetch(buildApiUrl(path), {
    ...init,
    headers: {
      Accept: "application/json",
      "Content-Type": "application/json",
      ...(init.headers ?? {})
    },
    cache: "no-store"
  });
  const body = await response.json().catch(() => null);

  if (!response.ok) {
    const apiBody = body && typeof body === "object" && "error" in body ? (body as ApiErrorBody) : null;
    // Fallback: extract FastAPI's default {detail: "..."} shape when the
    // backend did not go through the structured error_body() handler.
    const detailFallback =
      body && typeof body === "object" && "detail" in body && typeof (body as { detail: unknown }).detail === "string"
        ? ((body as { detail: string }).detail)
        : null;
    const message = apiBody?.error.message ?? detailFallback ?? `Request failed with status ${response.status}`;
    throw new ApiError(response.status, message, apiBody);
  }

  return body as T;
}
