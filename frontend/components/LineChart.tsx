"use client";
import { useMemo, useState } from "react";
import { fmt } from "@/lib/api";

export type Series = { name: string; color: string; points: { x: string; y: number }[] };
const W = 720, H = 260, PAD = 10;

/** One or more lines on a shared scale. Hover to read every line at that point. */
export default function LineChart({ series, height = H, format = (v: number) => fmt(v), xLabel = (x: string) => new Date(x).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "2-digit" }), baseline, area = true }:
  { series: Series[]; height?: number; format?: (v: number) => string; xLabel?: (x: string) => string; baseline?: number; area?: boolean }) {
  const [hover, setHover] = useState<number | null>(null);
  const longest = series.reduce((a, s) => (s.points.length > a.points.length ? s : a), series[0] || { points: [] } as any);
  const n = longest?.points.length || 0;

  const geo = useMemo(() => {
    const all = series.flatMap((s) => s.points.map((p) => p.y)).concat(baseline ?? []);
    const min = Math.min(...all), max = Math.max(...all), span = max - min || 1;
    const x = (i: number, len: number) => PAD + (i / Math.max(len - 1, 1)) * (W - PAD * 2);
    const y = (v: number) => PAD + (1 - (v - min) / span) * (height - PAD * 2);
    const lines = series.map((s) => {
      const d = s.points.map((p, i) => `${i ? "L" : "M"}${x(i, s.points.length).toFixed(1)},${y(p.y).toFixed(1)}`).join("");
      return { d, fill: `${d}L${x(s.points.length - 1, s.points.length)},${height}L${PAD},${height}Z` };
    });
    return { x, y, lines, min, max };
  }, [series, height, baseline]);

  if (n < 2) return <p className="muted">Not enough data for a chart.</p>;

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setHover(Math.round(((e.clientX - r.left) / r.width * W - PAD) / (W - PAD * 2) * (n - 1)));
  };
  const h = hover === null ? null : Math.max(0, Math.min(n - 1, hover));
  const hx = h === null ? 0 : geo.x(h, n);

  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${height}`} width="100%" style={{ display: "block", touchAction: "none", overflow: "visible" }}
        onPointerMove={onMove} onPointerLeave={() => setHover(null)} role="img"
        aria-label={series.map((s) => `${s.name}: ${format(s.points[0].y)} to ${format(s.points[s.points.length - 1].y)}`).join("; ")}>
        <defs>
          {series.map((s, i) => (
            <linearGradient key={i} id={`g${i}`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0" stopColor={s.color} stopOpacity=".18" /><stop offset="1" stopColor={s.color} stopOpacity="0" />
            </linearGradient>
          ))}
        </defs>
        {[0.25, 0.5, 0.75].map((f) => <line key={f} x1={0} x2={W} y1={height * f} y2={height * f} stroke="var(--line)" strokeDasharray="2 5" />)}
        {baseline !== undefined && <line x1={0} x2={W} y1={geo.y(baseline)} y2={geo.y(baseline)} stroke="var(--ink-3)" strokeDasharray="4 4" strokeWidth=".8" />}
        {area && series.length === 1 && <path key={`a${n}`} className="area" d={geo.lines[0].fill} fill="url(#g0)" />}
        {series.map((s, i) => (
          <path key={`${s.name}${n}`} className="draw" pathLength={1} d={geo.lines[i].d} fill="none" stroke={s.color}
            strokeWidth={series.length === 1 ? 2.2 : 2} strokeLinejoin="round" strokeLinecap="round" style={{ animationDelay: `${i * 180}ms` }} />
        ))}
        {h !== null && (
          <>
            <line x1={hx} x2={hx} y1={0} y2={height} stroke="var(--ink-3)" strokeDasharray="3 3" strokeWidth=".8" />
            {series.map((s, i) => s.points[h] && <circle key={i} cx={hx} cy={geo.y(s.points[h].y)} r="5" fill="var(--paper)" stroke={s.color} strokeWidth="2.5" />)}
          </>
        )}
      </svg>
      {h !== null && (
        <div className="tooltip" style={{ left: `${(hx / W) * 100}%`, top: 0 }}>
          <div className="mono" style={{ fontSize: 11.5 }}>{xLabel(longest.points[h].x)}</div>
          {series.map((s) => s.points[h] && (
            <div key={s.name}><i style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: s.color, marginRight: 6 }} />{s.name} <b className="num">{format(s.points[h].y)}</b></div>
          ))}
        </div>
      )}
    </div>
  );
}
