"use client";
import { useMemo, useState } from "react";
import { fmt } from "@/lib/api";

type Point = { date: string; close: number };
const W = 640, H = 220, PAD = 8;

/** Closing prices as one calm line. Hover (or tap) to read a day. */
export default function PriceChart({ points }: { points: Point[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const { path, area, xs, ys, min, max } = useMemo(() => {
    const closes = points.map((p) => p.close);
    const min = Math.min(...closes), max = Math.max(...closes);
    const span = max - min || 1;
    const xs = points.map((_, i) => PAD + (i / Math.max(points.length - 1, 1)) * (W - PAD * 2));
    const ys = closes.map((c) => PAD + (1 - (c - min) / span) * (H - PAD * 2));
    const path = xs.map((x, i) => `${i ? "L" : "M"}${x.toFixed(1)},${ys[i].toFixed(1)}`).join("");
    return { path, area: `${path}L${xs[xs.length - 1]},${H}L${xs[0]},${H}Z`, xs, ys, min, max };
  }, [points]);

  if (points.length < 2) return <p className="stat-hint">No price history available.</p>;
  const up = points[points.length - 1].close >= points[0].close;
  const color = up ? "var(--up)" : "var(--down)";
  const p = hover !== null ? points[hover] : points[points.length - 1];

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const x = ((e.clientX - r.left) / r.width) * W;
    let best = 0;
    xs.forEach((v, i) => { if (Math.abs(v - x) < Math.abs(xs[best] - x)) best = i; });
    setHover(best);
  };

  return (
    <div>
      <div className="chart-tip num">
        <b>Rs {fmt(p.close)}</b> · {new Date(p.date).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ display: "block", touchAction: "none" }}
        onPointerMove={onMove} onPointerLeave={() => setHover(null)} role="img"
        aria-label={`Price from ${fmt(points[0].close)} to ${fmt(points[points.length - 1].close)}, low ${fmt(min)}, high ${fmt(max)}`}>
        <defs>
          <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" stopColor={color} stopOpacity=".12" />
            <stop offset="1" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        <path key={`a${points.length}`} className="area" d={area} fill="url(#fill)" />
        <path key={`l${points.length}`} className="draw" pathLength={1} d={path} fill="none" stroke={color} strokeWidth="1.75" strokeLinejoin="round" />
        {hover !== null && (
          <>
            <line x1={xs[hover]} x2={xs[hover]} y1={0} y2={H} stroke="var(--line-2)" strokeDasharray="3 3" />
            <circle cx={xs[hover]} cy={ys[hover]} r="4.5" fill="var(--surface)" stroke={color} strokeWidth="2" />
          </>
        )}
      </svg>
      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12.5, color: "var(--ink-3)", marginTop: 6 }} className="num">
        <span>Low Rs {fmt(min)}</span><span>High Rs {fmt(max)}</span>
      </div>
    </div>
  );
}
