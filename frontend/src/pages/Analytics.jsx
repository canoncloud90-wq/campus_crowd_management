import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Analytics as A, Monitoring } from "../api/client";
import LiveChart, { tooltipStyle } from "../components/LiveChart";
import { Empty, ErrorBanner, inputCls, Panel, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useLive } from "../hooks/useLive";
import { fmtDateTime, fmtTime } from "../utils/format";

const tick = { fill: "#7C8DA3", fontSize: 12 };

export default function Analytics() {
  const { metrics } = useLive();
  const [session, setSession] = useState("");
  const [bucket, setBucket] = useState("minute");
  const summary = useAsync(() => A.summary(), [metrics?.status], { pollMs: 15000 });
  const sessions = useAsync(() => Monitoring.sessions(100), [metrics?.status]);
  const history = useAsync(() => A.history({ session_id: session || undefined, bucket, hours: 24 }), [session, bucket, metrics?.status]);

  const s = summary.data;
  const sessionBars = (s?.sessions || []).slice().reverse().map((x) => ({ name: `S${x.session_id}`, Entries: x.entries, Exits: x.exits }));
  const hourly = (s?.hourly || []).filter((h) => h.entries || h.exits);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-3xl">Analytics</h1>
        <p className="text-sm text-text-muted">Live crowd movement and history from saved snapshots.</p>
      </div>

      <Panel title="Live crowd, last 60 seconds">
        <LiveChart height={260} />
      </Panel>

      <ErrorBanner message={summary.error} onRetry={summary.reload} />
      {summary.loading && !s ? (
        <Spinner />
      ) : s && (
        <dl className="grid grid-cols-2 sm:grid-cols-5 gap-6">
          {[
            ["Sessions", s.total_sessions],
            ["Total entries", s.total_entries],
            ["Total exits", s.total_exits],
            ["Peak in view", s.overall_peak],
            ["Busiest hour (UTC)", s.busiest_hour == null ? "—" : `${String(s.busiest_hour).padStart(2, "0")}:00`],
          ].map(([k, v]) => (
            <div key={k} className="border-t border-navy-rule pt-3">
              <dt className="text-sm text-text-muted">{k}</dt>
              <dd className="font-display text-4xl">{v}</dd>
            </div>
          ))}
        </dl>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Entries vs exits by session">
          {!sessionBars.length ? <Empty title="No sessions yet" /> : (
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={sessionBars} margin={{ left: -20, right: 8, top: 8 }}>
                  <CartesianGrid stroke="#1B2B42" vertical={false} />
                  <XAxis dataKey="name" tick={tick} />
                  <YAxis allowDecimals={false} tick={tick} />
                  <Tooltip {...tooltipStyle} cursor={{ fill: "#112033" }} />
                  <Legend wrapperStyle={{ color: "#7C8DA3", fontSize: 12 }} />
                  <Bar dataKey="Entries" fill="#4FD18B" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Exits" fill="#F2A93B" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
        <Panel title="Crossings by hour of day (UTC)">
          {!hourly.length ? <Empty title="No crossings yet" /> : (
            <div className="h-64">
              <ResponsiveContainer>
                <BarChart data={hourly} margin={{ left: -20, right: 8, top: 8 }}>
                  <CartesianGrid stroke="#1B2B42" vertical={false} />
                  <XAxis dataKey="hour" tick={tick} tickFormatter={(h) => `${h}:00`} />
                  <YAxis allowDecimals={false} tick={tick} />
                  <Tooltip {...tooltipStyle} cursor={{ fill: "#112033" }} />
                  <Bar dataKey="entries" name="Entries" fill="#4FD18B" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="exits" name="Exits" fill="#F2A93B" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
      </div>

      <Panel
        title="Crowd history"
        action={
          <div className="flex gap-2">
            <select className={`${inputCls} mt-0 w-auto`} value={session} onChange={(e) => setSession(e.target.value)} aria-label="Session">
              <option value="">Last 24 hours</option>
              {(sessions.data || []).map((x) => <option key={x.id} value={x.id}>Session {x.id}</option>)}
            </select>
            <select className={`${inputCls} mt-0 w-auto`} value={bucket} onChange={(e) => setBucket(e.target.value)} aria-label="Resolution">
              <option value="second">Per second</option>
              <option value="minute">Per minute</option>
              <option value="hour">Per hour</option>
            </select>
          </div>
        }
      >
        <ErrorBanner message={history.error} onRetry={history.reload} />
        {history.loading && !history.data ? <Spinner /> : !history.data?.length ? (
          <Empty title="No snapshots for this range">Snapshots are saved once per second while monitoring runs.</Empty>
        ) : (
          <div className="h-72">
            <ResponsiveContainer>
              <LineChart data={history.data.map((p) => ({ ...p, t: bucket === "hour" ? fmtDateTime(p.bucket) : fmtTime(p.bucket) }))} margin={{ left: -20, right: 8, top: 8 }}>
                <CartesianGrid stroke="#1B2B42" vertical={false} />
                <XAxis dataKey="t" tick={tick} minTickGap={40} />
                <YAxis allowDecimals={false} tick={tick} />
                <Tooltip {...tooltipStyle} />
                <Legend wrapperStyle={{ color: "#7C8DA3", fontSize: 12 }} />
                <Line dataKey="max_people" name="Max in view" stroke="#2FD5EA" dot={false} strokeWidth={2} />
                <Line dataKey="avg_people" name="Avg in view" stroke="#1A8FA0" dot={false} />
                <Line dataKey="occupancy" name="Occupancy" stroke="#F2A93B" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </Panel>

      <Panel title="Sessions">
        {!s?.sessions.length ? <Empty title="No sessions yet" /> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-text-muted"><tr className="border-b border-navy-rule">
                {["Session", "Source", "Started", "Status", "Entries", "Exits", "Peak", "IDs"].map((h) => <th key={h} className="py-2 pr-4 font-medium">{h}</th>)}
              </tr></thead>
              <tbody>
                {s.sessions.map((x) => (
                  <tr key={x.session_id} className="border-b border-navy-rule/60">
                    <td className="py-2 pr-4">{x.session_id}</td>
                    <td className="py-2 pr-4 max-w-[220px] truncate">{x.source_name}</td>
                    <td className="py-2 pr-4 whitespace-nowrap">{fmtDateTime(x.started_at)}</td>
                    <td className="py-2 pr-4 capitalize">{x.status}</td>
                    <td className="py-2 pr-4">{x.entries}</td>
                    <td className="py-2 pr-4">{x.exits}</td>
                    <td className="py-2 pr-4">{x.peak_count}</td>
                    <td className="py-2">{x.unique_tracks}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}
