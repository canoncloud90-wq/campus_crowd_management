import { Link } from "react-router-dom";
import { Stats } from "../api/client";
import LiveChart from "../components/LiveChart";
import LiveFeed from "../components/LiveFeed";
import { ErrorBanner, LevelText, Panel, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useLive } from "../hooks/useLive";
import { fmtTime, labelText } from "../utils/format";

function Count({ label, value, live, tone }) {
  return (
    <div className="border-t border-navy-rule pt-3">
      <dt className="text-sm text-text-muted">{label}</dt>
      <dd className={`font-display text-4xl leading-tight ${tone || (live ? "text-cyan-live" : "text-text")}`}>{value}</dd>
    </div>
  );
}

export default function Dashboard() {
  const { metrics: wsMetrics, crossings } = useLive();
  const { data, loading, error, reload } = useAsync(() => Stats.dashboard(), [], { pollMs: 10000 });
  const m = wsMetrics || data;

  if (!m && loading) return <Spinner label="Loading dashboard" />;
  if (!m) return <ErrorBanner message={error} onRetry={reload} />;

  const running = m.monitoring;
  const labels = Object.entries(m.label_counts || {});
  const statusText = {
    idle: "No session has run yet.",
    running: `Watching ${m.source_name}`,
    completed: `Last run finished: ${m.source_name}`,
    stopped: `Last run stopped: ${m.source_name}`,
    error: `Last run failed: ${m.error || "see alerts"}`,
  }[m.status];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl text-text">Dashboard</h1>
          <p className="text-text-muted text-sm">{statusText}</p>
        </div>
        {!running && (
          <Link to="/live" className="rounded bg-cyan-live px-4 py-2 text-sm font-semibold text-ink hover:bg-cyan-live/85">
            Start monitoring
          </Link>
        )}
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_320px]">
        <LiveFeed />
        <aside className="rounded-md border border-navy-rule bg-navy p-5 flex flex-col">
          <p className="text-sm text-text-muted">People inside now</p>
          <p className="font-display text-8xl leading-none text-text mt-1">{m.occupancy}</p>
          <p className="font-display text-xl mt-2"><LevelText level={m.occupancy_status} /></p>
          <p className="text-xs text-text-muted mt-1">Occupancy = start value + entries − exits</p>
          <dl className="mt-auto grid grid-cols-2 gap-x-4 gap-y-4 pt-6">
            <Count label="Entries" value={m.entries} live={running} />
            <Count label="Exits" value={m.exits} live={running} />
          </dl>
        </aside>
      </div>

      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 sm:grid-cols-3 lg:grid-cols-6">
        <Count label="In view right now" value={m.people_in_frame} live={running} />
        <Count label="Crowd level" value={<LevelText level={m.crowd_status} />} />
        <Count label="Tracked IDs (session)" value={m.unique_tracked} />
        {labels.length === 0 ? (
          <Count label="Unclassified" value={0} />
        ) : (
          labels.map(([k, v]) => <Count key={k} label={labelText(k)} value={v} />)
        )}
        <Count label="Peak in view" value={m.peak_count} />
        <Count label="Active alerts" value={m.active_alerts} tone={m.active_alerts ? "text-crit" : "text-text"} />
      </dl>
      {m.classifier === "none" && (
        <p className="text-xs text-text-muted -mt-3">
          Student / non-student status is not inferred. Everyone is counted as Unclassified until a validated classifier is configured.
        </p>
      )}

      <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
        <Panel title="Last 60 seconds">
          <LiveChart />
        </Panel>
        <Panel title="Latest crossings" action={<Link to="/logs" className="text-sm text-cyan-live hover:underline">All logs</Link>}>
          {crossings.length === 0 ? (
            <p className="text-sm text-text-muted py-6">Crossings appear here the moment someone passes the tripwire.</p>
          ) : (
            <ul className="divide-y divide-navy-rule text-sm">
              {crossings.slice(0, 8).map((c) => (
                <li key={c.id} className="flex items-center justify-between py-2">
                  <span>ID {c.track_id}</span>
                  <span className={c.direction === "entry" ? "text-ok" : "text-warn"}>{c.direction === "entry" ? "Entered" : "Exited"}</span>
                  <span className="text-text-muted">{fmtTime(c.timestamp)}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
    </div>
  );
}
