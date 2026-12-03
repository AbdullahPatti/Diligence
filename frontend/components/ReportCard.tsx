import Link from "next/link";
import { fmt } from "@/lib/api";
import { Shield } from "./Icons";

export type Row = { key: string; label: string; values: Record<string, number | null>; leader: string | null };
export type Report = { comparison: Row[]; verified: boolean; as_of: string | null; companies: Record<string, any> };

// One plain sentence per metric, for readers who are new to this.
const HINTS: Record<string, string> = {
  price: "What one share costs today",
  pe_ttm: "Lower can mean cheaper for each rupee of profit",
  dividend_yield: "Yearly cash paid out, as % of the price",
  sales_growth_pct: "Change in sales vs the year before",
  profit_growth_pct: "Change in profit vs the year before",
  net_margin_pct: "Profit kept from every 100 rupees of sales",
};

export default function ReportCard({ report }: { report: Report }) {
  const symbols = Object.keys(report.companies);
  if (!symbols.length) return null;
  const single = symbols.length === 1;

  return (
    <div className="surface report">
      <div className="report-head">
        <span className="serif">The numbers</span>
        <span className={`verified ${report.verified ? "" : "warn"}`}>
          <Shield /> {report.verified ? "Every figure checked against PSX" : "Some figures unverified"}
        </span>
      </div>
      <div className="report-head" style={{ paddingTop: 0 }}>
        <div className="chosen">
          {symbols.map((s) => (
            <Link key={s} href={`/company/${s}`} className="chosen-chip" style={{ paddingRight: 13 }}>
              <span className="ticker">{s}</span><span>{report.companies[s]?.name?.replace(/ (Company )?Limited$/i, "") || ""}</span>
            </Link>
          ))}
        </div>
      </div>

      <table className="data num">
        <thead>
          <tr>
            <th>Metric</th>
            {symbols.map((s) => <th key={s}>{s}</th>)}
          </tr>
        </thead>
        <tbody>
          {report.comparison.map((row, r) => {
            const max = Math.max(...symbols.map((s) => Math.abs(row.values[s] ?? 0)), 0.0001);
            return (
              <tr key={row.key} style={{ animationDelay: `${120 + r * 60}ms` }}>
                <td>
                  {row.label}
                  <span className="metric-hint">{HINTS[row.key]}</span>
                </td>
                {symbols.map((s) => {
                  const v = row.values[s];
                  const lead = !single && row.leader === s;
                  return (
                    <td key={s} className={lead ? "leader" : ""}>
                      <span className="cell">
                        
                        <b style={{ color: v !== null && v < 0 ? "var(--down)" : undefined }}>{fmt(v)}{lead && <span className="crown">TOP</span>}</b>
                        {!single && v !== null && <span className="cbar"><i style={{ width: `${(Math.abs(v) / max) * 100}%`, animationDelay: `${300 + r * 60}ms` }} /></span>}
                      </span>
                    </td>
                  );
                })}
              </tr>
            );
          })}
        </tbody>
      </table>

      <div className="mono muted" style={{ fontSize: 12, marginTop: 12 }}>Source: dps.psx.com.pk · Open a company for its charts and news</div>
    </div>
  );
}
