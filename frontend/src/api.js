// Thin client for the FastAPI backend (proxied at /api by Vite). No secrets here.
// Shapes follow docs/API_CONTRACT.md. Every error becomes an ApiError with the backend's `code`.
const BASE = import.meta.env.VITE_API_BASE || "/api";

export class ApiError extends Error {
  constructor(message, { status = 0, code = "NETWORK_ERROR", retryAfter = null } = {}) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

async function request(path, { json, form, method = "GET" } = {}) {
  const init = { method, headers: {} };
  if (json !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(json);
  } else if (form) {
    init.body = form; // the browser sets the multipart boundary
  }
  let res;
  try {
    res = await fetch(BASE + path, init);
  } catch {
    throw new ApiError("The server is not reachable. Check that the backend is running.");
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    // The dev proxy answers 502/503/504 without our JSON body when the backend is down.
    if (data === null && res.status >= 502 && res.status <= 504) {
      throw new ApiError("The server is not reachable. Check that the backend is running.", { status: res.status });
    }
    const detail = data?.detail;
    const message = Array.isArray(detail)
      ? detail.map((d) => d.msg).join("; ")
      : detail || `Request failed (${res.status})`;
    throw new ApiError(message, {
      status: res.status,
      code: data?.code || `HTTP_${res.status}`,
      retryAfter: data?.retry_after_seconds ?? null,
    });
  }
  return data;
}

export const api = {
  health: () => request("/health"),
  meta: () => request("/meta"),
  progress: () => request("/progress"),
  uploadResume: (file, language) => {
    const form = new FormData();
    form.append("file", file);
    if (language) form.append("language", language);
    return request("/resumes", { method: "POST", form });
  },
  deleteResume: (id) => request(`/resumes/${id}`, { method: "DELETE" }),
  createSession: (body) => request("/sessions", { method: "POST", json: body }),
  getSession: (id) => request(`/sessions/${id}`),
  listSessions: () => request("/sessions"),
  submitAnswer: (questionId, text, inputType = "text") =>
    request(`/questions/${questionId}/answers`, { method: "POST", json: { text, input_type: inputType } }),
  // Recognises one recording; the server keeps nothing. The question helps with technical terms.
  transcribe: (blob, filename, language, questionId) => {
    const form = new FormData();
    form.append("file", blob, filename);
    form.append("language", language);
    if (questionId) form.append("question_id", String(questionId));
    return request("/transcriptions", { method: "POST", form });
  },
  finish: (id) => request(`/sessions/${id}/finish`, { method: "POST" }),
};
