import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { API_URL } from "../api/client";
import { useLive } from "../hooks/useLive";

const NAV = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/live", label: "Live monitoring" },
  { to: "/logs", label: "Entry / exit logs" },
  { to: "/analytics", label: "Analytics" },
  { to: "/alerts", label: "Alerts" },
  { to: "/settings", label: "Settings" },
];

function ConnDot() {
  const { conn, metrics } = useLive();
  const live = metrics?.monitoring;
  const text = conn !== "open" ? (conn === "connecting" ? "Connecting to backend" : "Backend offline") : live ? "Monitoring" : "Connected, idle";
  const dot = conn !== "open" ? "bg-crit" : live ? "bg-cyan-live animate-pulse" : "bg-text-muted";
  return (
    <div className="flex items-center gap-2 text-sm text-text-muted" title={API_URL}>
      <span className={`h-2 w-2 rounded-full ${dot}`} />
      {text}
    </div>
  );
}

export default function Layout({ user, onLogout }) {
  const [open, setOpen] = useState(false);
  const { metrics, conn } = useLive();
  const active = metrics?.active_alerts || 0;

  return (
    <div className="min-h-screen bg-ink text-text font-sans lg:flex">
      <aside className={`${open ? "block" : "hidden"} lg:block lg:w-60 shrink-0 border-r border-navy-rule bg-navy/60`}>
        <div className="px-5 pt-6 pb-8 hidden lg:block">
          <p className="font-display text-2xl leading-6 text-text">Campus Crowd</p>
          <p className="font-display text-2xl leading-6 text-cyan-live">Management</p>
        </div>
        <nav className="px-3 pb-6 space-y-1">
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              to={n.to}
              end={n.end}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex items-center justify-between rounded px-3 py-2 text-sm ${
                  isActive ? "bg-navy-2 text-text border-l-2 border-cyan-live" : "text-text-muted hover:text-text"
                }`
              }
            >
              {n.label}
              {n.to === "/alerts" && active > 0 && (
                <span className="rounded-full bg-crit px-2 text-xs font-semibold text-white">{active}</span>
              )}
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex-1 min-w-0">
        <header className="flex items-center justify-between gap-4 border-b border-navy-rule px-4 lg:px-8 py-3">
          <button className="lg:hidden font-display text-lg" onClick={() => setOpen((o) => !o)} aria-label="Toggle navigation">
            ☰ <span className="text-cyan-live">CCMS</span>
          </button>
          <ConnDot />
          <div className="flex items-center gap-4 text-sm">
            <span className="text-text-muted hidden sm:inline">{user?.username}</span>
            <button onClick={onLogout} className="text-text-muted hover:text-text">Sign out</button>
          </div>
        </header>
        {conn === "closed" && (
          <div className="bg-crit/15 border-b border-crit/40 px-4 lg:px-8 py-2 text-sm">
            Live updates are disconnected. Retrying… Check that the backend is running at {API_URL}.
          </div>
        )}
        <main className="px-4 lg:px-8 py-6 max-w-[1400px]">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
