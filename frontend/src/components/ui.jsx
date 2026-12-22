// Small shared building blocks.
export function Spinner({ label = "Loading" }) {
  return (
    <div className="flex items-center gap-3 text-text-muted py-8" role="status">
      <span className="h-4 w-4 rounded-full border-2 border-cyan-live/30 border-t-cyan-live animate-spin" />
      {label}
    </div>
  );
}

export function ErrorBanner({ message, onRetry }) {
  if (!message) return null;
  return (
    <div className="flex items-start justify-between gap-4 border-l-2 border-crit bg-crit/10 px-4 py-3 text-sm text-text" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button onClick={() => onRetry()} className="shrink-0 text-crit hover:underline">Try again</button>
      )}
    </div>
  );
}

export function Empty({ title, children }) {
  return (
    <div className="py-12 text-center">
      <p className="font-display text-xl text-text">{title}</p>
      {children && <div className="mt-2 text-sm text-text-muted max-w-md mx-auto">{children}</div>}
    </div>
  );
}

export function Panel({ title, action, children, className = "" }) {
  return (
    <section className={`bg-navy border border-navy-rule rounded-md ${className}`}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-3 px-4 pt-3 pb-2">
          <h2 className="font-display text-lg tracking-wide text-text">{title}</h2>
          {action}
        </header>
      )}
      <div className="px-4 pb-4">{children}</div>
    </section>
  );
}

export function Button({ variant = "primary", className = "", ...p }) {
  const v = {
    primary: "bg-cyan-live text-ink hover:bg-cyan-live/85",
    danger: "bg-crit text-white hover:bg-crit/85",
    ghost: "border border-navy-rule text-text hover:border-cyan-dim hover:text-cyan-live",
  }[variant];
  return (
    <button
      {...p}
      className={`inline-flex items-center justify-center gap-2 rounded px-4 py-2 text-sm font-semibold transition-colors disabled:opacity-40 disabled:cursor-not-allowed ${v} ${className}`}
    />
  );
}

export function Field({ label, hint, children }) {
  return (
    <label className="block">
      <span className="block text-sm text-text">{label}</span>
      {children}
      {hint && <span className="block mt-1 text-xs text-text-muted">{hint}</span>}
    </label>
  );
}

export const inputCls =
  "mt-1 w-full rounded border border-navy-rule bg-ink px-3 py-2 text-sm text-text placeholder:text-text-muted/60 focus:border-cyan-live focus:outline-none";

export function LevelText({ level }) {
  const c = { NORMAL: "text-ok", BUSY: "text-warn", OVERCROWDED: "text-crit" }[level] || "text-text-muted";
  const t = { NORMAL: "Normal", BUSY: "Busy", OVERCROWDED: "Overcrowded" }[level] || "—";
  return <span className={c}>{t}</span>;
}
