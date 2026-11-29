// Server state through TanStack Query (decided at the 1A review). One query key per API resource; the event
// stream (events.tsx) writes into the same cache, and every query polls only while the stream is not live.
import { QueryClient, useMutation, useQuery, useQueryClient, type Query } from "@tanstack/react-query";
import { api, ApiError } from "./api";
import { useLive } from "./live";
import { href, navigate } from "./router";
import type { Instance, LabDetail, LabSummary, ReconcileReport, SetupInfo, SystemInfo, User } from "./types";

export const qk = {
  setup: ["setup"] as const,
  me: ["me"] as const,
  system: ["system"] as const,
  labs: ["labs"] as const,
  lab: (id: string) => ["lab", id] as const,
  instances: ["instances"] as const,
  instance: (id: string) => ["instance", id] as const,
  reconcile: ["reconcile"] as const,
};

/** Instance states that change by themselves within seconds. */
export const TRANSITIONAL = new Set(["starting", "stopping", "resetting"]);
/** States an instance never leaves: a stopped or failed instance id is final. */
const FINAL = new Set(["stopped", "failed"]);

function isClientError(err: unknown): boolean {
  return err instanceof ApiError && err.status >= 400 && err.status < 500;
}

export function makeQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        // 4xx answers (401, 404, 409…) won't change on retry; network errors and 5xx get two more tries.
        retry: (failureCount, err) => !isClientError(err) && failureCount < 2,
        staleTime: 5_000,
        refetchOnWindowFocus: true,
      },
      mutations: { retry: false },
    },
  });
}

/**
 * Write one instance into the detail cache and the list cache. A stopped or failed instance never changes
 * again, so an older non-final copy (a late POST response, a slow poll) can't overwrite it.
 */
export function putInstance(qc: QueryClient, inst: Instance): void {
  if (!inst || typeof inst.id !== "string") return;
  const keep = (old: Instance | undefined) =>
    old !== undefined && FINAL.has(old.status) && !FINAL.has(inst.status) && old.createdAt === inst.createdAt;
  const cached = qc.getQueryData<Instance>(qk.instance(inst.id));
  if (!keep(cached)) qc.setQueryData(qk.instance(inst.id), inst);
  qc.setQueryData<Instance[]>(qk.instances, (old) => {
    if (!old) return old; // don't invent a partial list; the next fetch or hello fills it
    const i = old.findIndex((x) => x.id === inst.id);
    if (i === -1) return [inst, ...old];
    if (keep(old[i])) return old;
    const next = old.slice();
    next[i] = inst;
    return next;
  });
}

/** Replace the list (from GET /api/instances or the stream's hello) and seed each detail entry. */
export function putInstanceList(qc: QueryClient, list: Instance[]): void {
  const items = Array.isArray(list) ? list.filter((i) => i && typeof i.id === "string") : [];
  qc.setQueryData(qk.instances, items);
  for (const inst of items) qc.setQueryData(qk.instance(inst.id), inst);
}

/** Mark an instance as inside its warning window (the stream's `expiring` event). */
export function markExpiring(qc: QueryClient, id: string, expiresAt: string): void {
  const patch = (i: Instance): Instance => (i.id === id ? { ...i, expiring: true, expiresAt: expiresAt || i.expiresAt } : i);
  qc.setQueryData<Instance>(qk.instance(id), (old) => (old ? patch(old) : old));
  qc.setQueryData<Instance[]>(qk.instances, (old) => (old ? old.map(patch) : old));
}

// ---------- queries ----------

export function useSetupInfo() {
  return useQuery<SetupInfo>({
    queryKey: qk.setup,
    queryFn: ({ signal }) => api.setup(signal),
    retry: false,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });
}

export function useMe(enabled: boolean) {
  return useQuery<User>({
    queryKey: qk.me,
    queryFn: ({ signal }) => api.me(signal),
    enabled,
    staleTime: Infinity,
  });
}

export function useSystem() {
  const live = useLive();
  return useQuery<SystemInfo>({
    queryKey: qk.system,
    queryFn: ({ signal }) => api.system(signal),
    // The stream sends `system` when capacity changes; free memory and the reaper clock drift without an
    // event, so refresh slowly even while live.
    refetchInterval: live ? 30_000 : 10_000,
  });
}

export function useLabs() {
  return useQuery<LabSummary[]>({
    queryKey: qk.labs,
    queryFn: ({ signal }) => api.labs(signal),
    staleTime: 30_000,
  });
}

export function useLab(id: string | null | undefined) {
  return useQuery<LabDetail>({
    queryKey: qk.lab(id ?? ""),
    queryFn: ({ signal }) => api.lab(id ?? "", signal),
    enabled: !!id,
    staleTime: 60_000,
  });
}

export function useInstances() {
  const live = useLive();
  return useQuery<Instance[]>({
    queryKey: qk.instances,
    queryFn: ({ signal }) => api.instances(signal),
    refetchInterval: live
      ? false
      : (q: Query<Instance[], Error, Instance[], readonly unknown[]>) =>
          (q.state.data ?? []).some((i) => TRANSITIONAL.has(i.status)) ? 2_000 : 5_000,
  });
}

export function useInstance(id: string) {
  const live = useLive();
  const qc = useQueryClient();
  return useQuery<Instance>({
    queryKey: qk.instance(id),
    queryFn: ({ signal }) => api.instance(id, signal),
    // Show the row from the list straight away while the detail loads.
    placeholderData: () => qc.getQueryData<Instance[]>(qk.instances)?.find((i) => i.id === id),
    refetchInterval: (q: Query<Instance, Error, Instance, readonly unknown[]>) => {
      if (q.state.error instanceof ApiError && q.state.error.status === 404) return false;
      if (live) return false;
      const d = q.state.data;
      if (!d) return 3_000;
      return TRANSITIONAL.has(d.status) ? 1_000 : 5_000;
    },
  });
}

export function useReconcile() {
  const live = useLive();
  return useQuery<ReconcileReport>({
    queryKey: qk.reconcile,
    queryFn: ({ signal }) => api.reconcile(signal),
    // The stream sends `reconcile` only when the items change; refresh `checkedAt` now and then.
    refetchInterval: live ? 60_000 : 30_000,
  });
}

// ---------- mutations ----------

/** POST /api/instances, then go to the new instance's page. `error` keeps the ApiError (409 = refused). */
export function useLaunch() {
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (v: { lab: string; variant: string }) => api.launch(v.lab, v.variant),
    onSuccess: (inst) => {
      putInstance(qc, inst);
      void qc.invalidateQueries({ queryKey: qk.system });
      navigate(href.instance(inst.id));
    },
  });
  return {
    launch: (lab: string, variant: string) => m.mutate({ lab, variant }),
    pending: m.isPending ? (m.variables?.lab ?? null) : null,
    error: m.error as unknown,
    clearError: m.reset,
  };
}

function useInstanceMutation(fn: (id: string) => Promise<Instance>) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (inst) => {
      putInstance(qc, inst);
      void qc.invalidateQueries({ queryKey: qk.system });
    },
  });
}

export function useStop() {
  return useInstanceMutation((id) => api.stop(id));
}

export function useReset() {
  return useInstanceMutation((id) => api.reset(id));
}

/** Adds the instance's `ttl.extendMinutes` (the API's default), capped at `ttl.latestExpiry`. */
export function useExtend() {
  return useInstanceMutation((id) => api.extend(id));
}

export function useLogout() {
  return useMutation({ mutationFn: (token: string) => api.logout(token) });
}
