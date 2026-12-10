// Routing and small pure helpers. Hash routes keep the app a single static page without a router
// dependency: #/, #/setup/training, #/interview/12, #/results/12, #/history.
import { useEffect, useState } from "react";

export function parseHash(hash) {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  const [name = "home", arg] = parts;
  return { name, arg };
}

export function useRoute() {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));
  useEffect(() => {
    const on = () => {
      setRoute(parseHash(window.location.hash));
      window.scrollTo({ top: 0 }); // every screen starts at its top, like a page load
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}

export function go(path) {
  const target = `#${path}`;
  if (window.location.hash !== target) window.location.hash = target;
}

export function formatDate(iso, withTime = false) {
  if (!iso) return "";
  // Backend stores naive UTC timestamps; mark them as UTC before formatting locally.
  const d = new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`);
  const opts = { day: "numeric", month: "short" };
  if (withTime) Object.assign(opts, { hour: "2-digit", minute: "2-digit" });
  return d.toLocaleString("en-GB", opts); // the interface copy is English
}

export const MODE_LABEL = { training: "Training Ground", simulation: "Boss Interview" };
