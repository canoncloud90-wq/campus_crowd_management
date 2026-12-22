import { useEffect, useState } from "react";
import { Logs as LogsApi, Monitoring } from "../api/client";
import { Button, Empty, ErrorBanner, inputCls, Panel, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";
import { useLive } from "../hooks/useLive";
import { fmtDateTime, labelText } from "../utils/format";

const PAGE = 25;

export default function Logs() {
  const { crossings } = useLive();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [direction, setDirection] = useState("");
  const [session, setSession] = useState("");
  const [offset, setOffset] = useState(0);
  const params = { q: query || undefined, direction: direction || undefined, session_id: session || undefined, limit: PAGE, offset };
  const { data, loading, error, reload } = useAsync(() => LogsApi.list(params), [query, direction, session, offset]);
  const sessions = useAsync(() => Monitoring.sessions(100), []);

  // refresh when new crossings stream in (first page only)
  useEffect(() => {
    if (crossings.length && offset === 0) reload(true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [crossings.length]);

  const submit = (e) => {
    e.preventDefault();
    setOffset(0);
    setQuery(q.trim());
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">Entry / exit logs</h1>
          <p className="text-sm text-text-muted">Every tripwire crossing, saved to the database.</p>
        </div>
        <a href={LogsApi.exportUrl({ q: query, direction, session_id: session })} className="rounded border border-navy-rule px-4 py-2 text-sm hover:border-cyan-dim hover:text-cyan-live">
          Export CSV
        </a>
      </div>

      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-[1fr_160px_200px_auto]">
        <input className={inputCls} placeholder="Search: track ID (12), entry, exit, or session (s3)" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search logs" />
        <select className={inputCls} value={direction} onChange={(e) => { setOffset(0); setDirection(e.target.value); }} aria-label="Direction">
          <option value="">Both directions</option>
          <option value="entry">Entries</option>
          <option value="exit">Exits</option>
        </select>
        <select className={inputCls} value={session} onChange={(e) => { setOffset(0); setSession(e.target.value); }} aria-label="Session">
          <option value="">All sessions</option>
          {(sessions.data || []).map((s) => (
            <option key={s.id} value={s.id}>Session {s.id} · {s.source_name.slice(0, 18)}</option>
          ))}
        </select>
        <Button type="submit" className="mt-1">Search</Button>
      </form>

      <ErrorBanner message={error} onRetry={reload} />
      <Panel>
        {loading && !data ? (
          <Spinner />
        ) : !data?.items.length ? (
          <Empty title="No crossings match">Run a monitoring session or clear the filters.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm mt-3">
              <thead className="text-left text-text-muted">
                <tr className="border-b border-navy-rule">
                  <th className="py-2 pr-4 font-medium">Time</th>
                  <th className="py-2 pr-4 font-medium">Tracking ID</th>
                  <th className="py-2 pr-4 font-medium">Direction</th>
                  <th className="py-2 pr-4 font-medium">Session</th>
                  <th className="py-2 pr-4 font-medium">Label</th>
                  <th className="py-2 font-medium">Video time</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((r) => (
                  <tr key={r.id} className="border-b border-navy-rule/60">
                    <td className="py-2 pr-4 whitespace-nowrap">{fmtDateTime(r.timestamp)}</td>
                    <td className="py-2 pr-4">{r.track_id}</td>
                    <td className={`py-2 pr-4 ${r.direction === "entry" ? "text-ok" : "text-warn"}`}>{r.direction === "entry" ? "Entry" : "Exit"}</td>
                    <td className="py-2 pr-4">{r.session_id}</td>
                    <td className="py-2 pr-4 text-text-muted">{labelText(r.label)}</td>
                    <td className="py-2 text-text-muted">{r.video_time_s != null ? `${r.video_time_s}s` : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex items-center justify-between pt-4 text-sm text-text-muted">
              <span>{offset + 1}–{Math.min(offset + PAGE, data.total)} of {data.total}</span>
              <div className="flex gap-2">
                <Button variant="ghost" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</Button>
                <Button variant="ghost" disabled={offset + PAGE >= data.total} onClick={() => setOffset(offset + PAGE)}>Next</Button>
              </div>
            </div>
          </div>
        )}
      </Panel>
    </div>
  );
}
