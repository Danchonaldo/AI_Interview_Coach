import { useEffect, useState } from "react";
import { api } from "../api.js";
import { MODE_LABEL, formatDate, go } from "../lib.js";
import { Button, CRITERIA, ErrorNote, Frame, MockBadge, StatRow, Tag, Thinking, cx } from "../ui/kit.jsx";
import { Interviewer } from "../ui/sprites.jsx";
import { EvaluationPanel } from "./Interview.jsx";

const critLabel = (k) => CRITERIA.find((c) => c.key === k)?.label ?? k;

export default function Results({ id }) {
  const [session, setSession] = useState(null);
  const [error, setError] = useState(null);

  const load = () => {
    setError(null);
    api.getSession(id).then(setSession).catch(setError);
  };
  useEffect(load, [id]);

  if (error) return <ErrorNote error={error} onRetry={load} />;
  if (!session) return <Thinking text="Loading results" />;

  if (session.status !== "finished" || !session.summary) {
    return (
      <div className="space-y-6 py-10">
        <p className="font-pixel text-2xl">This interview isn't finished yet.</p>
        <Button glow onClick={() => go(`/interview/${session.id}`)}>
          Continue the interview
        </Button>
      </div>
    );
  }

  const s = session.summary;
  const sim = session.mode === "simulation";
  const anyMock = session.is_mock || s.recommendations_is_mock;
  const recs = s.recommendations ?? [];
  const posOf = (qid) => session.questions.findIndex((q) => q.id === qid) + 1;

  return (
    <div className="space-y-12">
      <section className="flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2 text-sm text-dim">
            <Tag tone={sim ? "coral" : "neon"}>{MODE_LABEL[session.mode]}</Tag>
            <span>{session.role_label}</span>
            <span aria-hidden="true">/</span>
            <span>{formatDate(session.finished_at, true)}</span>
            <MockBadge show={anyMock} />
          </div>
          <div className="mt-5 flex items-end gap-3">
            <span className="font-pixel text-8xl leading-[0.8] text-neon tabular-nums sm:text-9xl">{s.overall.toFixed(1)}</span>
            <span className="pb-1 text-2xl text-dim">/5</span>
          </div>
          <p className="mt-3 text-dim">
            Overall score, {s.answered} of {s.total_questions} questions answered.
          </p>
        </div>
        <div className="hidden sm:block">
          <Interviewer boss={sim} scale={6} />
        </div>
      </section>

      <section aria-labelledby="stats" className="space-y-4">
        <h2 id="stats" className="font-pixel text-xl">
          Your three skills
        </h2>
        {CRITERIA.map((c, i) => (
          <StatRow key={c.key} label={c.label} hint={c.hint} value={s.averages[c.key]} digits={1} animate baseDelay={200 + i * 160} />
        ))}
        <p className="text-sm text-dim">
          Strongest: <span className="text-fg">{critLabel(s.strongest_criterion)}</span>. Needs the most work:{" "}
          <span className="text-fg">{critLabel(s.weakest_criterion)}</span>.
        </p>
      </section>

      <section aria-labelledby="recs" className="space-y-4">
        <h2 id="recs" className="font-pixel text-xl">
          What to work on next
        </h2>
        {recs.length > 0 ? (
          <ol className="space-y-3">
            {recs.map((r, i) => (
              <li key={i} className="rise" style={{ "--delay": `${500 + i * 80}ms` }}>
                <Frame tone={i === 0 ? "neon" : "line"} innerClassName="flex gap-4 p-5">
                  <span className={cx("font-pixel text-3xl leading-none", i === 0 ? "text-neon" : "text-dim")}>{i + 1}</span>
                  <span className="min-w-0">
                    <span className="block font-semibold text-fg">{r.title}</span>
                    <span className="mt-1 block leading-relaxed text-fg/85">{r.detail}</span>
                    {r.question_ids.length > 0 && (
                      <span className="mt-2 block text-xs text-dim">
                        Based on {r.question_ids.length === 1 ? "question" : "questions"}{" "}
                        {r.question_ids.map(posOf).filter(Boolean).sort((a, b) => a - b).join(", ")}
                      </span>
                    )}
                  </span>
                </Frame>
              </li>
            ))}
          </ol>
        ) : s.priority_fixes.length > 0 ? (
          <ul className="space-y-2">
            {s.priority_fixes.map((f, i) => (
              <li key={i} className="border-l-2 border-neon pl-4 leading-relaxed">
                {f}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-dim">No recommendations were produced for this interview.</p>
        )}
      </section>

      <section aria-labelledby="breakdown" className="space-y-3">
        <h2 id="breakdown" className="font-pixel text-xl">
          Answer by answer
        </h2>
        {session.questions.map((q, i) => (
          <QuestionDetails key={q.id} q={q} n={i + 1} best={q.id === s.best_question_id} weakest={q.id === s.weakest_question_id} />
        ))}
      </section>

      <div className="flex flex-wrap gap-3 border-t border-line pt-8">
        <Button glow onClick={() => go(`/setup/${session.mode}`)}>
          Play again
        </Button>
        <Button variant="secondary" onClick={() => go("/history")}>
          See my progress
        </Button>
      </div>
    </div>
  );
}

function QuestionDetails({ q, n, best, weakest }) {
  const ev = q.answer?.evaluation;
  return (
    <details className="group">
      <summary className="px flex items-center gap-3 bg-panel px-4 py-3 hover:bg-panel-2">
        <span className="caret inline-block text-dim">▸</span>
        <span className="w-6 shrink-0 font-pixel text-dim">{n}</span>
        {/* basis-40: on narrow screens the tags wrap below the text instead of squeezing it to "C…" */}
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1">
          <span className="min-w-0 max-w-full flex-1 basis-40 truncate">{q.text}</span>
          {q.kind === "follow_up" && <Tag tone="dim">Follow-up</Tag>}
          {best && <Tag tone="neon">Best</Tag>}
          {weakest && !best && <Tag tone="coral">Weakest</Tag>}
        </span>
        <span className="w-10 shrink-0 text-right font-pixel tabular-nums text-neon">{ev ? ev.average.toFixed(1) : "–"}</span>
      </summary>
      <div className="space-y-5 px-1 pt-5 pb-8 sm:px-4">
        <p className="leading-relaxed text-fg">{q.text}</p>
        {q.answer ? (
          <>
            <div>
              <div className="mb-1 text-sm text-dim">Your answer</div>
              <p className="whitespace-pre-wrap border-l-2 border-line pl-4 leading-relaxed text-fg/90">{q.answer.text}</p>
            </div>
            {ev ? <EvaluationPanel ev={ev} animate={false} /> : <p className="text-dim">No score stored for this answer.</p>}
          </>
        ) : (
          <p className="text-dim">Not answered.</p>
        )}
      </div>
    </details>
  );
}
