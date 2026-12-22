import { useEffect, useState } from "react";
import { Alerts as AlertsApi, errorMessage } from "../api/client";
import { Button, Empty, ErrorBanner, Panel, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useLive } from "../hooks/useLive";
import { ALERT_TEXT, fmtDateTime } from "../utils/format";

const SEV = { critical: "border-crit text-crit", warning: "border-warn text-warn", info: "border-cyan-dim text-cyan-live" };

export default function Alerts() {
  const { alertEvents, setMetrics } = useLive();
  const [status, setStatus] = useState("active");
  const [err, setErr] = useState("");
  const { data, loading, error, reload } = useAsync(() => AlertsApi.list({ status, limit: 200 }), [status]);

  useEffect(() => {
    if (alertEvents.length) reload(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [alertEvents.length]);

  const ack = async (id) => {
    try {
      await AlertsApi.ack(id);
      setMetrics((m) => m && { ...m, active_alerts: Math.max(0, (m.active_alerts || 1) - 1) });
      reload(true);
    } catch (e) {
      setErr(errorMessage(e));
    }
  };
  const ackAll = async () => {
    try {
      await AlertsApi.ackAll();
      setMetrics((m) => m && { ...m, active_alerts: 0 });
      reload(true);
    } catch (e) {
      setErr(errorMessage(e));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">Alerts</h1>
          <p className="text-sm text-text-muted">Crowd and occupancy limits, camera and model problems, finished videos.</p>
        </div>
        <div className="flex gap-2">
          <a href={AlertsApi.exportUrl()} className="rounded border border-navy-rule px-4 py-2 text-sm hover:border-cyan-dim hover:text-cyan-live">Export CSV</a>
          {status !== "acknowledged" && <Button onClick={ackAll} disabled={!data?.items.some((a) => !a.acknowledged)}>Acknowledge all</Button>}
        </div>
      </div>

      <div className="flex gap-1 text-sm" role="tablist">
        {[["active", "Active"], ["acknowledged", "Acknowledged"], ["all", "All"]].map(([k, t]) => (
          <button key={k} role="tab" aria-selected={status === k} onClick={() => setStatus(k)}
            className={`rounded px-3 py-1.5 ${status === k ? "bg-navy-2 text-text" : "text-text-muted hover:text-text"}`}>{t}</button>
        ))}
      </div>

      <ErrorBanner message={error || err} onRetry={reload} />
      <Panel>
        {loading && !data ? <Spinner /> : !data?.items.length ? (
          <Empty title={status === "active" ? "No active alerts" : "No alerts"}>
            {status === "active" ? "Everything is within the limits set in Settings." : "Alerts are created while monitoring runs."}
          </Empty>
        ) : (
          <ul className="divide-y divide-navy-rule mt-2">
            {data.items.map((a) => (
              <li key={a.id} className={`flex flex-wrap items-start justify-between gap-3 py-3 pl-3 border-l-2 ${SEV[a.severity] || SEV.info}`}>
                <div className="min-w-0">
                  <p className="text-sm">
                    <span className="font-semibold">{ALERT_TEXT[a.type] || a.type}</span>
                    <span className="text-text-muted"> · {a.severity}{a.session_id ? ` · session ${a.session_id}` : ""}</span>
                  </p>
                  <p className="text-sm text-text mt-0.5 break-words">{a.message}</p>
                  <p className="text-xs text-text-muted mt-1">
                    {fmtDateTime(a.created_at)}
                    {a.acknowledged && ` · acknowledged by ${a.acknowledged_by} at ${fmtDateTime(a.acknowledged_at)}`}
                  </p>
                </div>
                {!a.acknowledged && <Button variant="ghost" onClick={() => ack(a.id)}>Acknowledge</Button>}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
