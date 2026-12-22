import { useEffect, useState } from "react";
import { Monitoring } from "../api/client";
import { useLive } from "../hooks/useLive";

/** MJPEG <img> from the backend. Remounts the stream whenever a session starts. */
export default function LiveFeed({ className = "" }) {
  const { metrics } = useLive();
  const sid = metrics?.session_id;
  const running = metrics?.monitoring;
  const [src, setSrc] = useState(null);
  const [broken, setBroken] = useState(false);

  useEffect(() => {
    if (running) {
      setBroken(false);
      setSrc(Monitoring.streamUrl());
    }
  }, [sid, running]);

  return (
    <div className={`relative aspect-video w-full overflow-hidden rounded-md border border-navy-rule bg-black ${className}`}>
      {src && !broken ? (
        <img src={src} alt="Annotated live video with bounding boxes, tracking IDs and tripwire" className="h-full w-full object-contain" onError={() => setBroken(true)} />
      ) : (
        <div className="absolute inset-0 grid place-items-center text-center px-6">
          <div>
            <p className="font-display text-xl text-text">No video yet</p>
            <p className="text-sm text-text-muted mt-1">
              {broken ? "The stream could not be loaded. Start monitoring again." : "Choose a webcam or upload a video to start detection."}
            </p>
          </div>
        </div>
      )}
      {running && (
        <div className="absolute left-3 top-3 flex items-center gap-2 rounded bg-black/70 px-2 py-1 text-xs">
          <span className="h-2 w-2 rounded-full bg-crit animate-pulse" />
          Live · {metrics.fps} fps
        </div>
      )}
      {running && metrics.progress != null && (
        <div className="absolute bottom-0 left-0 h-1 bg-cyan-live" style={{ width: `${Math.round(metrics.progress * 100)}%` }} />
      )}
    </div>
  );
}
