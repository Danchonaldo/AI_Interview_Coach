// Voice answers in the browser: microphone recording (MediaRecorder) and reading questions aloud
// (SpeechSynthesis). Audio lives in memory only until it is recognised; nothing is saved.
import { useEffect, useRef, useState } from "react";

// First format the browser can record. Chrome/Edge/Firefox: webm or ogg (opus); Safari: mp4.
const RECORD_TYPES = ["audio/webm;codecs=opus", "audio/ogg;codecs=opus", "audio/mp4", "audio/webm"];
export const MIN_SECONDS = 0.8;
// Loudest level (RMS, 0..1) below which a recording is treated as silent and not sent: about
// -50 dBFS, i.e. a muted or dead microphone. Speech is far louder; this only saves a billed call.
export const SILENCE_RMS = 0.003;

export class VoiceError extends Error {
  constructor(code, { retryAfter = null, message = "" } = {}) {
    super(message || code);
    this.code = code;
    this.retryAfter = retryAfter;
    this.voice = true;
  }
}

// "ok" | "insecure" (needs https or localhost) | "none" (no recording API)
export function voiceSupport() {
  if (typeof window === "undefined") return "none";
  if (!window.isSecureContext) return "insecure";
  if (!navigator.mediaDevices?.getUserMedia || typeof window.MediaRecorder === "undefined") return "none";
  return "ok";
}

function micError(e) {
  switch (e?.name) {
    case "NotAllowedError":
    case "SecurityError":
      return new VoiceError("MIC_DENIED");
    case "NotFoundError":
    case "OverconstrainedError":
      return new VoiceError("MIC_NOT_FOUND");
    case "NotReadableError":
    case "AbortError":
      return new VoiceError("MIC_BUSY");
    default:
      return new VoiceError("MIC_FAILED");
  }
}

export function extensionFor(type) {
  const t = (type || "").split(";")[0];
  return { "audio/ogg": "ogg", "audio/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav" }[t] ?? "webm";
}

// Measures the loudest moment of a stream. Returns null where the level can't be measured.
function levelMeter(stream) {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    const ctx = new Ctx();
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 2048;
    ctx.createMediaStreamSource(stream).connect(analyser);
    const buf = new Float32Array(analyser.fftSize);
    let peak = 0;
    if (ctx.state !== "running") ctx.resume().catch(() => {});
    return {
      sample() {
        if (ctx.state !== "running") return;
        analyser.getFloatTimeDomainData(buf);
        let sum = 0;
        for (const v of buf) sum += v * v;
        peak = Math.max(peak, Math.sqrt(sum / buf.length));
      },
      // Unknown (null) if the audio graph never ran: then the recording is sent anyway.
      close() {
        const result = ctx.state === "running" ? peak : null;
        ctx.close().catch(() => {});
        return result;
      },
    };
  } catch {
    return null;
  }
}

// Records one answer at a time. onDone(blob, seconds, peak) runs when recording stops (button or limit);
// cancel() and unmounting drop the audio and release the microphone without calling it.
export function useRecorder({ maxSeconds = 120, onDone }) {
  const [state, setState] = useState("idle"); // idle | asking | recording
  const [seconds, setSeconds] = useState(0);
  const cur = useRef(null);
  const alive = useRef(true);
  const done = useRef(onDone);
  done.current = onDone;

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      cancel();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const start = async () => {
    if (cur.current || state !== "idle") return;
    setState("asking");
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 },
      });
    } catch (e) {
      if (alive.current) setState("idle");
      throw micError(e);
    }
    if (!alive.current) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    const type = RECORD_TYPES.find((t) => MediaRecorder.isTypeSupported?.(t));
    let recorder;
    try {
      // 32 kbps is plenty for speech (Whisper works at 16 kHz): 2 minutes stay near 0.5 MB, so the
      // upload is quick on a phone and the server keeps it in memory (it spools files over 1 MB).
      recorder = new MediaRecorder(stream, { ...(type ? { mimeType: type } : {}), audioBitsPerSecond: 32000 });
    } catch {
      stream.getTracks().forEach((t) => t.stop());
      setState("idle");
      throw new VoiceError("VOICE_UNSUPPORTED");
    }
    const r = { recorder, stream, chunks: [], started: performance.now(), cancelled: false, meter: levelMeter(stream) };
    recorder.ondataavailable = (e) => e.data?.size && r.chunks.push(e.data);
    recorder.onstop = () => {
      clearInterval(r.timer);
      const peak = r.meter ? r.meter.close() : null;
      r.stream.getTracks().forEach((t) => t.stop()); // the browser's mic indicator goes off
      const secs = (performance.now() - r.started) / 1000;
      const blob = r.cancelled ? null : new Blob(r.chunks, { type: recorder.mimeType || type || "audio/webm" });
      r.chunks = [];
      cur.current = null;
      if (!alive.current) return;
      setState("idle");
      if (blob) done.current?.(blob, secs, peak);
    };
    r.timer = setInterval(() => {
      r.meter?.sample();
      const s = (performance.now() - r.started) / 1000;
      setSeconds(s);
      if (s >= maxSeconds && recorder.state === "recording") recorder.stop();
    }, 100);
    cur.current = r;
    setSeconds(0);
    recorder.start(1000);
    setState("recording");
  };

  const stop = () => {
    const r = cur.current;
    if (r && r.recorder.state === "recording") r.recorder.stop();
  };

  const cancel = () => {
    const r = cur.current;
    if (!r) return;
    r.cancelled = true;
    if (r.recorder.state === "recording") r.recorder.stop();
    else {
      clearInterval(r.timer);
      r.meter?.close();
      r.stream.getTracks().forEach((t) => t.stop());
      cur.current = null;
    }
  };

  return { state, seconds, start, stop, cancel };
}

// Reads text aloud with a browser voice for the interview language. Prefers voices that run on
// the device (Chrome's "Google ..." voices send the text to Google).
export function useSpeech(lang) {
  const synth = typeof window !== "undefined" ? window.speechSynthesis : undefined;
  const [voice, setVoice] = useState(null);
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    if (!synth) return;
    const pick = () => {
      const want = lang === "ru" ? "ru" : "en";
      const all = synth.getVoices().filter((v) => v.lang.toLowerCase().replace("_", "-").startsWith(want));
      const rank = (v) => (v.localService ? 0 : 2) + (want === "en" && !/en-us/i.test(v.lang) ? 1 : 0);
      setVoice(all.sort((a, b) => rank(a) - rank(b))[0] ?? null);
    };
    pick();
    synth.addEventListener?.("voiceschanged", pick);
    return () => {
      synth.removeEventListener?.("voiceschanged", pick);
      synth.cancel();
    };
  }, [synth, lang]);

  const speak = (text) => {
    if (!synth || !voice) return;
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice;
    u.lang = voice.lang;
    u.onend = u.onerror = () => setSpeaking(false);
    setSpeaking(true);
    synth.speak(u);
  };
  const stop = () => {
    synth?.cancel();
    setSpeaking(false);
  };

  return { available: Boolean(voice), speaking, speak, stop };
}

export function formatClock(s) {
  const t = Math.max(0, Math.floor(s));
  return `${Math.floor(t / 60)}:${String(t % 60).padStart(2, "0")}`;
}
