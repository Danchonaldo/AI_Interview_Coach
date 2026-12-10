import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { MODE_LABEL, formatDate, go } from "../lib.js";
import { Button, ErrorNote, MockBadge, Tag, Thinking, cx } from "../ui/kit.jsx";
import { Interviewer, MAPS, Sprite } from "../ui/sprites.jsx";

export default function History() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  const load = () => {
    setError(null);
    Promise.all([api.progress(), api.listSessions()])
      .then(([progress, sessions]) => setData({ progress, sessions }))
      .catch(setError);
  };
  useEffect(load, []);

  if (error) return <ErrorNote error={error} onRetry={load} />;
  if (!data) return <Thinking text="Loading your history" />;

  const { progress, sessions } = data;
  if (sessions.length === 0) {
    return (
      <div className="flex flex-col items-start gap-6 py-10">
        <Interviewer />
        <div>
          <h1 className="font-pixel text-3xl">No interviews yet</h1>
          <p className="mt-2 max-w-md text-dim">
            Your scores and progress show up here after your first finished interview.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Button glow onClick={() => go("/setup/training")}>
            Start training
          </Button>
          <Button variant="secondary" onClick={() => go("/setup/simulation")}>
            Try the boss interview
          </Button>
        </div>
      </div>
    );
  }

  const byId = Object.fromEntries(sessions.map((s) => [s.id, s]));
  const delta = progress.latest_vs_first?.overall;

  return (
    <div className="space-y-12">
      <section aria-labelledby="chart-title" className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="flex items-center gap-4">
            <Sprite map={MAPS.CHART} scale={4} />
            <h1 id="chart-title" className="font-pixel text-3xl">
              Your progress
            </h1>
          </div>
          {delta != null && (
            <p className="text-sm text-dim">
              <span className={cx("font-pixel text-xl", delta > 0 ? "text-neon" : delta < 0 ? "text-coral" : "text-fg")}>
                {delta > 0 ? "+" : ""}
                {delta.toFixed(1)}
              </span>{" "}
              since your first finished interview
            </p>
          )}
        </div>
        {progress.points.length === 0 ? (
          <p className="text-dim">
            Finish an interview to start your chart.
            {progress.player.excluded_mock_sessions > 0 && " Interviews graded by the mock AI aren't counted as progress."}
          </p>
        ) : (
          <>
            <ScoreChart points={progress.points} byId={byId} />
            <p className="text-xs text-dim">
              Overall score (1–5) of each finished interview, oldest on the left.
              {progress.player.excluded_mock_sessions > 0 && " Mock-graded interviews are not shown."}
              {progress.points.length === 1 && " Finish one more to see a trend."}

            </p>
          </>
        )}
      </section>

      <section aria-labelledby="list-title" className="space-y-3">
        <h2 id="list-title" className="font-pixel text-xl">
          All interviews
        </h2>
        <ul className="space-y-2">
          {sessions.map((s, i) => (
            <li key={s.id} className="rise" style={{ "--delay": `${Math.min(i, 8) * 40}ms` }}>
              <SessionRow s={s} />
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function SessionRow({ s }) {
  const done = s.status === "finished";
  const sim = s.mode === "simulation";
  return (
    <a
      href={done ? `#/results/${s.id}` : `#/interview/${s.id}`}
      className="px press flex items-center gap-4 bg-panel px-4 py-3 hover:bg-panel-2"
    >
      <Sprite map={sim ? MAPS.SKULL : MAPS.SWORD} scale={2} label={MODE_LABEL[s.mode]} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-fg">{s.role_label}</span>
        <span className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-dim">
          <span>{formatDate(s.finished_at || s.created_at, true)}</span>
          <span className={sim ? "text-coral" : "text-neon"}>{MODE_LABEL[s.mode]}</span>
          {s.used_resume && <Tag tone="dim">Resume</Tag>}
          <MockBadge show={s.is_mock} />
        </span>
      </span>
      {done && s.overall != null ? (
        <span className="font-pixel text-2xl tabular-nums text-neon">{s.overall.toFixed(1)}</span>
      ) : (
        <span className="text-right text-xs text-dim">
          <span className="block text-fg">In progress</span>
          {s.answered}/{s.total_questions} answered
        </span>
      )}
    </a>
  );
}

function useWidth(ref) {
  const [w, setW] = useState(0);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, [ref]);
  return w;
}

// Single-series line: overall score per finished interview. Pixel-square markers, recessive grid,
// one axis, hover crosshair + tooltip; the list below is the text alternative.
function ScoreChart({ points, byId }) {
  const box = useRef(null);
  const width = useWidth(box);
  const [hover, setHover] = useState(null);
  const H = 220;
  const pad = { l: 28, r: 14, t: 14, b: 30 };
  const iw = Math.max(0, width - pad.l - pad.r);
  const ih = H - pad.t - pad.b;
  const n = points.length;
  const x = (i) => pad.l + (n === 1 ? iw / 2 : (i / (n - 1)) * iw);
  const y = (v) => pad.t + ((5 - v) / 4) * ih;
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.overall)}`).join(" ");
  const labelIdx = n <= 4 ? points.map((_, i) => i) : [0, Math.floor((n - 1) / 2), n - 1];

  const nearest = (clientX) => {
    const rect = box.current.getBoundingClientRect();
    const px = clientX - rect.left;
    let best = 0;
    points.forEach((_, i) => {
      if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i;
    });
    return best;
  };

  const hp = hover != null ? points[hover] : null;
  return (
    <div ref={box} className="relative select-none" style={{ height: H }}>
      {width > 0 && (
        <svg
          width={width}
          height={H}
          role="img"
          aria-label={`Overall score of ${n} finished interviews, from ${points[0].overall.toFixed(1)} to ${points[n - 1].overall.toFixed(1)}`}
          onPointerMove={(e) => setHover(nearest(e.clientX))}
          onPointerLeave={() => setHover(null)}
          onClick={(e) => go(`/results/${points[nearest(e.clientX)].session_id}`)}
          className="cursor-pointer"
        >
          {[1, 2, 3, 4, 5].map((v) => (
            <g key={v}>
              <line x1={pad.l} x2={width - pad.r} y1={y(v)} y2={y(v)} stroke="var(--color-line)" strokeWidth="1" strokeDasharray={v === 1 ? undefined : "2 4"} />
              <text x={pad.l - 10} y={y(v)} dy="0.35em" textAnchor="end" fontSize="12" fill="var(--color-dim)" className="font-pixel">
                {v}
              </text>
            </g>
          ))}
          {labelIdx.map((i) => (
            <text
              key={i}
              x={x(i)}
              y={H - 8}
              textAnchor={n === 1 ? "middle" : i === 0 ? "start" : i === n - 1 ? "end" : "middle"}
              fontSize="12"
              fill="var(--color-dim)"
            >
              {formatDate(points[i].finished_at)}
            </text>
          ))}
          {hp && <line x1={x(hover)} x2={x(hover)} y1={pad.t} y2={pad.t + ih} stroke="var(--color-dim)" strokeWidth="1" />}
          {n > 1 && <path d={path} fill="none" stroke="var(--color-neon)" strokeWidth="2" strokeLinejoin="round" />}
          {points.map((p, i) => {
            const s = hover === i ? 14 : 10;
            return (
              <rect
                key={p.session_id}
                x={x(i) - s / 2}
                y={y(p.overall) - s / 2}
                width={s}
                height={s}
                fill="var(--color-neon)"
                stroke="var(--color-ink)"
                strokeWidth="2"
                shapeRendering="crispEdges"
              />
            );
          })}
        </svg>
      )}
      {hp && (
        <div
          className="px px-sm pointer-events-none absolute z-10 w-48 bg-panel-2 px-3 py-2 text-xs shadow-lg"
          style={{
            left: Math.min(Math.max(x(hover) - 96, 0), width - 192),
            top: Math.max(y(hp.overall) - 86, 0),
          }}
        >
          <div className="flex items-baseline justify-between">
            <span className="font-pixel text-lg text-neon">{hp.overall.toFixed(1)}</span>
            <span className="text-dim">{formatDate(hp.finished_at, true)}</span>
          </div>
          <div className="text-fg">{byId[hp.session_id]?.role_label ?? hp.role}</div>
          <div className="text-dim">{MODE_LABEL[hp.mode]}</div>
        </div>
      )}
    </div>
  );
}
