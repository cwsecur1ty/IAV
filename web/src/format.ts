// Display helpers. No data lives here, only labels for values the API returns.
import type { IconName } from "./components/Icon";
import type { Instance, LabResources, LabSummary, LabVariant, StopReason } from "./types";

export const CATEGORY_LABEL: Record<string, string> = {
  web: "Web",
  api: "API",
  database: "Database",
  service: "Service",
  "infra-cve": "Infra CVE",
  "cloud-mock": "Cloud mock",
  "multi-host": "Multi-host",
};

const CATEGORY_ICON: Record<string, IconName> = {
  web: "web",
  api: "api",
  database: "database",
  service: "service",
  "infra-cve": "infra-cve",
  "cloud-mock": "cloud-mock",
  "multi-host": "multi-host",
};

export function categoryLabel(cat: string): string {
  return CATEGORY_LABEL[cat] ?? cat;
}

export function categoryIcon(cat: string): IconName {
  return CATEGORY_ICON[cat] ?? "box";
}

export function isKnownCategory(cat: string): boolean {
  return cat in CATEGORY_LABEL;
}

export const DIFFICULTY_LEVEL: Record<string, number> = { easy: 1, medium: 2, hard: 3, insane: 4 };

export function capitalise(s: string): string {
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
}

const LOOPBACK = new Set(["127.0.0.1", "localhost", "::1", "[::1]"]);

export function isLoopback(bind: string | null | undefined): boolean {
  if (!bind) return false;
  return LOOPBACK.has(bind) || /^127\./.test(bind);
}

/** "256m" → "256 MiB"; a byte count → MiB/GiB. Unknown formats are shown as given. */
export function formatMemory(mem: number | string | null | undefined): string {
  if (mem === null || mem === undefined || mem === "") return "unknown memory";
  if (typeof mem === "number") {
    if (mem >= 1024 ** 3) return `${+(mem / 1024 ** 3).toFixed(1)} GiB`;
    return `${Math.round(mem / 1024 ** 2)} MiB`;
  }
  const m = /^(\d+(?:\.\d+)?)\s*([kmg])i?b?$/i.exec(mem.trim());
  if (!m) return mem;
  const unit = (m[2] ?? "").toLowerCase();
  return `${m[1]} ${unit === "k" ? "KiB" : unit === "g" ? "GiB" : "MiB"}`;
}

export function formatResources(r: LabResources | null | undefined): string {
  if (!r) return "Not declared";
  return `${r.cpus} CPU, ${formatMemory(r.memory)}, ${r.pids} PIDs per container`;
}

/** Whole minutes from the API (`…Minutes`) for prose: "45 min", "2 h", "1 h 30 min". */
export function formatMinutes(min: number | null | undefined): string {
  if (min === null || min === undefined || !Number.isFinite(min)) return "not set";
  return duration(min * 60);
}

/** Mebibytes from the API: "512 MiB", "5 GiB", "5.5 GiB". */
export function formatMiB(mib: number | null | undefined): string {
  if (mib === null || mib === undefined || !Number.isFinite(mib)) return "unknown";
  if (mib >= 1024) return `${+(mib / 1024).toFixed(1)} GiB`;
  return `${Math.round(mib)} MiB`;
}

const STOP_REASON: Record<StopReason, string> = {
  expired: "Expired",
  user: "Stopped by you",
  "host-restart": "Host restart",
  failed: "Failed",
};

/** Why a stopped instance stopped ("Expired", "Stopped by you", …); null when the API gave no reason. */
export function stopReasonLabel(reason: string | null | undefined): string | null {
  if (!reason) return null;
  return STOP_REASON[reason as StopReason] ?? capitalise(reason.replace(/-/g, " "));
}

/** Seconds until `expiresAt` (never negative), or null when the instance has no expiry yet. */
export function secondsLeft(inst: Pick<Instance, "expiresAt">, now: number): number | null {
  const t = parseTime(inst.expiresAt);
  return t === null ? null : Math.max(0, (t - now) / 1000);
}

/**
 * True in the warning window: the API says so (`expiring`), or the local clock is inside the last
 * `warnMinutes` before `expiresAt` (the countdown ticks locally between updates).
 */
export function isExpiring(inst: Pick<Instance, "expiresAt" | "expiring" | "status">, now: number, warnMinutes: number): boolean {
  if (inst.status !== "running") return false;
  if (inst.expiring) return true;
  const left = secondsLeft(inst, now);
  return left !== null && left <= warnMinutes * 60;
}

/** The host's warning window; the contract's default is 5 minutes. */
export const DEFAULT_WARN_MINUTES = 5;

export function defaultVariant(lab: Pick<LabSummary, "variants">): string {
  const vs = lab.variants ?? [];
  return vs.find((v) => v.default)?.id ?? vs[0]?.id ?? "vulnerable";
}

export function variantLabel(id: string, variants?: LabVariant[] | null): string {
  const v = variants?.find((x) => x.id === id);
  if (v?.label) return v.label;
  if (id === "vulnerable") return "Vulnerable";
  if (id === "patched") return "Patched control";
  return capitalise(id);
}

/** A duration for prose: "45 s", "6 min", "2 h 5 min". */
export function duration(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds));
  if (s < 60) return `${s} s`;
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
}

/** m:ss or h:mm:ss */
export function clock(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const x = s % 60;
  return (h ? `${h}:${String(m).padStart(2, "0")}` : String(m)) + `:${String(x).padStart(2, "0")}`;
}

export function parseTime(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  return Number.isNaN(t) ? null : t;
}

export function ago(iso: string | null | undefined, now: number = Date.now()): string {
  const t = parseTime(iso);
  if (t === null) return "at an unknown time";
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 45) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return m === 1 ? "a minute ago" : `${m} minutes ago`;
  const h = Math.round(m / 60);
  if (h < 24) return h === 1 ? "an hour ago" : `${h} hours ago`;
  const d = Math.round(h / 24);
  return d === 1 ? "yesterday" : `${d} days ago`;
}

export function localTime(iso: string | null | undefined): string {
  const t = parseTime(iso);
  if (t === null) return "";
  return new Date(t).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** A time of day for expiries: "14:03" today, "28 Nov, 14:03" on another day. */
export function shortTime(ms: number | null | undefined, now: number = Date.now()): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "unknown";
  const d = new Date(ms);
  const sameDay = d.toDateString() === new Date(now).toDateString();
  const time = d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return sameDay ? time : `${d.toLocaleDateString(undefined, { day: "numeric", month: "short" })}, ${time}`;
}

/** Only http(s) URLs become links; anything else from the API is shown as text. */
export function safeHttpUrl(url: string | null | undefined): string | null {
  if (!url) return null;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? u.href : null;
  } catch {
    return null;
  }
}

export function stripScheme(url: string): string {
  return url.replace(/^https?:\/\//, "").replace(/\/$/, "");
}

export function initials(name: string | null | undefined): string {
  const n = (name ?? "").trim();
  if (!n) return "?";
  const parts = n.split(/[\s._-]+/).filter(Boolean);
  const s = parts.length > 1 ? (parts[0]?.[0] ?? "") + (parts[1]?.[0] ?? "") : n.slice(0, 2);
  return s.toUpperCase();
}
