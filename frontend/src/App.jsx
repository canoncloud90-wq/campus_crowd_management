import { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Auth, getToken, setToken } from "./api/client";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { LiveProvider } from "./hooks/useLive";
import Alerts from "./pages/Alerts";
import Analytics from "./pages/Analytics";
import Dashboard from "./pages/Dashboard";
import LiveMonitoring from "./pages/LiveMonitoring";
import Login from "./pages/Login";
import Logs from "./pages/Logs";
import Settings from "./pages/Settings";

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(!!getToken());

  useEffect(() => {
    if (getToken()) {
      Auth.me().then(setUser).catch(() => setToken(null)).finally(() => setChecking(false));
    }
    const out = () => setUser(null);
    window.addEventListener("ccms:logout", out);
    return () => window.removeEventListener("ccms:logout", out);
  }, []);

  const logout = () => { setToken(null); setUser(null); };

  if (checking) return <div className="min-h-screen bg-ink grid place-items-center"><Spinner label="Checking session" /></div>;

  return (
    <BrowserRouter>
      {!user ? (
        <Routes>
          <Route path="*" element={<Login onLogin={setUser} />} />
        </Routes>
      ) : (
        <LiveProvider>
          <Routes>
            <Route element={<Layout user={user} onLogout={logout} />}>
              <Route index element={<Dashboard />} />
              <Route path="live" element={<LiveMonitoring />} />
              <Route path="logs" element={<Logs />} />
              <Route path="analytics" element={<Analytics />} />
              <Route path="alerts" element={<Alerts />} />
              <Route path="settings" element={<Settings />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        </LiveProvider>
      )}
    </BrowserRouter>
  );
}
