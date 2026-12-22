// Backend sends naive UTC timestamps (sometimes with "Z"). Normalise to Date.
export const toDate = (s) => (s ? new Date(/[zZ]|[+-]\d\d:\d\d$/.test(s) ? s : `${s}Z`) : null);

export const fmtTime = (s) => toDate(s)?.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }) ?? "—";
export const fmtDateTime = (s) =>
  toDate(s)?.toLocaleString([], { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" }) ?? "—";

export const LABELS = { unclassified: "Unclassified", uniform_match: "Uniform match", no_match: "No match" };
export const labelText = (l) => LABELS[l] || l;

export const ALERT_TEXT = {
  crowd_threshold: "Crowd threshold",
  occupancy_threshold: "Occupancy limit",
  camera_error: "Camera / source error",
  model_error: "Model unavailable",
  stream_error: "Processing error",
  source_ended: "Video finished",
};

export const STATUS_STYLE = {
  NORMAL: "text-ok",
  BUSY: "text-warn",
  OVERCROWDED: "text-crit",
};

export const bytes = (n) => (n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.round(n / 1e3)} KB`);
