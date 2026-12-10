import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { MODE_LABEL, go } from "../lib.js";
import { Button, ErrorNote, Frame, MockBadge, Segmented, Tag, Thinking, cx } from "../ui/kit.jsx";
import { MAPS, Sprite } from "../ui/sprites.jsx";

const LEVEL_LABEL = { intern: "Intern", junior: "Junior" };
const LANG_LABEL = { en: "English", ru: "Русский" };

export default function Setup({ mode: initialMode }) {
  const [meta, setMeta] = useState(null);
  const [metaError, setMetaError] = useState(null);
  const [mode, setMode] = useState(initialMode);
  const [role, setRole] = useState(null);
  const [level, setLevel] = useState("intern");
  const [language, setLanguage] = useState("en");
  const [count, setCount] = useState(7);
  const [resume, setResume] = useState(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState(null);

  const loadMeta = () => {
    setMetaError(null);
    api
      .meta()
      .then((m) => {
        setMeta(m);
        setRole((r) => r ?? m.professions[0]?.id ?? null);
        setLevel((l) => (m.levels.includes(l) ? l : m.levels[0]));
        setCount(m.limits.num_questions.default);
      })
      .catch(setMetaError);
  };
  useEffect(loadMeta, []);
  useEffect(() => setMode(initialMode), [initialMode]);

  const start = async () => {
    setStarting(true);
    setError(null);
    try {
      const s = await api.createSession({
        role,
        level,
        language,
        num_questions: count,
        mode,
        resume_id: resume?.id ?? null,
      });
      go(`/interview/${s.id}`);
    } catch (e) {
      setError(e);
      setStarting(false);
    }
  };

  if (metaError) return <ErrorNote error={metaError} onRetry={loadMeta} />;
  if (!meta) return <Thinking text="Loading options" />;
  if (starting)
    return <Thinking boss={mode === "simulation"} text={resume ? "Reading your resume and preparing questions" : "Preparing your questions"} />;

  const { min, max } = meta.limits.num_questions;
  const boss = mode === "simulation";

  return (
    <div className="space-y-10">
      <div className="flex items-center gap-5">
        <Sprite map={boss ? MAPS.SKULL : MAPS.SWORD} scale={5} />
        <div>
          <h1 className={cx("font-pixel text-3xl sm:text-4xl", boss ? "text-coral" : "text-neon")}>{MODE_LABEL[mode]}</h1>
          <p className="mt-1 text-dim">
            {boss
              ? "One answer per question, no hints. You see your scores after the last one."
              : "Get a score and a fix after each answer, then try again or move on."}
          </p>
        </div>
      </div>

      <Segmented
        label="Mode"
        value={mode}
        onChange={(m) => {
          setMode(m);
          window.history.replaceState(null, "", `#/setup/${m}`);
        }}
        options={meta.modes.map((m) => ({ value: m, label: MODE_LABEL[m] ?? m }))}
      />

      <fieldset>
        <legend className="mb-2 text-sm text-dim">Profession</legend>
        <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Profession">
          {meta.professions.map((p) => {
            const on = p.id === role;
            return (
              <span key={p.id} className="focus-wrap block">
                <button
                  type="button"
                  role="radio"
                  aria-checked={on}
                  onClick={() => setRole(p.id)}
                  className={cx(
                    "px press w-full px-4 py-4 text-left",
                    on ? "bg-neon text-ink" : "bg-panel text-fg hover:bg-panel-2",
                  )}
                >
                  <span className="block font-pixel text-lg">{p.label.en}</span>
                  <span className={cx("block text-xs", on ? "text-ink/70" : "text-dim")}>{p.label.ru}</span>
                </button>
              </span>
            );
          })}
        </div>
      </fieldset>

      <div className="grid gap-8 sm:grid-cols-3">
        <Segmented
          label="Level"
          value={level}
          onChange={setLevel}
          options={meta.levels.map((l) => ({ value: l, label: LEVEL_LABEL[l] ?? l }))}
        />
        <Segmented
          label="Interview language"
          value={language}
          onChange={setLanguage}
          options={meta.languages.map((l) => ({ value: l, label: LANG_LABEL[l] ?? l }))}
        />
        <Stepper label="Questions" value={count} min={min} max={max} onChange={setCount} />
      </div>

      <ResumeBox resume={resume} setResume={setResume} language={language} limits={meta.limits} />

      <div className="space-y-4 border-t border-line pt-8">
        <ErrorNote error={error} onRetry={start} />
        <Button size="lg" variant={boss ? "danger" : "primary"} glow={boss ? "coral" : true} onClick={start} disabled={!role}>
          {boss ? "Start the boss interview" : "Start training"}
        </Button>
        <p className="text-sm text-dim">
          {count} questions{resume ? " built around your resume" : ""}. The interviewer may add up to{" "}
          {meta.limits.max_follow_ups} follow-up questions when an answer needs a detail.
        </p>
      </div>
    </div>
  );
}

function Stepper({ label, value, min, max, onChange }) {
  return (
    <div>
      <div className="mb-2 text-sm text-dim" id="q-count">
        {label}
      </div>
      <div className="flex items-center gap-2" role="group" aria-labelledby="q-count">
        <Button variant="secondary" size="sm" onClick={() => onChange(value - 1)} disabled={value <= min} aria-label="Fewer questions">
          −
        </Button>
        <output className="w-8 text-center font-pixel text-2xl tabular-nums" aria-live="polite">
          {value}
        </output>
        <Button variant="secondary" size="sm" onClick={() => onChange(value + 1)} disabled={value >= max} aria-label="More questions">
          +
        </Button>
      </div>
    </div>
  );
}

const PII_LABEL = { email: "email", phone: "phone", link: "links", date: "dates", id_number: "ID numbers", labeled_field: "personal fields", name: "name" };

function ResumeBox({ resume, setResume, language, limits }) {
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [dragOver, setDragOver] = useState(false);

  const upload = async (file) => {
    if (!file) return;
    setError(null);
    setBusy(true);
    try {
      setResume(await api.uploadResume(file, language));
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  };

  const remove = async () => {
    const id = resume.id;
    setResume(null);
    try {
      await api.deleteResume(id);
    } catch {
      /* the session no longer refers to it either way */
    }
  };

  if (resume) {
    const p = resume.profile;
    return (
      <Frame tone="dim" innerClassName="space-y-4 p-5">
        <div className="flex flex-wrap items-center gap-3">
          <Sprite map={MAPS.PAGE} scale={3} />
          <span className="font-pixel text-lg">Resume added</span>
          <MockBadge show={resume.is_mock} />
          <span className="ml-auto">
            <Button variant="ghost" size="sm" onClick={remove}>
              Remove
            </Button>
          </span>
        </div>
        <p className="text-sm text-dim">
          {resume.pages} {resume.pages === 1 ? "page" : "pages"} read.{" "}
          {resume.pii_found.length
            ? `Hidden before anything was sent to the AI: ${resume.pii_found.map((k) => PII_LABEL[k] ?? k).join(", ")}.`
            : "No contact details found to hide."}
        </p>
        {p.projects.length > 0 && (
          <div>
            <div className="mb-2 text-sm text-dim">Projects the interviewer will ask about</div>
            <ul className="space-y-1">
              {p.projects.map((pr) => (
                <li key={pr.name} className="text-sm">
                  <span className="text-neon">{pr.name}</span>
                  {pr.stack.length > 0 && <span className="text-dim"> ({pr.stack.slice(0, 4).join(", ")})</span>}
                </li>
              ))}
            </ul>
          </div>
        )}
        {p.skills.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {p.skills.slice(0, 14).map((s) => (
              <Tag key={s} tone="dim">
                {s}
              </Tag>
            ))}
          </div>
        )}
        {p.projects.length === 0 && p.skills.length === 0 && (
          <p className="text-sm text-amber">No skills or projects recognised, so questions will be general.</p>
        )}
        <details>
          <summary className="flex items-center gap-2 text-sm text-dim hover:text-fg">
            <span className="caret inline-block">▸</span> What the AI sees
          </summary>
          <pre className="mt-3 max-h-56 overflow-auto whitespace-pre-wrap bg-ink p-3 font-sans text-xs text-dim">
            {resume.masked_preview}
          </pre>
        </details>
      </Frame>
    );
  }

  return (
    <div>
      <div className="mb-2 text-sm text-dim">Resume (optional)</div>
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          upload(e.dataTransfer.files?.[0]);
        }}
        className={cx(
          "focus-wrap flex cursor-pointer items-center gap-4 border-2 border-dashed px-5 py-5 transition-colors",
          dragOver ? "border-neon bg-neon-deep/20" : "border-line hover:border-dim",
          busy && "pointer-events-none opacity-60",
        )}
      >
        <input
          ref={input}
          type="file"
          accept="application/pdf,.pdf"
          className="sr-only"
          onChange={(e) => upload(e.target.files?.[0])}
          disabled={busy}
        />
        <Sprite map={MAPS.PAGE} scale={3} />
        <span className="text-sm">
          {busy ? (
            <span role="status">Reading the PDF and hiding contact details…</span>
          ) : (
            <>
              <span className="text-fg">Add a PDF resume</span>
              <span className="block text-dim">
                Questions will be about your projects. Up to {limits.resume_max_mb} MB, {limits.resume_max_pages} pages.
                Contacts are hidden before the AI sees it.
              </span>
            </>
          )}
        </span>
      </label>
      {error && (
        <div className="mt-3">
          <ErrorNote error={error} />
        </div>
      )}
    </div>
  );
}
