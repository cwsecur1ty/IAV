// Shapes from docs/api.md (Phase 1, slice 1A). Fields the contract marks nullable are typed as such;
// arrays are read defensively (`?? []`) in the UI in case the API omits an empty one.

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
}

export interface LabObjective {
  id: string;
  text: string;
  flag?: string | null;
}

export interface LabDetail extends LabSummary {
  briefing: string | null;
  objectives: LabObjective[];
  hints: { cost: number }[];
  ttl: { default: string | number; max: string | number } | null;
  images: { service: string; ref: string; digest: string | null }[];
}

export type InstanceStatus = "starting" | "running" | "failed" | "stopping" | "stopped";
export type StepState = "pending" | "active" | "done" | "failed";

export interface InstanceStep {
  id: string;
  label: string;
  state: StepState;
  detail: string;
}

export interface LintFinding {
  rule: string;
  severity: string; // "error" blocks the launch; "warn" doesn't
  service: string | null;
  message: string;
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
  network: { name: string; subnet: string; internal: boolean } | null;
  access: AccessEntry[];
  images: { service: string; ref: string }[];
}
