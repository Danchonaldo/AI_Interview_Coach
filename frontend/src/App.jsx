import { useEffect, useState } from "react";
import { api } from "./api.js";
import { go, useRoute } from "./lib.js";
import { MockBadge, cx } from "./ui/kit.jsx";
import Home from "./screens/Home.jsx";
import Setup from "./screens/Setup.jsx";
import Interview from "./screens/Interview.jsx";
import Results from "./screens/Results.jsx";
import History from "./screens/History.jsx";

export default function App() {
  const route = useRoute();
  const [health, setHealth] = useState(null);

  // Re-checked on every screen change, so the status recovers once the backend is back.
  useEffect(() => {
    api.health().then(setHealth).catch(() => setHealth({ status: "down" }));
  }, [route.name, route.arg]);

  const inInterview = route.name === "interview";
  const key = `${route.name}/${route.arg ?? ""}`;

  return (
    <div className="mx-auto flex min-h-dvh max-w-3xl flex-col px-5 pb-16 sm:px-8">
      <header className="flex items-center justify-between gap-4 py-6">
        <a href="#/" className="font-pixel text-xl text-fg hover:text-neon" aria-label="SkillQuest home">
          Skill<span className="text-neon">Quest</span>
        </a>
        <nav className="flex items-center gap-4 text-sm">
          {!inInterview && <ServerStatus health={health} />}
          {!inInterview && (
            <a
              href="#/history"
              className={cx("hover:text-fg", route.name === "history" ? "text-neon" : "text-dim")}
              aria-current={route.name === "history" ? "page" : undefined}
            >
              History
            </a>
          )}
        </nav>
      </header>

      <main key={key} className="screen-in flex-1">
        {route.name === "home" && <Home health={health} />}
        {route.name === "setup" && <Setup mode={route.arg === "simulation" ? "simulation" : "training"} />}
        {route.name === "interview" && <Interview id={route.arg} health={health} />}
        {route.name === "results" && <Results id={route.arg} />}
        {route.name === "history" && <History />}
        {!["home", "setup", "interview", "results", "history"].includes(route.name) && <NotFound />}
      </main>
    </div>
  );
}

function ServerStatus({ health }) {
  if (!health) return null;
  if (health.status !== "ok")
    return (
      <span className="text-coral" role="status">
        Server offline
      </span>
    );
  if (!health.llm_ready)
    return (
      <span className="text-coral" role="status" title={health.detail || undefined}>
        AI not configured
      </span>
    );
  return health.is_mock ? <MockBadge /> : null;
}

function NotFound() {
  return (
    <div className="py-20">
      <p className="font-pixel text-2xl">Nothing here.</p>
      <button className="mt-4 text-neon underline" onClick={() => go("/")}>
        Go home
      </button>
    </div>
  );
}
