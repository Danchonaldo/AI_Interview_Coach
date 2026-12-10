import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { MODE_LABEL, go } from "../lib.js";
import { Button, CRITERIA, ErrorNote, Frame, MockBadge, StatRow, Tag, Thinking, cx } from "../ui/kit.jsx";
import { Icon, Interviewer } from "../ui/sprites.jsx";
import { MIN_SECONDS, SILENCE_RMS, VoiceError, extensionFor, formatClock, useRecorder, useSpeech, voiceSupport } from "../voice.js";

const FALLBACK_MAX_CHARS = 5000; // backend AnswerCreate limit; /meta is the source when it loads
const FALLBACK_AUDIO_SECONDS = 120;
const INPUT_KEY = "skillquest.input"; // last chosen way of answering: text | voice
const SWITCH_TO_TEXT = ["MIC_DENIED", "MIC_NOT_FOUND", "VOICE_UNSUPPORTED", "VOICE_INSECURE", "AI_NOT_CONFIGURED"];

export default function Interview({ id, health }) {
  const [session, setSession] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [currentId, setCurrentId] = useState(null);
  const [drafts, setDrafts] = useState({});
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(null); // "answer" | "finish"
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState("");
  const [maxChars, setMaxChars] = useState(FALLBACK_MAX_CHARS);
  const [audioMax, setAudioMax] = useState(FALLBACK_AUDIO_SECONDS);
  const [inputMode, setInputMode] = useState(() =>
    localStorage.getItem(INPUT_KEY) === "voice" && voiceSupport() === "ok" ? "voice" : "text",
  );
  const [voiced, setVoiced] = useState({}); // question id -> the draft came from speech
  const [voiceRetry, setVoiceRetry] = useState(null); // re-sends the last recording after an error
  const speech = useSpeech(session?.language);

  const load = async (preferId) => {
    setLoadError(null);
    try {
      const s = await api.getSession(id);
      if (s.status === "finished") return go(`/results/${s.id}`);
      setSession(s);
      setCurrentId((cur) => preferId ?? cur ?? s.current_question_id ?? s.questions.at(-1)?.id);
      return s;
    } catch (e) {
      setLoadError(e);
    }
  };

  useEffect(() => {
    load();
    api
      .meta()
      .then((m) => {
        setMaxChars(m.limits.answer_max_chars ?? FALLBACK_MAX_CHARS);
        setAudioMax(m.limits.audio_max_seconds ?? FALLBACK_AUDIO_SECONDS);
      })
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  // On a phone the message sits below the answer box: bring a new one into view.
  useEffect(() => {
    if (!error) return;
    const smooth = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.querySelector("main [role=alert]")?.scrollIntoView({ block: "nearest", behavior: smooth ? "smooth" : "auto" });
  }, [error]);

  if (loadError) return <ErrorNote error={loadError} onRetry={() => load()} />;
  if (!session) return <Thinking text="Loading the interview" />;
  if (busy === "finish")
    return <Thinking boss={session.mode === "simulation"} text="Scoring the whole interview" />;

  const sim = session.mode === "simulation";
  const qs = session.questions;
  const q = qs.find((x) => x.id === currentId) ?? qs[0];
  const answered = qs.filter((x) => x.answer).length;
  const allDone = answered === qs.length;
  // A simulation only moves forward; once everything is answered, only finishing is left.
  const showFinishPanel = sim && allDone;
  const draft = drafts[q.id] ?? "";

  const submit = async () => {
    const text = draft.trim();
    if (!text || busy) return;
    speech.stop();
    setBusy("answer");
    setError(null);
    setNotice("");
    try {
      const res = await api.submitAnswer(q.id, text, voiced[q.id] ? "voice" : "text");
      const nextId = sim ? (res.next_question_id ?? q.id) : q.id;
      await load(nextId);
      setCurrentId(nextId);
      setEditing(false);
      setDrafts((d) => ({ ...d, [q.id]: "" }));
      setVoiced((v) => ({ ...v, [q.id]: false }));
      if (sim) window.scrollTo({ top: 0 });
      if (res.follow_up) setNotice("The interviewer added a follow-up question.");
      else if (sim) setNotice("Answer saved.");
    } catch (e) {
      if (e.code === "SESSION_FINISHED") return go(`/results/${session.id}`);
      if (e.code === "REANSWER_NOT_ALLOWED") {
        const s = await load();
        if (s) setCurrentId(s.current_question_id ?? q.id);
      }
      setError(e);
    } finally {
      setBusy(null);
    }
  };

  const finish = async () => {
    setBusy("finish");
    setError(null);
    try {
      await api.finish(session.id);
      go(`/results/${session.id}`);
    } catch (e) {
      setError(e);
      setBusy(null);
    }
  };

  const goTo = (qid) => {
    window.scrollTo({ top: 0 });
    setCurrentId(qid);
    setEditing(false);
    setError(null);
    setNotice("");
  };

  const pickMode = (m) => {
    if (m === "voice") {
      const support = voiceSupport();
      if (support !== "ok") return setError(new VoiceError(support === "insecure" ? "VOICE_INSECURE" : "VOICE_UNSUPPORTED"));
      if (health?.status === "ok" && health.stt_ready === false) return setError(new VoiceError("AI_NOT_CONFIGURED"));
    }
    if (error?.voice) setError(null);
    setVoiceRetry(null);
    setInputMode(m);
    localStorage.setItem(INPUT_KEY, m);
  };

  const voice = {
    lang: session.language,
    questionId: q.id,
    maxSeconds: audioMax,
    onStart: () => {
      speech.stop(); // the microphone would hear the question being read
      setError(null);
      setVoiceRetry(null);
      setNotice("");
    },
    onText: (text) => {
      setDrafts((d) => {
        const before = (d[q.id] ?? "").trimEnd();
        return { ...d, [q.id]: before ? `${before} ${text}` : text };
      });
      setVoiced((v) => ({ ...v, [q.id]: true }));
    },
    onError: (e, retry = null) => {
      setError(e);
      setVoiceRetry(() => retry);
    },
  };

  const errorAction = error?.voice
    ? voiceRetry
      ? { run: () => (setError(null), voiceRetry()), label: "Try again" }
      : inputMode === "voice" && SWITCH_TO_TEXT.includes(error.code)
        ? { run: () => pickMode("text"), label: "Type instead" }
        : null
    : error?.code?.startsWith("AI_")
      ? { run: submit, label: "Try again" }
      : null;

  const answering = !(q.answer && !sim && !editing);

  const nextUnanswered = () => {
    const after = qs.filter((x) => x.position > q.position && !x.answer);
    return (after[0] ?? qs.find((x) => !x.answer))?.id ?? null;
  };

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
        <a href="#/" className="text-dim hover:text-fg">
          Leave (progress is saved)
        </a>
        <span className="flex items-center gap-2">
          <Tag tone={sim ? "coral" : "neon"}>{MODE_LABEL[session.mode]}</Tag>
          <MockBadge show={session.is_mock} />
        </span>
      </div>

      <Segments session={session} currentId={q.id} onPick={sim ? null : goTo} />

      <p className="sr-only" aria-live="polite">
        {notice}
      </p>

      {showFinishPanel ? (
        <FinishPanel onFinish={finish} error={error} sim={sim} total={qs.length} />
      ) : (
        <>
          <QuestionCard
            key={q.id}
            q={q}
            qs={qs}
            sim={sim}
            thinking={busy === "answer"}
            speech={speech}
            autoRead={inputMode === "voice" && answering && !busy}
          />

          {notice && !busy && <p className="text-sm text-neon">{notice}</p>}

          {!answering ? (
            <Evaluated
              q={q}
              onRetry={() => {
                setDrafts((d) => ({ ...d, [q.id]: q.answer.text }));
                setVoiced((v) => ({ ...v, [q.id]: q.answer.input_type === "voice" }));
                setEditing(true);
                setNotice("");
              }}
              nextId={nextUnanswered()}
              onNext={goTo}
              onFinish={finish}
              allDone={allDone}
            />
          ) : (
            <AnswerBox
              key={`answer-${q.id}`}
              value={draft}
              onChange={(v) => setDrafts((d) => ({ ...d, [q.id]: v }))}
              onSubmit={submit}
              busy={busy === "answer"}
              sim={sim}
              maxChars={maxChars}
              onCancel={editing ? () => setEditing(false) : null}
              inputMode={inputMode}
              onMode={pickMode}
              voice={voice}
              category={q.category}
            />
          )}

          <ErrorNote error={error} onRetry={errorAction?.run} retryLabel={errorAction?.label} />

          {answered > 0 && !allDone && <EarlyFinish answered={answered} total={qs.length} onFinish={finish} />}
        </>
      )}
    </div>
  );
}

function Segments({ session, currentId, onPick }) {
  // Questions present when the screen opened; anything added later (a follow-up) animates in once.
  const initial = useRef(null);
  if (initial.current === null) initial.current = new Set(session.questions.map((q) => q.id));
  const known = initial.current;
  const qs = session.questions;
  const pos = qs.findIndex((x) => x.id === currentId) + 1;
  return (
    <div>
      <div className="mb-2 flex items-baseline justify-between text-sm">
        <span className="font-pixel text-fg">
          Question {pos} of {qs.length}
        </span>
        <span className="text-dim">
          {qs.filter((x) => x.answer).length} answered
          {session.max_follow_ups > 0 && `, ${session.follow_ups_used}/${session.max_follow_ups} follow-ups`}
        </span>
      </div>
      <ol className="flex items-end gap-1" aria-label="Questions">
        {qs.map((x, i) => {
          const isCur = x.id === currentId;
          const fu = x.kind === "follow_up";
          const fresh = known && !known.has(x.id);
          const label = `Question ${i + 1}${fu ? ", follow-up" : ""}${x.answer ? ", answered" : ""}${isCur ? ", current" : ""}`;
          const cls = cx(
            "block w-full",
            fu ? "h-2" : "h-3",
            x.answer ? "bg-neon" : isCur ? "bg-fg" : "bg-line",
            isCur && x.answer && "outline-2 outline-offset-2 outline-fg",
            fresh && "seg-in",
          );
          return (
            <li key={x.id} className={cx("min-w-0", fu ? "flex-[0.6]" : "flex-1")}>
              {onPick ? (
                <button type="button" onClick={() => onPick(x.id)} aria-label={label} aria-current={isCur ? "step" : undefined} className="block w-full py-2">
                  <span className={cls} />
                </button>
              ) : (
                <span className="block py-2" aria-label={label} role="img">
                  <span className={cls} />
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function QuestionCard({ q, qs, sim, thinking, speech, autoRead }) {
  // Voice mode reads each new question once; the speaker button reads it again on demand.
  const didRead = useRef(false);
  useEffect(() => {
    if (autoRead && speech.available && !didRead.current) {
      didRead.current = true;
      speech.speak(q.text);
    }
    return () => speech.stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoRead, speech.available]);
  const parentPos = q.parent_question_id ? qs.findIndex((x) => x.id === q.parent_question_id) + 1 : null;
  return (
    <section className="rise flex flex-col gap-5 sm:flex-row sm:items-start" aria-label="Question">
      <div className="shrink-0 sm:pt-2">
        <Interviewer boss={sim} thinking={thinking} scale={5} />
      </div>
      <Frame tone={sim ? "coral" : "neon"} className="flex-1" innerClassName="p-5 sm:p-6">
        {(q.kind === "follow_up" || q.project_ref) && (
          <span className="mb-3 flex flex-wrap gap-2">
            {q.kind === "follow_up" && <Tag tone="neon">Follow-up{parentPos ? ` to question ${parentPos}` : ""}</Tag>}
            {q.project_ref && <Tag tone="dim">From your resume: {q.project_ref}</Tag>}
          </span>
        )}
        <div className="flex items-start gap-3">
          <h2 className="flex-1 text-lg leading-relaxed text-fg sm:text-xl">{q.text}</h2>
          {speech.available && (
            <button
              type="button"
              onClick={() => (speech.speaking ? speech.stop() : speech.speak(q.text))}
              aria-label={speech.speaking ? "Stop reading" : "Read the question aloud"}
              title={speech.speaking ? "Stop reading" : "Read aloud"}
              className="press -mr-2 -mt-1 shrink-0 p-2 text-dim hover:text-neon"
            >
              <Icon name={speech.speaking ? "stop" : "speaker"} />
            </button>
          )}
        </div>
      </Frame>
    </section>
  );
}

function AnswerBox({ value, onChange, onSubmit, busy, sim, maxChars, onCancel, inputMode, onMode, voice, category }) {
  const ref = useRef(null);
  const [voiceBusy, setVoiceBusy] = useState(false); // recording or recognising
  const isVoice = inputMode === "voice";
  useEffect(() => {
    if (!isVoice && window.matchMedia("(pointer: fine)").matches) ref.current?.focus();
  }, [isVoice]);
  const over = value.length > maxChars;
  const locked = busy || voiceBusy;
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <label htmlFor="answer" className="text-sm text-dim">
          Your answer
        </label>
        <InputToggle value={inputMode} onChange={onMode} disabled={locked} />
      </div>
      <textarea
        id="answer"
        ref={ref}
        value={value}
        disabled={locked}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
            e.preventDefault();
            if (!over) onSubmit();
          }
        }}
        rows={8}
        placeholder={
          isVoice
            ? "Press Record and speak. Your words appear here, and you can edit them before sending."
            : category === "technical"
              ? "The short answer first, then how or why it works, then an example."
              : "Situation, your task, what you did, and what came of it."
        }
        className="px block w-full resize-y bg-panel p-4 text-base leading-relaxed text-fg placeholder:text-dim/70 focus:bg-panel-2 focus:outline-none disabled:opacity-60"
      />
      <div className="flex flex-wrap items-center gap-3">
        {isVoice && <VoiceControl {...voice} hasText={Boolean(value.trim())} disabled={busy} onBusy={setVoiceBusy} />}
        <Button
          variant={sim ? "danger" : "primary"}
          glow={(!isVoice || value.trim()) && (sim ? "coral" : true)}
          onClick={onSubmit}
          disabled={locked || !value.trim() || over}
        >
          {busy ? (sim ? "Saving" : "Scoring") : sim ? "Submit answer" : "Get feedback"}
        </Button>
        {onCancel && (
          <Button variant="ghost" onClick={onCancel} disabled={locked}>
            Keep the previous answer
          </Button>
        )}
        <span className={cx("ml-auto text-xs tabular-nums", over ? "text-coral" : "text-dim")}>
          {value.length}/{maxChars}
          <span className="hidden sm:inline">, Ctrl+Enter to send</span>
        </span>
      </div>
      {sim && <p className="text-xs text-dim">One try per question. Scores and feedback come after the last answer.</p>}
    </div>
  );
}

// Text or voice: a two-tile switch next to the answer label.
function InputToggle({ value, onChange, disabled }) {
  return (
    <div className="flex gap-1" role="radiogroup" aria-label="Answer by">
      {[
        { v: "text", label: "Text" },
        { v: "voice", label: "Voice", icon: "mic" },
      ].map((o) => {
        const on = value === o.v;
        return (
          <span key={o.v} className="focus-wrap inline-flex">
            <button
              type="button"
              role="radio"
              aria-checked={on}
              disabled={disabled}
              onClick={() => !on && onChange(o.v)}
              className={cx(
                "px px-sm press inline-flex items-center gap-1.5 px-3 py-1 text-xs disabled:opacity-50",
                on ? "bg-neon-deep text-neon" : "bg-panel-2 text-dim hover:text-fg",
              )}
            >
              {o.icon && <Icon name={o.icon} scale={1.5} />}
              {o.label}
            </button>
          </span>
        );
      })}
    </div>
  );
}

// Record, stop, recognise. The recording is sent once and then dropped; after an error it is kept
// in memory only so "Try again" can re-send it.
function VoiceControl({ lang, questionId, maxSeconds, hasText, disabled, onBusy, onStart, onText, onError }) {
  const [recognising, setRecognising] = useState(false);

  const send = async (blob) => {
    setRecognising(true);
    try {
      const res = await api.transcribe(blob, `answer.${extensionFor(blob.type)}`, lang, questionId);
      onText(res.text);
    } catch (e) {
      const err = e.code === "FILE_TOO_LARGE" ? new VoiceError("AUDIO_TOO_LONG") : Object.assign(e, { voice: true });
      const canRetry = !["NO_SPEECH", "EMPTY_AUDIO", "AUDIO_TOO_LONG", "UNSUPPORTED_MEDIA_TYPE"].includes(err.code);
      onError(err, canRetry ? () => send(blob) : null);
    } finally {
      setRecognising(false);
    }
  };

  const rec = useRecorder({
    maxSeconds,
    onDone: (blob, seconds, peak) => {
      if (seconds < MIN_SECONDS) return onError(new VoiceError("TOO_SHORT"));
      if (peak !== null && peak < SILENCE_RMS) return onError(new VoiceError("NO_SPEECH")); // nothing sent
      send(blob);
    },
  });
  const active = rec.state !== "idle" || recognising;
  useEffect(() => onBusy(active), [active, onBusy]);
  const status = rec.state === "recording" ? "Recording" : recognising ? "Recognising speech" : "";
  return (
    <>
      <span className="sr-only" aria-live="polite">
        {status}
      </span>
      <VoiceButton
        rec={rec}
        recognising={recognising}
        maxSeconds={maxSeconds}
        hasText={hasText}
        disabled={disabled}
        onRecord={() => {
          onStart();
          rec.start().catch((e) => onError(e));
        }}
      />
    </>
  );
}

function VoiceButton({ rec, recognising, maxSeconds, hasText, disabled, onRecord }) {
  if (rec.state === "recording")
    return (
      <>
        <Button variant="danger" onClick={rec.stop}>
          <Icon name="stop" scale={1.5} /> Stop
        </Button>
        <span className="flex items-center gap-2 text-sm tabular-nums text-coral" role="timer" aria-label="Recording time">
          <span className="dot block size-2 bg-coral" aria-hidden="true" />
          {formatClock(rec.seconds)} / {formatClock(maxSeconds)}
        </span>
      </>
    );
  if (recognising || rec.state === "asking")
    return (
      <Button variant="secondary" disabled>
        {recognising ? "Recognising" : "Waiting for the mic"}
      </Button>
    );
  return (
    <Button variant={hasText ? "secondary" : "primary"} glow={!hasText} disabled={disabled} onClick={onRecord}>
      <Icon name="mic" scale={1.5} /> {hasText ? "Record more" : "Record"}
    </Button>
  );
}

function Evaluated({ q, onRetry, nextId, onNext, onFinish, allDone }) {
  const ev = q.answer.evaluation;
  return (
    <div className="space-y-6">
      <details className="text-sm">
        <summary className="flex items-center gap-2 text-dim hover:text-fg">
          <span className="caret inline-block">▸</span> Your answer
        </summary>
        <p className="mt-2 whitespace-pre-wrap border-l-2 border-line pl-4 text-fg/90">{q.answer.text}</p>
      </details>

      {ev ? <EvaluationPanel ev={ev} /> : <p className="text-dim">No feedback stored for this answer.</p>}

      <div className="flex flex-wrap gap-3">
        {nextId ? (
          <Button glow onClick={() => onNext(nextId)}>
            Next question
          </Button>
        ) : allDone ? (
          <Button glow onClick={onFinish}>
            Finish and see results
          </Button>
        ) : null}
        <Button variant="secondary" onClick={onRetry}>
          Try this one again
        </Button>
      </div>
    </div>
  );
}

export function EvaluationPanel({ ev, animate = true }) {
  return (
    <div className="rise space-y-6">
      <div className="flex items-end gap-4">
        <span className="font-pixel text-6xl leading-none text-neon tabular-nums">{ev.average.toFixed(1)}</span>
        <span className="pb-1 text-dim">out of 5 for this answer</span>
        <span className="ml-auto pb-1">
          <MockBadge show={ev.is_mock} />
        </span>
      </div>
      <div className="space-y-3">
        {CRITERIA.map((c, i) => (
          <StatRow key={c.key} label={c.label} hint={c.hint} value={ev[c.key]} animate={animate} baseDelay={i * 120} />
        ))}
      </div>
      <Frame tone="dim" innerClassName="p-5">
        <div className="mb-1 font-pixel text-neon">Fix this first</div>
        <p className="leading-relaxed">{ev.top_fix}</p>
      </Frame>
      <p className="leading-relaxed text-fg/90">{ev.feedback}</p>
      <details>
        <summary className="flex items-center gap-2 text-sm text-dim hover:text-fg">
          <span className="caret inline-block">▸</span> A stronger version of your answer
        </summary>
        <p className="mt-3 whitespace-pre-wrap border-l-2 border-neon-deep pl-4 leading-relaxed text-fg/90">{ev.improved_answer}</p>
      </details>
    </div>
  );
}

function EarlyFinish({ answered, total, onFinish }) {
  const [confirm, setConfirm] = useState(false);
  return (
    <div className="border-t border-line pt-6 text-sm">
      {confirm ? (
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-fg">
            Finish now with {answered} of {total} answered? Unanswered questions won't be scored.
          </span>
          <Button variant="secondary" size="sm" onClick={onFinish}>
            Finish now
          </Button>
          <Button variant="ghost" size="sm" onClick={() => setConfirm(false)}>
            Keep going
          </Button>
        </div>
      ) : (
        <button type="button" onClick={() => setConfirm(true)} className="text-dim underline-offset-4 hover:text-fg hover:underline">
          Finish early
        </button>
      )}
    </div>
  );
}

function FinishPanel({ onFinish, error, sim, total }) {
  return (
    <section className="rise flex flex-col items-start gap-6 py-6">
      <Interviewer boss={sim} />
      <div>
        <h2 className="font-pixel text-3xl">All {total} answered.</h2>
        <p className="mt-2 text-dim">Finish to see your scores, feedback on each answer and what to work on next.</p>
      </div>
      <ErrorNote error={error} />
      <Button size="lg" variant={sim ? "danger" : "primary"} glow={sim ? "coral" : true} onClick={onFinish}>
        Finish and see results
      </Button>
    </section>
  );
}
