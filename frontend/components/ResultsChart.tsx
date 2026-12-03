import { money } from "@/lib/api";

type Period = { label: string; sales: number | null; profit_after_tax: number | null };

/** Sales and profit per year, side by side. Oldest on the left. */
export default function ResultsChart({ periods }: { periods: Period[] }) {
  const rows = [...periods].reverse();
  const max = Math.max(...rows.map((p) => Math.max(p.sales ?? 0, Math.abs(p.profit_after_tax ?? 0))), 1);
  const H = 150;
  return (
    <div>
      <div className="legend"><span><i style={{ background: "var(--accent)" }} />Sales</span><span><i style={{ background: "#9cc3b4" }} />Profit after tax</span></div>
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${rows.length}, 1fr)`, gap: 14, alignItems: "end", height: H + 46 }}>
        {rows.map((p, i) => (
          <div key={p.label} style={{ textAlign: "center" }} title={`${p.label}: sales ${money(p.sales)}, profit ${money(p.profit_after_tax)}`}>
            <div style={{ display: "flex", gap: 4, alignItems: "flex-end", justifyContent: "center", height: H }}>
              <span className="col-bar" style={{ animationDelay: `${i * 80}ms`, width: 14, borderRadius: 3, background: "var(--accent)", height: `${((p.sales ?? 0) / max) * H}px` }} />
              <span className="col-bar" style={{ animationDelay: `${i * 80 + 40}ms`, width: 14, borderRadius: 3, background: (p.profit_after_tax ?? 0) < 0 ? "var(--down)" : "#9cc3b4", height: `${(Math.abs(p.profit_after_tax ?? 0) / max) * H}px` }} />
            </div>
            <div style={{ fontWeight: 600, fontSize: 12.5, marginTop: 8 }}>{p.label}</div>
            <div className="num" style={{ fontSize: 11.5, color: "var(--ink-3)" }}>{money(p.profit_after_tax)}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
