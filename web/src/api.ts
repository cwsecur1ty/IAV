// Fetch helpers for the IAV API (docs/api.md).
// - The session token lives in sessionStorage["iav.token"] (per tab), never localStorage or a cookie.
// - Authenticated calls send `Authorization: Bearer <token>`; requests never carry cookies.
// - POSTs always send a JSON body with `Content-Type: application/json` (the API also checks `Origin`,
//   which the browser sets itself).
// - A 401 on an authenticated call means the token is missing, expired or revoked: forget it and let the
//   app show Sign in.

import type {
  AuthResult,
  Instance,
  LabDetail,
  LabSummary,
  ReconcileReport,
  SetupInfo,
  SystemInfo,
  Ticket,
  User,
} from "./types";

const TOKEN_KEY = "iav.token";

export function readToken(): string | null {
  try {
    return window.sessionStorage.getItem(TOKEN_KEY);
  } catch {
    return null; // storage blocked: behave as signed out
  }
}

export function writeToken(token: string): void {
  try {
    window.sessionStorage.setItem(TOKEN_KEY, token);
  } catch {
    /* storage blocked: the token still lives in memory for this page */
  }
  memoryToken = token;
}

export function clearToken(): void {
  memoryToken = null;
  try {
    window.sessionStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
}

// Fallback so the app still works for this page load if sessionStorage throws.
let memoryToken: string | null = readToken();

export function currentToken(): string | null {
  return readToken() ?? memoryToken;
}

export class ApiError extends Error {
  readonly status: number;
  readonly retryAfter: number | null;

  constructor(status: number, detail: string, retryAfter: number | null = null) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

let onUnauthorized: (() => void) | null = null;

/** The app registers this once; it runs when an authenticated call gets a 401. */
export function setUnauthorizedHandler(fn: (() => void) | null): void {
  onUnauthorized = fn;
}

interface RequestOptions {
  body?: unknown;
  auth?: boolean;
  signal?: AbortSignal;
  /** Send this token instead of the stored one, and don't treat a 401 as "session ended" (logout). */
  token?: string;
}

function fallbackDetail(status: number): string {
  if (status === 421) {
    return "The API refused this address. Open IAV at http://127.0.0.1:<port> or http://localhost:<port>.";
  }
  if (status >= 500) return `The API failed (HTTP ${status}).`;
  return `Request failed (HTTP ${status}).`;
}

async function request<T>(method: "GET" | "POST", path: string, opts: RequestOptions = {}): Promise<T> {
  const auth = opts.auth ?? true;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (auth) {
    const token = opts.token ?? currentToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }
  let body: string | undefined;
  if (method === "POST") {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body ?? {});
  }

  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers,
      body,
      credentials: "omit",
      cache: "no-store",
      signal: opts.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError(0, "Can't reach the IAV API. Is the stack running?");
  }

  if (res.status === 204) return undefined as T;

  let data: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    const obj = (data && typeof data === "object" ? data : {}) as { detail?: unknown; retryAfter?: unknown };
    const detail = typeof obj.detail === "string" && obj.detail ? obj.detail : fallbackDetail(res.status);
    let retryAfter: number | null = null;
    if (typeof obj.retryAfter === "number" && Number.isFinite(obj.retryAfter)) retryAfter = obj.retryAfter;
    else {
      const header = Number(res.headers.get("Retry-After"));
      if (Number.isFinite(header) && header > 0) retryAfter = header;
    }
    if (res.status === 401 && auth && opts.token === undefined) {
      clearToken();
      onUnauthorized?.();
    }
    throw new ApiError(res.status, detail, retryAfter);
  }
  return data as T;
}

export function isAbort(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Something went wrong.";
}

const enc = encodeURIComponent;

export const api = {
  setup: (signal?: AbortSignal) => request<SetupInfo>("GET", "/setup", { auth: false, signal }),
  createAdmin: (code: string, username: string, password: string) =>
    request<AuthResult>("POST", "/setup", { auth: false, body: { code, username, password } }),
  login: (username: string, password: string) =>
    request<AuthResult>("POST", "/login", { auth: false, body: { username, password } }),
  /** Takes the token explicitly: the caller forgets it locally at the same moment. */
  logout: (token: string) => request<void>("POST", "/logout", { body: {}, token }),
  me: (signal?: AbortSignal) => request<User>("GET", "/me", { signal }),
  system: (signal?: AbortSignal) => request<SystemInfo>("GET", "/system", { signal }),
  labs: (signal?: AbortSignal) => request<LabSummary[]>("GET", "/labs", { signal }),
  lab: (id: string, signal?: AbortSignal) => request<LabDetail>("GET", `/labs/${enc(id)}`, { signal }),
  instances: (signal?: AbortSignal) => request<Instance[]>("GET", "/instances", { signal }),
  instance: (id: string, signal?: AbortSignal) => request<Instance>("GET", `/instances/${enc(id)}`, { signal }),
  /** `ttlMinutes` is optional; without it the lab's default applies. */
  launch: (lab: string, variant: string, ttlMinutes?: number) =>
    request<Instance>("POST", "/instances", {
      body: ttlMinutes === undefined ? { lab, variant } : { lab, variant, ttlMinutes },
    }),
  stop: (id: string) => request<Instance>("POST", `/instances/${enc(id)}/stop`, { body: {} }),
  // 1B
  reset: (id: string) => request<Instance>("POST", `/instances/${enc(id)}/reset`, { body: {} }),
  /** Without `minutes` the API adds `ttl.extendMinutes`, up to `ttl.latestExpiry`. */
  extend: (id: string, minutes?: number) =>
    request<Instance>("POST", `/instances/${enc(id)}/extend`, { body: minutes === undefined ? {} : { minutes } }),
  reconcile: (signal?: AbortSignal) => request<ReconcileReport>("GET", "/reconcile", { signal }),
  /** A single-use, 30-second ticket for GET /api/events (EventSource can't send Authorization). */
  ticket: (purpose: "events", signal?: AbortSignal) =>
    request<Ticket>("POST", "/tickets", { body: { purpose }, signal }),
};
