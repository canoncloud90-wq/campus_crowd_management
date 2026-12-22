// Single place that knows the backend URL and the auth token.
import axios from "axios";

export const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
export const WS_URL = API_URL.replace(/^http/, "ws");

const TOKEN_KEY = "ccms_token";
export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY));

export const api = axios.create({ baseURL: `${API_URL}/api`, timeout: 15000 });

api.interceptors.request.use((cfg) => {
  const t = getToken();
  if (t) cfg.headers.Authorization = `Bearer ${t}`;
  return cfg;
});

api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err.response?.status === 401 && !err.config.url.includes("/auth/login")) {
      setToken(null);
      window.dispatchEvent(new Event("ccms:logout"));
    }
    return Promise.reject(err);
  }
);

/** Turn any axios error into one readable sentence. */
export function errorMessage(err) {
  if (!err) return "";
  if (!err.response) return `Can't reach the backend at ${API_URL}. Start it with "uvicorn app.main:app --port 8000".`;
  const d = err.response.data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ");
  return `Request failed (${err.response.status}).`;
}

// ---- endpoint helpers (the API contract) ----
export const Auth = {
  login: (username, password) => api.post("/auth/login", { username, password }).then((r) => r.data),
  me: () => api.get("/auth/me").then((r) => r.data),
};
export const Health = () => api.get("/health").then((r) => r.data);
export const Stats = { dashboard: () => api.get("/stats/dashboard").then((r) => r.data) };
export const Monitoring = {
  upload: (file, onProgress) => {
    const fd = new FormData();
    fd.append("file", file);
    return api
      .post("/uploads", fd, { timeout: 0, onUploadProgress: (e) => onProgress?.(e.total ? e.loaded / e.total : 0) })
      .then((r) => r.data);
  },
  start: (body) => api.post("/monitoring/start", body).then((r) => r.data),
  stop: () => api.post("/monitoring/stop").then((r) => r.data),
  sessions: (limit = 50) => api.get("/monitoring/sessions", { params: { limit } }).then((r) => r.data),
  streamUrl: () => `${API_URL}/api/monitoring/stream?token=${encodeURIComponent(getToken() || "")}&t=${Date.now()}`,
};
export const Logs = {
  list: (params) => api.get("/logs", { params }).then((r) => r.data),
  exportUrl: (params) => withToken(`${API_URL}/api/logs/export`, params),
};
export const Alerts = {
  list: (params) => api.get("/alerts", { params }).then((r) => r.data),
  ack: (id) => api.post(`/alerts/${id}/acknowledge`).then((r) => r.data),
  ackAll: () => api.post("/alerts/acknowledge-all").then((r) => r.data),
  exportUrl: () => withToken(`${API_URL}/api/alerts/export`, {}),
};
export const Analytics = {
  live: (seconds = 60) => api.get("/analytics/live", { params: { seconds } }).then((r) => r.data),
  history: (params) => api.get("/analytics/history", { params }).then((r) => r.data),
  summary: () => api.get("/analytics/summary").then((r) => r.data),
};
export const SettingsApi = {
  get: () => api.get("/settings").then((r) => r.data),
  update: (patch) => api.put("/settings", patch).then((r) => r.data),
};

function withToken(url, params) {
  const q = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => v !== "" && v != null && q.set(k, v));
  q.set("token", getToken() || "");
  return `${url}?${q}`;
}
