import { useEffect, useState } from "react";
import { errorMessage, SettingsApi } from "../api/client";
import { Button, ErrorBanner, Field, inputCls, Panel, Spinner } from "../components/ui";
import { useAsync } from "../hooks/useAsync";

function TripwirePreview({ orientation, position, entry }) {
  const pct = `${position * 100}%`;
  const vertical = orientation === "vertical";
  const arrow = vertical ? (entry === "positive" ? "→" : "←") : entry === "positive" ? "↓" : "↑";
  return (
    <div className="relative aspect-video rounded border border-navy-rule bg-black overflow-hidden">
      <div className="absolute bg-cyan-live" style={vertical ? { left: pct, top: 0, bottom: 0, width: 2 } : { top: pct, left: 0, right: 0, height: 2 }} />
      <span className="absolute font-display text-3xl text-ok" style={vertical ? { left: pct, top: "45%", transform: "translateX(-50%)" } : { top: pct, left: "48%", transform: "translateY(-50%)" }}>
        {arrow}
      </span>
      <span className="absolute bottom-2 left-2 text-xs text-text-muted">Arrow shows the direction counted as an entry</span>
    </div>
  );
}

export default function Settings() {
  const { data, loading, error, reload } = useAsync(() => SettingsApi.get(), []);
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  useEffect(() => { if (data) setForm(data); }, [data]);
  if (loading && !form) return <Spinner label="Loading settings" />;
  if (!form) return <ErrorBanner message={error} onRetry={reload} />;

  const set = (k) => (e) => {
    const t = e.target;
    const v = t.type === "checkbox" ? t.checked : t.type === "number" || t.type === "range" ? Number(t.value) : t.value;
    setForm((f) => ({ ...f, [k]: v }));
    setMsg("");
  };

  const save = async (e) => {
    e.preventDefault();
    setSaving(true); setErr(""); setMsg("");
    try {
      const { updated_at, id, ...patch } = form; // eslint-disable-line no-unused-vars
      const r = await SettingsApi.update(patch);
      setForm(r);
      setMsg("Settings saved. A running session picks them up immediately.");
    } catch (e2) {
      setErr(errorMessage(e2));
    } finally {
      setSaving(false);
    }
  };

  const num = (k, props) => <input type="number" className={inputCls} value={form[k]} onChange={set(k)} {...props} />;

  return (
    <form onSubmit={save} className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-3xl">Settings</h1>
          <p className="text-sm text-text-muted">Stored in the database and applied to the running session.</p>
        </div>
        <div className="flex gap-2">
          <Button type="button" variant="ghost" onClick={() => setForm(data)}>Discard changes</Button>
          <Button type="submit" disabled={saving}>{saving ? "Saving…" : "Save settings"}</Button>
        </div>
      </div>
      <ErrorBanner message={err} />
      {msg && <p className="text-sm text-ok" role="status">{msg}</p>}

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title="Tripwire">
          <div className="space-y-4">
            <TripwirePreview orientation={form.tripwire_orientation} position={form.tripwire_position} entry={form.entry_direction} />
            <div className="grid grid-cols-2 gap-4">
              <Field label="Line orientation">
                <select className={inputCls} value={form.tripwire_orientation} onChange={set("tripwire_orientation")}>
                  <option value="vertical">Vertical (people walk left/right)</option>
                  <option value="horizontal">Horizontal (people walk up/down)</option>
                </select>
              </Field>
              <Field label="Entry direction">
                <select className={inputCls} value={form.entry_direction} onChange={set("entry_direction")}>
                  <option value="positive">{form.tripwire_orientation === "vertical" ? "Left to right" : "Top to bottom"}</option>
                  <option value="negative">{form.tripwire_orientation === "vertical" ? "Right to left" : "Bottom to top"}</option>
                </select>
              </Field>
            </div>
            <Field label={`Line position: ${Math.round(form.tripwire_position * 100)}% of the frame`}>
              <input type="range" min={0.05} max={0.95} step={0.01} value={form.tripwire_position} onChange={set("tripwire_position")} className="w-full accent-cyan-400 mt-2" />
            </Field>
            <div className="grid grid-cols-2 gap-4">
              <Field label="Dead zone (px)" hint="Jitter inside this band never counts">{num("tripwire_margin_px", { min: 0, max: 200 })}</Field>
              <Field label="Crossing cooldown (s)" hint="Bounces faster than this are ignored">{num("crossing_cooldown_s", { min: 0, max: 60, step: 0.1 })}</Field>
            </div>
          </div>
        </Panel>

        <div className="space-y-6">
          <Panel title="Thresholds and alerts">
            <div className="grid grid-cols-2 gap-4">
              <Field label="Crowd threshold" hint="People in view before an alert">{num("crowd_threshold", { min: 1, max: 1000 })}</Field>
              <Field label="Occupancy limit" hint="People inside before an alert">{num("occupancy_threshold", { min: 1 })}</Field>
              <Field label="Busy at (fraction of limit)" hint="0.8 = Busy from 80 %">{num("warning_ratio", { min: 0.1, max: 1, step: 0.05 })}</Field>
              <Field label="People already inside" hint="Starting occupancy for a new session">{num("initial_occupancy", { min: 0 })}</Field>
            </div>
          </Panel>

          <Panel title="Detection">
            <div className="grid grid-cols-2 gap-4">
              <Field label="Detection confidence" hint="Higher = fewer false boxes">{num("confidence", { min: 0.05, max: 0.95, step: 0.05 })}</Field>
              <Field label="Inference size (px)" hint="320 is faster, 640 is more accurate">{num("inference_width", { min: 160, max: 1920, step: 32 })}</Field>
              <Field label="Skip frames" hint="Process every (n+1)th frame on slow PCs">{num("frame_skip", { min: 0, max: 10 })}</Field>
              <label className="flex items-center gap-2 text-sm mt-6">
                <input type="checkbox" checked={form.realtime_playback} onChange={set("realtime_playback")} className="accent-cyan-400" />
                Play files at real-time speed
              </label>
            </div>
          </Panel>

          <Panel title="Person classification">
            <Field label="Classifier" hint="YOLOv8 only detects 'person'. It cannot tell students from visitors.">
              <select className={inputCls} value={form.classifier} onChange={set("classifier")}>
                <option value="none">None: label everyone Unclassified</option>
                <option value="uniform_color">Experimental: uniform colour match</option>
              </select>
            </Field>
            {form.classifier === "uniform_color" && (
              <div className="mt-4 space-y-3">
                <p className="text-xs text-warn">
                  This only checks whether the upper body contains a configured colour. A match does not prove someone is a student, and clothing colour never identifies a person.
                </p>
                <div className="grid grid-cols-3 gap-3">
                  <Field label="Hue from (0–179)">{num("uniform_hue_low", { min: 0, max: 179 })}</Field>
                  <Field label="Hue to (0–179)">{num("uniform_hue_high", { min: 0, max: 179 })}</Field>
                  <Field label="Min. coverage">{num("uniform_min_ratio", { min: 0.05, max: 1, step: 0.05 })}</Field>
                </div>
                <div className="h-3 rounded" style={{ background: `linear-gradient(90deg, hsl(${form.uniform_hue_low * 2} 80% 50%), hsl(${form.uniform_hue_high * 2} 80% 50%))` }} title="Selected hue range" />
              </div>
            )}
          </Panel>
        </div>
      </div>
    </form>
  );
}
