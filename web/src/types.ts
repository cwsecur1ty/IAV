// Shapes from docs/api.md (Phase 1, slices 1A and 1B). Fields the contract marks nullable are typed as such;
// arrays and 1B objects are read defensively (`?? []`, `?.`) in the UI in case the API omits an empty one.

export interface SetupInfo {
  needed: boolean;
  checks: { docker: boolean; bind: string };
}

export interface User {
  username: string;
}

export interface AuthResult {
  token: string;
  user: User;
}

/** What the capacity guard checks before every launch (1B). */
export interface Capacity {
  maxInstances: number;
  activeInstances: number;
  freeSubnets: number;
  freeEdgeAddresses: number;
  freePorts: number;
  memAvailableMiB: number;
  memHeadroomMiB: number;
}

/** Host TTL caps in minutes (1B). A lab's `ttl.max` can only be lower. */
export interface HostTtl {
  maxMinutes: number;
  extendMinutes: number;
  warnMinutes: number;
}

export interface SystemInfo {
  version: string;
  bind: string;
  uiPort: number;
  labsHttpPort: number;
  labDomain: string;
  portRange: [number, number];
  portsInUse: number;
  subnetPool: string;
  instances: { active: number };
  docker: { reachable: boolean; serverVersion?: string | null };
  // 1B
  capacity: Capacity;
  ttl: HostTtl;
  reaper: { intervalSeconds: number; lastRunAt: string | null };
  devOrigins: string[];
}

export type Expose = "proxy" | "tcp" | "none";

export interface LabService {
  name: string;
  port: number;
  protocol: string; // http | https | tcp
  expose: Expose | string;
  description?: string | null;
}

export interface LabResources {
  // lab.yaml writes `memory: 256m`; the API may pass that string through or a byte count.
  cpus: number | string;
  memory: number | string;
  pids: number;
}

export interface LabVariant {
  id: string;
  label: string;
  default?: boolean;
  control?: boolean;
}

export interface LabFlag {
  id: string;
  points: number;
}

export interface LabSummary {
  id: string;
  name: string;
  summary: string;
  version: string;
  category: string;
  difficulty: string;
  estMinutes: number;
  tags: string[];
  cwe: string[];
  owasp: string[];
  services: LabService[];
  resources: LabResources;
  variants: LabVariant[];
  flags: LabFlag[];
  benchmarkReady: boolean;
  source: { type: string; licence: string };
  launchable: boolean;
  notLaunchableReason: string | null;
  // 1B
  ttl: { defaultMinutes: number; maxMinutes: number };
  lint: { errors: number; warnings: number };
}

export interface LabObjective {
  id: string;
  text: string;
  flag?: string | null;
}

export interface LintFinding {
  rule: string;
  severity: string; // "error" blocks the launch; "warn" doesn't
  service: string | null;
  message: string;
}

export interface LabDetail extends LabSummary {
  briefing: string | null;
  objectives: LabObjective[];
  hints: { cost: number }[];
  images: { service: string; ref: string; digest: string | null }[];
  // 1B: findings from linter stages R and M
  lintFindings: LintFinding[];
}

export type InstanceStatus = "starting" | "running" | "resetting" | "failed" | "stopping" | "stopped";
export type StepState = "pending" | "active" | "done" | "failed";
export type StopReason = "expired" | "user" | "host-restart" | "failed";
export type HealthState = "healthy" | "starting" | "unhealthy" | "exited" | "none";

export interface InstanceStep {
  id: string;
  label: string;
  state: StepState;
  detail: string;
}

export interface LogLine {
  t: number;
  level: string;
  msg: string;
}

export interface AccessEntry {
  service: string;
  protocol: string;
  expose: Expose | string;
  hostPort: number | null;
  tcp: string | null;
  toolUrl: string | null;
  browserUrl: string | null;
  inNetwork: string | null;
}

export interface InstanceTtl {
  defaultMinutes: number;
  maxMinutes: number;
  extendMinutes: number;
  /** The latest the instance may live (readyAt + the lab's max, capped by the host); null before ready. */
  latestExpiry: string | null;
}

/** A lab flag as listed on an instance: never its value (values are derived per instance). */
export interface InstanceFlag {
  id: string;
  points: number;
  location: string;
}

export interface Instance {
  id: string;
  lab: string;
  labName: string;
  labVersion: string;
  category: string;
  variant: string;
  status: InstanceStatus;
  steps: InstanceStep[];
  lint: LintFinding[];
  log: LogLine[];
  error: string | null;
  createdAt: string;
  readyAt: string | null;
  stoppedAt: string | null;
  // 1B
  expiresAt: string | null;
  ttl: InstanceTtl;
  expiring: boolean;
  stopReason: StopReason | null;
  resets: number;
  health: Record<string, HealthState | string>;
  flags: InstanceFlag[];
  network: { name: string; subnet: string; internal: boolean } | null;
  access: AccessEntry[];
  images: { service: string; ref: string }[];
}

export type ReconcileKind = "containers-without-instance" | "instance-without-containers" | "unexplained-container";

export interface ReconcileItem {
  kind: ReconcileKind | string;
  project?: string | null;
  instance?: string | null;
  names?: string[] | null;
  detail: string;
}

/** Built by the reaper every 30 s; for review only — IAV never deletes anything it lists. */
export interface ReconcileReport {
  checkedAt: string | null;
  items: ReconcileItem[];
}

export interface Ticket {
  ticket: string;
  expiresIn: number;
}

/** `data:` of each `event:` on GET /api/events. */
export interface EventPayloads {
  hello: { instances: Instance[] };
  instance: Instance;
  expiring: { id: string; expiresAt: string };
  reconcile: ReconcileReport;
  system: SystemInfo;
}
