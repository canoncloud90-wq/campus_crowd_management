import { useState } from "react";
import { Auth, errorMessage, setToken } from "../api/client";
import { Button, ErrorBanner, Field, inputCls } from "../components/ui";

export default function Login({ onLogin }) {
  const [username, setU] = useState("admin");
  const [password, setP] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const submit = async (e) => {
    e.preventDefault();
    setBusy(true); setErr("");
    try {
      const r = await Auth.login(username, password);
      setToken(r.access_token);
      onLogin({ username: r.username });
    } catch (e2) {
      setErr(errorMessage(e2));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-ink text-text font-sans grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-end p-12 border-r border-navy-rule relative overflow-hidden">
        <div className="absolute inset-y-0 left-1/2 w-0.5 bg-cyan-live/70" />
        <p className="font-display text-6xl leading-[0.95] relative">Campus Crowd<br /><span className="text-cyan-live">Management</span></p>
        <p className="mt-4 max-w-sm text-text-muted relative">Counts people crossing a virtual line on a live camera or recorded video, using YOLOv8 and ByteTrack.</p>
      </div>
      <form onSubmit={submit} className="flex flex-col justify-center px-6 sm:px-16 max-w-lg w-full mx-auto space-y-5">
        <h1 className="font-display text-3xl">Administrator sign in</h1>
        <Field label="Username">
          <input className={inputCls} value={username} onChange={(e) => setU(e.target.value)} autoComplete="username" required />
        </Field>
        <Field label="Password">
          <input className={inputCls} type="password" value={password} onChange={(e) => setP(e.target.value)} autoComplete="current-password" required autoFocus />
        </Field>
        <ErrorBanner message={err} />
        <Button type="submit" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
        <p className="text-xs text-text-muted">The default account is set by ADMIN_USERNAME and ADMIN_PASSWORD in backend/.env.</p>
      </form>
    </div>
  );
}
