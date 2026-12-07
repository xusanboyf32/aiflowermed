/**
 * Backend bilan gaplashadigan YAGONA joy. Hamma so'rov shu orqali o'tadi.
 *
 * Xavfsizlik qarorlari:
 *  - Access token faqat XOTIRADA (o'zgaruvchida). localStorage'da emas: XSS bo'lsa ham u yerdan
 *    o'g'irlab, keyin ishlatib bo'lmaydi. Sahifa yangilansa — refresh cookie orqali yangisi olinadi.
 *  - Refresh token — httpOnly cookie'da: JavaScript uni umuman ko'rmaydi (backend shunday beradi).
 *  - 401 → bitta marta refresh → so'rov qayta yuboriladi. Bir vaqtda 5 ta so'rov 401 olsa ham
 *    refresh BIR MARTA bo'ladi (single-flight): aks holda token aylanishi (rotation) "qayta ishlatish"
 *    deb tushunilib, butun sessiya bekor qilinardi.
 */

import type { TokenResponse, User } from "./types";

export const API_BASE = "/api/v1";
const REFRESH_EARLY_SECONDS = 60; // muddati tugashidan 1 daqiqa oldin yangilaymiz

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly retryAfter: number | null;
  readonly details: unknown;

  constructor(status: number, code: string, message: string, retryAfter: number | null = null, details?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
    this.details = details;
  }
}

const NETWORK_MESSAGE = "Serverga ulanib bo'lmadi. Internetni tekshirib, qayta urinib ko'ring.";
const SESSION_MESSAGE = "Sessiya tugadi. Qayta kiring.";
const UNKNOWN_MESSAGE = "Kutilmagan xatolik. Birozdan keyin qayta urinib ko'ring.";

// ───────────────────────── token (faqat xotirada) ─────────────────────────

type SessionListener = (user: User | null) => void;

let accessToken: string | null = null;
let refreshTimer: ReturnType<typeof setTimeout> | undefined;
let refreshing: Promise<string | null> | null = null;
const listeners = new Set<SessionListener>();

/** Sessiya o'zgarsa (yangilandi / tugadi) — AuthProvider xabardor bo'ladi. */
export function onSessionChange(listener: SessionListener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function notify(user: User | null) {
  listeners.forEach((l) => l(user));
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function setSession(data: TokenResponse): void {
  accessToken = data.access_token;
  clearTimeout(refreshTimer);
  const delay = Math.max(data.expires_in - REFRESH_EARLY_SECONDS, 10) * 1000;
  refreshTimer = setTimeout(() => void refreshAccessToken(), delay);
}

export function clearSession(): void {
  accessToken = null;
  clearTimeout(refreshTimer);
}

/** Refresh cookie bilan yangi access token. Bir vaqtda faqat BITTA so'rov (single-flight). */
export function refreshAccessToken(): Promise<string | null> {
  refreshing ??= (async () => {
    try {
      const res = await fetch(`${API_BASE}/auth/refresh`, { method: "POST", credentials: "same-origin" });
      if (!res.ok) {
        clearSession();
        notify(null);
        return null;
      }
      const data = (await res.json()) as TokenResponse;
      setSession(data);
      notify(data.user);
      return data.access_token;
    } catch {
      return null; // tarmoq xatosi — sessiyani o'chirmaymiz, keyingi urinishda qayta tekshiriladi
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

// ───────────────────────── so'rovlar ─────────────────────────

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  json?: unknown;
  form?: FormData;
  auth?: boolean; // false — login/register kabi tokensiz so'rovlar
  signal?: AbortSignal;
}

async function toApiError(res: Response): Promise<ApiError> {
  const retry = Number(res.headers.get("Retry-After"));
  const retryAfter = Number.isFinite(retry) && retry > 0 ? retry : null;
  try {
    const body = (await res.json()) as { code?: string; message?: string; images?: unknown };
    return new ApiError(res.status, body.code ?? "error", body.message ?? UNKNOWN_MESSAGE, retryAfter, body.images);
  } catch {
    return new ApiError(res.status, "error", UNKNOWN_MESSAGE, retryAfter);
  }
}

/** Xom Response (SSE oqimi uchun ham). Auth va 401 → refresh → qayta urinish shu yerda. */
export async function apiFetch(path: string, options: RequestOptions = {}): Promise<Response> {
  const { method = "GET", json, form, auth = true, signal } = options;

  const send = (token: string | null) => {
    const headers: Record<string, string> = {};
    if (json !== undefined) headers["Content-Type"] = "application/json";
    if (auth && token) headers.Authorization = `Bearer ${token}`;
    return fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: form ?? (json !== undefined ? JSON.stringify(json) : undefined),
      credentials: "same-origin",
      signal,
    });
  };

  let res: Response;
  try {
    res = await send(accessToken);
    if (res.status === 401 && auth) {
      const token = await refreshAccessToken();
      if (!token) throw new ApiError(401, "session_expired", SESSION_MESSAGE);
      res = await send(token);
    }
  } catch (e) {
    if (e instanceof ApiError || (e instanceof DOMException && e.name === "AbortError")) throw e;
    throw new ApiError(0, "network", NETWORK_MESSAGE);
  }
  if (!res.ok) throw await toApiError(res);
  return res;
}

/** JSON so'rov. 204 bo'lsa — undefined. */
export async function api<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const res = await apiFetch(path, options);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
