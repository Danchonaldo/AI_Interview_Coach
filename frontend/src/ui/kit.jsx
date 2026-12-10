// Small building blocks shared by the screens. Pixel corners come from the .px class in index.css.
import { Interviewer } from "./sprites.jsx";

export const CRITERIA = [
  { key: "relevance", label: "Relevance", hint: "Answers the question that was asked" },
  { key: "structure", label: "Structure", hint: "Situation, task, action, result in order" },
  { key: "specificity", label: "Specificity", hint: "Concrete facts, numbers, your own role" },
];

export function cx(...parts) {
  return parts.filter(Boolean).join(" ");
}

// A framed surface: outer layer is the frame colour, inner layer the fill.
export function Frame({ children, tone = "line", className = "", innerClassName = "", as: Tag = "div", ...rest }) {
  const frame = { line: "var(--color-line)", neon: "var(--color-neon)", coral: "var(--color-coral)", dim: "var(--color-neon-deep)" }[tone];
  return (
    <Tag className={cx("px px-frame block", className)} style={{ "--frame": frame }} {...rest}>
      <span className={cx("px block h-full bg-panel", innerClassName)}>{children}</span>
    </Tag>
  );
}

const BTN = {
  primary: "bg-neon text-ink hover:bg-[#8dffad] disabled:bg-neon-deep disabled:text-ink/70",
  secondary: "bg-panel-2 text-fg hover:bg-line disabled:text-dim",
  ghost: "bg-transparent text-dim hover:text-fg disabled:opacity-50",
  danger: "bg-coral text-ink hover:bg-[#ff8b7e] disabled:bg-[#7a3a33] disabled:text-ink/70",
};

export function Button({ variant = "primary", size = "md", glow = false, className = "", children, ...rest }) {
  const sizes = { sm: "px-3 py-1.5 text-sm", md: "px-5 py-2.5 text-base", lg: "px-6 py-3.5 text-lg" };
  return (
    <span className={cx("focus-wrap inline-flex", glow && !rest.disabled && (glow === "coral" ? "glow-coral" : "glow"))}>
      <button
        type="button"
        className={cx(
          "px press inline-flex items-center justify-center gap-2 font-pixel font-semibold tracking-wide disabled:cursor-not-allowed",
          BTN[variant],
          sizes[size],
          className,
        )}
        {...rest}
      >
        {children}
      </button>
    </span>
  );
}

// One-of-N choice drawn as a row of pixel tiles (radio group semantics).
export function Segmented({ label, value, options, onChange, disabled = false }) {
  return (
    <fieldset disabled={disabled}>
      <legend className="mb-2 text-sm text-dim">{label}</legend>
      <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={label}>
        {options.map((o) => {
          const on = o.value === value;
          return (
            <span key={o.value} className="focus-wrap inline-flex">
              <button
                type="button"
                role="radio"
                aria-checked={on}
                onClick={() => onChange(o.value)}
                className={cx(
                  "px px-sm press px-4 py-2 text-sm",
                  on ? "bg-neon text-ink font-semibold" : "bg-panel-2 text-fg hover:bg-line",
                )}
              >
                {o.label}
              </button>
            </span>
          );
        })}
      </div>
    </fieldset>
  );
}

export function MockBadge({ show = true, title = "Mock AI: canned answers for testing, not a real assessment" }) {
  if (!show) return null;
  return (
    <span title={title} className="px px-sm inline-flex shrink-0 items-center whitespace-nowrap bg-amber px-2 py-0.5 font-pixel text-xs text-ink">
      Mock AI
    </span>
  );
}

export function Tag({ children, tone = "neon" }) {
  const tones = {
    neon: "bg-neon-deep/60 text-neon",
    coral: "bg-coral/15 text-coral",
    dim: "bg-panel-2 text-dim",
  };
  return <span className={cx("px px-sm inline-flex items-center px-2 py-0.5 text-xs", tones[tone])}>{children}</span>;
}

// Score as five pixel blocks; filled blocks light up one after another when `animate` is set.
export function Blocks({ value, max = 5, animate = false, baseDelay = 0, size = "md" }) {
  const v = Math.max(0, Math.min(max, value ?? 0));
  const dims = size === "lg" ? "h-4 w-7 sm:w-9" : "h-3 w-5 sm:w-6";
  return (
    <span className="inline-flex gap-1" aria-hidden="true">
      {Array.from({ length: max }, (_, i) => {
        const fill = Math.max(0, Math.min(1, v - i)); // partial last block for averages
        return (
          <span key={i} className={cx("relative overflow-hidden bg-line", dims)}>
            {fill > 0 && (
              <span
                className={cx("absolute inset-y-0 left-0 bg-neon", animate && "block-on")}
                style={{ width: `${fill * 100}%`, "--delay": `${baseDelay + i * 60}ms` }}
              />
            )}
          </span>
        );
      })}
    </span>
  );
}

