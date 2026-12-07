// Minimal hash router: no server rewrite rules needed.
import { useEffect, useState } from "react";

export type Route =
  | { page: "dashboard" | "workflows" | "templates" | "executions" | "approvals" | "settings" }
  | { page: "builder"; id: string | null; template?: string }
  | { page: "execution"; id: string };

export function parseRoute(hash: string): Route {
  const [path, query = ""] = hash.replace(/^#\/?/, "").split("?");
  const [head, id] = path.split("/").map(decodeURIComponent);
  if (head === "workflows" && id) return { page: "builder", id: id === "new" ? null : id, template: new URLSearchParams(query).get("template") ?? undefined };
  if (head === "executions" && id) return { page: "execution", id };
  if (head === "workflows" || head === "templates" || head === "executions" || head === "approvals" || head === "settings") return { page: head };
  return { page: "dashboard" };
}

let guard: (() => boolean) | null = null;
/** While set, leaving the current page asks first (unsaved editor changes). */
export const setLeaveGuard = (fn: (() => boolean) | null) => { guard = fn; };

export function navigate(path: string) { window.location.hash = path; }

export function useRoute(): [Route, string] {
  const [hash, setHash] = useState(window.location.hash);
  useEffect(() => {
    let current = window.location.hash;
    const onChange = () => {
      if (window.location.hash === current) return;
      if (guard && guard() && !window.confirm("Discard unsaved changes?")) {
        window.history.replaceState(null, "", current || "#/");
        return;
      }
      guard = null;
      current = window.location.hash;
      setHash(current);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return [parseRoute(hash), hash];
}
