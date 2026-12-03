import { money } from "@/lib/api";

type Period = { label: string; sales: number | null; profit_after_tax: number | null };

/** Sales and profit per year, side by side. Oldest on the left. */
export default function ResultsChart({ periods }: { periods: Period[] }) {
  const rows = [...periods].reverse();
  const max = Math.max(...rows.map((p) => Math.max(p.sales ?? 0, Math.abs(p.profit_after_tax ?? 0))), 1);
  const H = 170;
  return (
    <div>
      <div className="legend" style={{ marginBottom: 16 }}><span><i style={{ background: "var(--forest)" }} />Sales</span><span><i style={{ background: "var(--sun)" }} />Profit after tax</span></div>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${rows.length}, 1fr)`, gap: 14, alignItems: "end", height: H + 50 }}>
        {rows.map((p, i) => (
          <div key={p.label} style={{ textAlign: "center" }} title={`${p.label}: sales ${money(p.sales)}, profit ${money(p.profit_after_tax)}`}>
            <div style={{ display: "flex", gap: 5, alignItems: "flex-end", justifyContent: "center", height: H }}>
              <span className="col-grow" style={{ animationDelay: `${i * 90}ms`, width: 18, borderRadius: "6px 6px 2px 2px", background: "var(--forest)", height: `${((p.sales ?? 0) / max) * H}px` }} />
              <span className="col-grow" style={{ animationDelay: `${i * 90 + 50}ms`, width: 18, borderRadius: "6px 6px 2px 2px", background: (p.profit_after_tax ?? 0) < 0 ? "var(--coral)" : "var(--sun)", height: `${(Math.abs(p.profit_after_tax ?? 0) / max) * H}px` }} />
            </div>
            <div className="mono" style={{ fontSize: 12.5, marginTop: 8 }}>{p.label}</div>
            <div className="num" style={{ fontSize: 11.5, color: "var(--ink-3)" }}>{money(p.profit_after_tax)}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