export function StatRow({ label, hint, value, animate, baseDelay, digits = 0 }) {
  const shown = value == null ? "–" : digits ? value.toFixed(digits) : String(value);
  return (
    <div className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 sm:grid-cols-[9rem_1fr_auto]">
      <div>
        <div className="text-sm text-fg">{label}</div>
        {hint && <div className="text-xs text-dim sm:hidden">{hint}</div>}
      </div>
      <div className="order-3 col-span-2 sm:order-none sm:col-span-1">
        <Blocks value={value} animate={animate} baseDelay={baseDelay} />
      </div>
      <div className="font-pixel text-lg tabular-nums" aria-label={`${label} ${shown} out of 5`}>
        {shown}
        <span className="font-sans text-sm text-dim">/5</span>
      </div>
    </div>
  );
}

// Errors explain what happened and what to do; AI rate limits carry the wait time.
export function ErrorNote({ error, onRetry, retryLabel = "Try again" }) {
  if (!error) return null;
  const msg = describeError(error);
  return (
    <div role="alert" className="px px-sm flex flex-wrap items-center gap-3 bg-coral/12 px-4 py-3 text-sm text-coral">
      <span className="flex-1">{msg}</span>
      {error.code === "NOT_FOUND" ? (
        <a href="#/" className="text-fg underline underline-offset-4">
          Go home
        </a>
      ) : (
        onRetry && (
          <Button variant="secondary" size="sm" onClick={onRetry}>
            {retryLabel}
          </Button>
        )
      )}
    </div>
  );
}

export function describeError(e) {
  if (!e) return "";
  switch (e.code) {
    case "NETWORK_ERROR":
      return "Can't reach the server. Start the backend and try again.";
    case "AI_RATE_LIMITED": {
      const who = e.voice ? "Speech recognition" : "The AI";
      return e.retryAfter
        ? `${who} is at its free-plan limit. Wait about ${Math.ceil(e.retryAfter)} s and try again.`
        : `${who} is at its free-plan limit. Wait a minute and try again.`;
    }
    case "AI_TIMEOUT":
      return "The AI took too long to answer. Try again.";
    case "AI_BAD_OUTPUT":
    case "AI_UPSTREAM_ERROR":
      return "The AI returned an unusable reply. Your answer is kept; try again.";
    case "AI_NOT_CONFIGURED":
      return e.voice
        ? "Speech recognition isn't set up on the server. Type your answer instead."
        : "No AI provider is configured on the server. Set it in backend/.env.";
    case "MIC_DENIED":
      return "Microphone access is blocked. Allow it in the browser's site settings, or type your answer.";
    case "MIC_NOT_FOUND":
      return "No microphone found. Connect one, or type your answer.";
    case "MIC_BUSY":
      return "The microphone is in use by another app. Close it and try again.";
    case "MIC_FAILED":
      return "The microphone could not start. Try again, or type your answer.";
    case "VOICE_UNSUPPORTED":
      return "This browser can't record audio. Type your answer instead.";
    case "VOICE_INSECURE":
      return "Recording needs a secure page (https or localhost). Type your answer instead.";
    case "TOO_SHORT":
      return "That recording was too short. Press Record, speak, then press Stop.";
    case "NO_SPEECH":
    case "EMPTY_AUDIO":
      return "No speech was heard. Check the microphone and try again.";
    case "AUDIO_TOO_LONG":
      return "The recording is too long. Keep a voice answer under 2 minutes.";
    case "FILE_TOO_LARGE":
      return "That file is too large. Use a PDF up to 2 MB.";
    case "UNSUPPORTED_MEDIA_TYPE":
      return "Only PDF resumes are supported.";
    case "RESUME_NO_TEXT":
      return "No text found in that PDF (it may be a scan). Try a text-based PDF.";
    case "RESUME_TOO_LONG":
      return e.message || "The resume is too long. Use up to 4 pages.";
    case "NOT_FOUND":
      return "Not found. It may have been deleted.";
    default:
      return e.message || "Something went wrong.";
  }
}

// Full-width waiting state with the interviewer thinking.
export function Thinking({ text, boss = false }) {
  return (
    <div className="flex flex-col items-center gap-4 py-16 text-center" role="status" aria-live="polite">
      <Interviewer thinking={!boss} boss={boss} />
      <p className="font-pixel text-lg text-dim">{text}</p>
    </div>
  );
}

export function ScreenTitle({ children, sub }) {
  return (
    <div className="mb-8">
      <h1 className="font-pixel text-3xl leading-tight text-fg sm:text-4xl">{children}</h1>
      {sub && <p className="mt-2 max-w-prose text-dim">{sub}</p>}
    </div>
  );
}
