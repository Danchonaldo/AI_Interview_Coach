import { useEffect, useState } from "react";
import { api } from "../api.js";
import { MODE_LABEL, go } from "../lib.js";
import { ErrorNote, Frame, cx } from "../ui/kit.jsx";
import { MAPS, Sprite } from "../ui/sprites.jsx";

export default function Home({ health }) {
  const [data, setData] = useState(null); // { player, sessions }
  const [error, setError] = useState(null);

  const load = () => {
    setError(null);
    Promise.all([api.progress(), api.listSessions()])
      .then(([progress, sessions]) => setData({ player: progress.player, sessions }))
      .catch(setError);
  };
  useEffect(load, []);

  const open = data?.sessions.find((s) => s.status !== "finished");
  const offline = health && health.status !== "ok";
  const noAi = health && health.status === "ok" && !health.llm_ready;
  const blocked = offline || noAi;

  return (
    <div className="space-y-10">
      <PlayerPanel data={data} failed={!!error} />
      {error && <ErrorNote error={error} onRetry={load} />}

      <section aria-labelledby="pick-mode">
        <h2 id="pick-mode" className="sr-only">
          Choose a mode
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <Door
            mode="training"
            icon={MAPS.SWORD}
            title={MODE_LABEL.training}
            text="Feedback after every answer. Rework an answer as often as you like."
            disabled={blocked}
          />
          <Door
            mode="simulation"
            icon={MAPS.SKULL}
            title={MODE_LABEL.simulation}
            text="A real interview: one try per question. Scores appear only at the end."
            boss
            disabled={blocked}
          />
        </div>
        {blocked && (
          <p className="mt-3 text-sm text-coral">
            {offline
              ? "The server is offline, so interviews can't start. Start the backend and reload."
              : "The server has no AI provider configured, so interviews can't start."}
          </p>
        )}
      </section>

      {open && (
        <a
          href={`#/interview/${open.id}`}
          className="flex items-center justify-between gap-4 border-t border-line pt-6 text-sm hover:text-neon"
        >
          <span>
            <span className="text-dim">Unfinished: </span>
            {open.role_label}, {MODE_LABEL[open.mode]}
          </span>
          <span className="font-pixel text-neon">
            Continue {open.answered}/{open.total_questions}
          </span>
        </a>
      )}
    </div>
  );
}

function PlayerPanel({ data, failed }) {
  const p = data?.player;
  return (
    <section aria-label="Your level" className="flex items-end gap-5 pt-4 sm:gap-7">
      <div className="shrink-0 pb-1">
        <Sprite map={MAPS.PLAYER} scale={7} label="Your character" />
      </div>
      <div className="min-w-0 flex-1">
        {!p ? (
          failed ? null : <div className="h-24" aria-busy="true" />
        ) : (
          <>
            <span className="font-pixel text-5xl leading-none text-neon sm:text-6xl">Level {p.level}</span>
            <XpBar xp={p.xp_in_level} perLevel={p.xp_per_level} level={p.level} />
            <p className="mt-2 text-sm text-dim">
              {p.xp_in_level}/{p.xp_per_level} XP to level {p.level + 1}. A finished training gives{" "}
              {p.xp_per_mode.training} XP, a boss interview {p.xp_per_mode.simulation} XP.
              {p.excluded_mock_sessions > 0 && " Interviews graded by the mock AI don't count."}
            </p>
          </>
        )}
      </div>
    </section>
  );
}

// One cell per 25 XP, so a training fills 2 cells and a boss interview 4.
function XpBar({ xp, perLevel, level }) {
  const cells = Math.max(1, Math.round(perLevel / 25));
  const on = Math.floor((xp / perLevel) * cells + 1e-9); // never shows more than earned
  return (
    <div
      className="mt-4 flex gap-1"
      role="progressbar"
      aria-label={`XP to level ${level + 1}`}
      aria-valuemin={0}
      aria-valuemax={perLevel}
      aria-valuenow={xp}
    >
      {Array.from({ length: cells }, (_, i) => (
        <span
          key={i}
          className={cx("h-3 flex-1", i < on ? "block-on bg-neon" : "bg-line")}
          style={{ "--delay": `${i * 40}ms` }}
        />
      ))}
    </div>
  );
}

function Door({ mode, icon, title, text, boss = false, disabled }) {
  return (
    <span className={cx("focus-wrap lift block", !disabled && (boss ? "glow-coral" : "glow"))}>
      <Frame
        as="button"
        type="button"
        tone={boss ? "coral" : "neon"}
        disabled={disabled}
        onClick={() => go(`/setup/${mode}`)}
        className="press w-full text-left disabled:cursor-not-allowed disabled:opacity-50"
        innerClassName="flex flex-col gap-6 p-6 sm:min-h-56 sm:p-7"
      >
        <Sprite map={icon} scale={5} />
        <span className="mt-auto">
          <span className={cx("block font-pixel text-2xl sm:text-3xl", boss ? "text-coral" : "text-neon")}>{title}</span>
          <span className="mt-2 block text-sm text-dim">{text}</span>
        </span>
      </Frame>
    </span>
  );
}
