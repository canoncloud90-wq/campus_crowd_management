// One WebSocket for the whole app. Pages read live metrics, recent crossings,
// alerts and the 60 s series from this context. Reconnects with backoff.
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { Analytics, getToken, WS_URL } from "../api/client";

const LiveCtx = createContext(null);
const MAX_POINTS = 120;

export function LiveProvider({ children }) {
  const [metrics, setMetrics] = useState(null);
  const [conn, setConn] = useState("connecting"); // connecting | open | closed
  const [crossings, setCrossings] = useState([]);
  const [alertEvents, setAlertEvents] = useState([]);
  const [series, setSeries] = useState([]);
  const wsRef = useRef(null);
  const retry = useRef(0);
  const timer = useRef(null);
  const alive = useRef(true);

  const pushPoint = useCallback((m) => {
    if (!m?.timestamp) return;
    const sec = Math.floor(new Date(m.timestamp.endsWith("Z") ? m.timestamp : m.timestamp + "Z").getTime() / 1000);
    setSeries((s) => {
      const last = s[s.length - 1];
      const p = { sec, people_in_frame: m.people_in_frame, occupancy: m.occupancy, entries: m.entries, exits: m.exits };
      if (last && last.sec === sec) return [...s.slice(0, -1), p];
      return [...s, p].slice(-MAX_POINTS);
    });
  }, []);

  const connect = useCallback(() => {
    const token = getToken();
    if (!token) return;
    setConn("connecting");
    const ws = new WebSocket(`${WS_URL}/ws/live?token=${encodeURIComponent(token)}`);
    wsRef.current = ws;
    ws.onopen = () => {
      retry.current = 0;
      setConn("open");
    };
    ws.onmessage = (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      const { type, data } = msg;
      if (type === "metrics" || type === "status" || type === "hello") {
        setMetrics(data);
        if (data.monitoring) pushPoint(data);
      } else if (type === "crossing") {
        setCrossings((c) => [data, ...c].slice(0, 50));
      } else if (type === "alert") {
        setAlertEvents((a) => [data, ...a].slice(0, 50));
      }
    };
    ws.onclose = () => {
      setConn("closed");
      if (!alive.current) return;
      const delay = Math.min(10000, 500 * 2 ** retry.current++);
      timer.current = setTimeout(connect, delay);
    };
    ws.onerror = () => ws.close();
  }, [pushPoint]);

  useEffect(() => {
    alive.current = true;
    connect();
    // seed the 60 s chart with what the backend already has
    Analytics.live(120)
      .then((pts) =>
        setSeries(pts.map((p) => ({ ...p, sec: Math.floor(new Date(p.t + "Z").getTime() / 1000) })))
      )
      .catch(() => {});
    const ping = setInterval(() => wsRef.current?.readyState === 1 && wsRef.current.send("ping"), 20000);
    return () => {
      alive.current = false;
      clearInterval(ping);
      clearTimeout(timer.current);
      wsRef.current?.close();
    };
  }, [connect]);

  const resetSession = useCallback(() => {
    setSeries([]);
    setCrossings([]);
  }, []);

  return (
    <LiveCtx.Provider value={{ metrics, setMetrics, conn, crossings, alertEvents, series, resetSession }}>
      {children}
    </LiveCtx.Provider>
  );
}

export const useLive = () => useContext(LiveCtx);
