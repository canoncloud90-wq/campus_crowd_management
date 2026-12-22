import { Area, AreaChart, CartesianGrid, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useLive } from "../hooks/useLive";
import { Empty } from "./ui";

const tick = { fill: "#7C8DA3", fontSize: 12 };
export const tooltipStyle = {
  contentStyle: { background: "#0C1726", border: "1px solid #1B2B42", borderRadius: 4, color: "#D5E0EC" },
  labelStyle: { color: "#7C8DA3" },
};

/** People in view and occupancy over the last `seconds` seconds, fed by WebSocket. */
export default function LiveChart({ seconds = 60, height = 220 }) {
  const { series } = useLive();
  if (!series.length) return <Empty title="Nothing to chart yet">The graph fills in once monitoring is running.</Empty>;
  const lastSec = series[series.length - 1].sec;
  const data = series
    .filter((p) => p.sec > lastSec - seconds)
    .map((p) => ({ ...p, label: `-${lastSec - p.sec}s` }));
  return (
    <div style={{ height }}>
      <ResponsiveContainer>
        <AreaChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id="g1" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#2FD5EA" stopOpacity={0.35} />
              <stop offset="1" stopColor="#2FD5EA" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#1B2B42" vertical={false} />
          <XAxis dataKey="label" tick={tick} interval="preserveStartEnd" minTickGap={40} />
          <YAxis allowDecimals={false} tick={tick} />
          <Tooltip {...tooltipStyle} />
          <Area type="monotone" dataKey="people_in_frame" name="In view" stroke="#2FD5EA" fill="url(#g1)" strokeWidth={2} isAnimationActive={false} />
          <Line type="monotone" dataKey="occupancy" name="Occupancy" stroke="#F2A93B" dot={false} strokeWidth={1.5} isAnimationActive={false} />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
