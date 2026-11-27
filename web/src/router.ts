// A tiny hash router: #/setup, #/login, #/, #/labs, #/labs/:id, #/instances, #/instances/:id.
import { useEffect, useState } from "react";

export type Route =
  | { name: "setup" }
  | { name: "login" }
  | { name: "dashboard" }
  | { name: "labs" }
  | { name: "lab"; id: string }
  | { name: "instances" }
  | { name: "instance"; id: string }
  | { name: "notfound"; path: string };

function safeDecode(s: string): string {
  try {
    return decodeURIComponent(s);
  } catch {
    return s;
  }
}

export function parseHash(hash: string): Route {
  const path = hash.replace(/^#/, "").replace(/\/+$/, "") || "/";
  if (path === "/" || path === "") return { name: "dashboard" };
  const parts = path.split("/").filter(Boolean);
  const [head, arg, ...rest] = parts;
  if (rest.length === 0) {
    if (head === "setup" && arg === undefined) return { name: "setup" };
    if (head === "login" && arg === undefined) return { name: "login" };
    if (head === "labs" && arg === undefined) return { name: "labs" };
    if (head === "labs" && arg) return { name: "lab", id: safeDecode(arg) };
    if (head === "instances" && arg === undefined) return { name: "instances" };
    if (head === "instances" && arg) return { name: "instance", id: safeDecode(arg) };
  }
  return { name: "notfound", path };
}

export const href = {
  dashboard: () => "#/",
  labs: () => "#/labs",
  lab: (id: string) => `#/labs/${encodeURIComponent(id)}`,
  instances: () => "#/instances",
  instance: (id: string) => `#/instances/${encodeURIComponent(id)}`,
  login: () => "#/login",
  setup: () => "#/setup",
};

/** Navigate to a hash route. `replace` keeps the history clean for redirects. */
export function navigate(to: string, opts: { replace?: boolean } = {}): void {
  const target = to.startsWith("#") ? to : `#${to}`;
  if (window.location.hash === target) return;
  if (opts.replace) window.location.replace(target);
  else window.location.hash = target;
}

export function useRoute(): { route: Route; hash: string } {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const onChange = () => setHash(window.location.hash);
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return { route: parseHash(hash), hash };
}
