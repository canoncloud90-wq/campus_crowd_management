import LiveFeed from "../components/LiveFeed";
import SourceControl from "../components/SourceControl";
import { LevelText, Panel } from "../components/ui";
import { useLive } from "../hooks/useLive";
import { fmtTime, labelText } from "../utils/format";

export default function LiveMonitoring() {
  const { metrics: m, crossings } = useLive();
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-3xl">Live monitoring</h1>
        <p className="text-sm text-text-muted">
          YOLOv8 detects people, ByteTrack keeps a temporary ID on each one, and the cyan line counts crossings.
        </p>
      </div>
      <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
        <div className="space-y-4">
          <LiveFeed />
          {m && (
            <div className="flex flex-wrap gap-x-8 gap-y-2 text-sm">
              <span>In view <b className="font-display text-xl text-cyan-live ml-1">{m.people_in_frame}</b></span>
              <span>Entries <b className="font-display text-xl ml-1">{m.entries}</b></span>
              <span>Exits <b className="font-display text-xl ml-1">{m.exits}</b></span>
              <span>Occupancy <b className="font-display text-xl ml-1">{m.occupancy}</b> <LevelText level={m.occupancy_status} /></span>
              <span className="text-text-muted">Frames {m.frames_processed}{m.progress != null && ` · ${Math.round(m.progress * 100)}%`}</span>
              {Object.entries(m.in_frame_label_counts || {}).map(([k, v]) => (
                <span key={k} className="text-text-muted">{labelText(k)} in view: {v}</span>
              ))}
            </div>
          )}
        </div>
        <div className="space-y-6">
          <Panel title="Video source"><SourceControl /></Panel>
          <Panel title="Crossings this session">
            {crossings.length === 0 ? (
              <p className="text-sm text-text-muted">None yet.</p>
            ) : (
              <ul className="max-h-72 overflow-auto divide-y divide-navy-rule text-sm">
                {crossings.map((c) => (
                  <li key={c.id} className="flex justify-between py-1.5">
                    <span>ID {c.track_id}</span>
                    <span className={c.direction === "entry" ? "text-ok" : "text-warn"}>{c.direction}</span>
                    <span className="text-text-muted">{c.video_time_s != null ? `${c.video_time_s}s` : fmtTime(c.timestamp)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
      <p className="text-xs text-text-muted">
        Tracking IDs are temporary numbers assigned per session. They restart each session and are not linked to a person's identity.
      </p>
    </div>
  );
}
