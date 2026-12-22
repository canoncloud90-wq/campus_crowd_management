import { useRef, useState } from "react";
import { errorMessage, Monitoring } from "../api/client";
import { useLive } from "../hooks/useLive";
import { bytes } from "../utils/format";
import { Button, ErrorBanner, inputCls } from "./ui";

/** Pick webcam or video file, then start/stop the backend pipeline. */
export default function SourceControl() {
  const { metrics, setMetrics, resetSession } = useLive();
  const running = metrics?.monitoring;
  const [mode, setMode] = useState("file");
  const [cam, setCam] = useState(0);
  const [file, setFile] = useState(null);
  const [upload, setUpload] = useState(null);
  const [progress, setProgress] = useState(0);
  const [busy, setBusy] = useState("");
  const [err, setErr] = useState("");
  const inputRef = useRef(null);

  const start = async () => {
    setErr("");
    try {
      let body = { source_type: "webcam", camera_index: Number(cam) };
      if (mode === "file") {
        if (!file) return setErr("Choose a video file first.");
        setBusy("Uploading video");
        const up = await Monitoring.upload(file, setProgress);
        setUpload(up);
        body = { source_type: "file", upload_id: up.upload_id };
      }
      setBusy("Loading YOLOv8 and opening source");
      resetSession();
      await Monitoring.start(body);
      setMetrics((m) => ({ ...(m || {}), monitoring: true, status: "running" }));
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setBusy("");
      setProgress(0);
    }
  };

  const stop = async () => {
    setBusy("Stopping");
    try {
      await Monitoring.stop();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setBusy("");
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex rounded border border-navy-rule p-1 text-sm" role="tablist">
        {[
          ["file", "Video file"],
          ["webcam", "Webcam"],
        ].map(([k, t]) => (
          <button
            key={k}
            role="tab"
            aria-selected={mode === k}
            disabled={running}
            onClick={() => setMode(k)}
            className={`flex-1 rounded px-3 py-1.5 ${mode === k ? "bg-navy-2 text-text" : "text-text-muted"}`}
          >
            {t}
          </button>
        ))}
      </div>

      {mode === "file" ? (
        <div>
          <input
            ref={inputRef}
            type="file"
            accept="video/mp4,video/x-msvideo,video/quicktime,video/x-matroska,video/webm,.mp4,.avi,.mov,.mkv,.webm,.m4v"
            className="hidden"
            onChange={(e) => {
              setFile(e.target.files?.[0] || null);
              setUpload(null);
            }}
          />
          <button
            disabled={running}
            onClick={() => inputRef.current?.click()}
            className="w-full rounded border border-dashed border-navy-rule px-4 py-5 text-left hover:border-cyan-dim disabled:opacity-50"
          >
            {file ? (
              <>
                <span className="block text-sm text-text truncate">{file.name}</span>
                <span className="block text-xs text-text-muted">{bytes(file.size)} · click to change</span>
              </>
            ) : (
              <>
                <span className="block text-sm text-text">Choose a recorded video</span>
                <span className="block text-xs text-text-muted">MP4, AVI, MOV, MKV or WebM</span>
              </>
            )}
          </button>
          {upload && (
            <p className="mt-2 text-xs text-text-muted">
              {upload.width}×{upload.height}, {upload.fps} fps, {upload.duration_s}s. Deleted from the server after processing.
            </p>
          )}
        </div>
      ) : (
        <label className="block text-sm">
          Camera index
          <input type="number" min={0} max={10} value={cam} disabled={running} onChange={(e) => setCam(e.target.value)} className={inputCls} />
          <span className="block mt-1 text-xs text-text-muted">0 is the built-in camera. The camera must be on the machine running the backend.</span>
        </label>
      )}

      {busy && (
        <div className="text-sm text-text-muted">
          {busy}
          {progress > 0 && progress < 1 && ` (${Math.round(progress * 100)}%)`}…
        </div>
      )}
      <ErrorBanner message={err} />

      {running ? (
        <Button variant="danger" className="w-full" onClick={stop} disabled={!!busy}>Stop monitoring</Button>
      ) : (
        <Button className="w-full" onClick={start} disabled={!!busy}>Start monitoring</Button>
      )}
    </div>
  );
}
