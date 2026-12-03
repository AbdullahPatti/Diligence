"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { download, fmt, getJSON, money, saveNote, SERIES, short } from "@/lib/api";
import LineChart from "@/components/LineChart";
import Picker from "@/components/Picker";
import { Reveal } from "@/components/Motion";

const RANGES = [{ label: "3M", days: 91 }, { label: "6M", days: 182 }, { label: "1Y", days: 365 }, { label: "3Y", days: 1095 }];
const HINTS: Record<string, string> = {
  price: "What one share costs today", pe_ttm: "Price ÷ a year of profit per share. Lower can mean cheaper",
  dividend_yield: "Yearly cash paid out, as % of the price", sales_growth_pct: "Change in sales vs the year before",
  profit_growth_pct: "Change in profit vs the year before", net_margin_pct: "Profit kept from every Rs 100 of sales",
};

function Compare() {
  const router = useRouter();
  const params = useSearchParams();
  const symbols = (params.get("s") || "").split(",").map((s) => s.trim().toUpperCase()).filter(Boolean).slice(0, 4);
  const [days, setDays] = useState(365);
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const key = symbols.join(",");

  useEffect(() => {
    setData(null); setError(""); setSaved(false);
    if (!symbols.length) return;
    getJSON<any>(`/api/compare?symbols=${key}&days=${days}`).then(setData).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, days]);

  const setSymbols = (list: string[]) => router.replace(list.length ? `/compare?s=${list.join(",")}` : "/compare", { scroll: false });
  const color = (s: string) => SERIES[symbols.indexOf(s) % SERIES.length];

  const series = data ? Object.entries(data.prices as Record<string, any[]>).map(([s, pts]) => ({ name: s, color: color(s), points: pts.map((p) => ({ x: p.date, y: p.index })) })) : [];
  const perf = series.map((s) => ({ name: s.name, change: s.points.length ? s.points[s.points.length - 1].y - 100 : 0 })).sort((a, b) => b.change - a.change);

  const save = async () => {
    const lines = [`Comparison of ${symbols.join(", ")}.`, "", ...data.comparison.map((r: any) => `- **${r.label}**: ${symbols.map((s) => `${s} ${fmt(r.values[s])}`).join(", ")}${r.leader ? ` (leads: ${r.leader})` : ""}`)];
    if (perf.length) lines.push("", `Price over the period: ${perf.map((p) => `${p.name} ${p.change >= 0 ? "+" : ""}${p.change.toFixed(1)}%`).join(", ")}.`);
    await saveNote(`Compare ${symbols.join(" vs ")}`, lines.join("\n"), symbols);
    setSaved(true);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <span className="label">Compare</span>
          <h1>Side by <span className="script">side</span>.</h1>
          <p>Pick up to four companies. Prices are rebased to 100 at the start, so the lines show who did better, not who costs more.</p>
        </div>
      </header>

      <div className="surface card-pad" style={{ display: "grid", gap: 14, marginBottom: 22, position: "relative", zIndex: 5 }}>
        <div className="chosen">
          {symbols.map((s) => (
            <span key={s} className="chosen-chip">
              <i style={{ background: color(s) }} /><span className="ticker">{s}</span>
              <button aria-label={`Remove ${s}`} onClick={() => setSymbols(symbols.filter((x) => x !== s))}>×</button>
            </span>
          ))}
          {!symbols.length && <span className="muted">Nothing picked yet. Try <Link href="/compare?s=FFC,EFERT,FATIMA" style={{ textDecoration: "underline" }}>fertilisers</Link>, <Link href="/compare?s=MEBL,MCB,HBL" style={{ textDecoration: "underline" }}>banks</Link> or <Link href="/compare?s=LUCK,DGKC,MLCF" style={{ textDecoration: "underline" }}>cement</Link>.</span>}
        </div>
        <Picker disabled={symbols.length >= 4} placeholder={symbols.length >= 4 ? "Four is the most you can compare" : undefined}
          onPick={(h) => !symbols.includes(h.symbol) && setSymbols([...symbols, h.symbol])} />
      </div>

      {error && <div className="error-box">{error}</div>}
      {symbols.length > 0 && !data && !error && <div className="skeleton" style={{ height: 360 }} />}

      {data && (
        <>
          <Reveal className="surface card-pad" as="section">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 6 }}>
              <h2 className="section-title" style={{ margin: 0 }}>Price race</h2>
              <div className="tabs">{RANGES.map((r) => <button key={r.label} className={`tab ${days === r.days ? "on" : ""}`} onClick={() => setDays(r.days)}>{r.label}</button>)}</div>
            </div>
            <div className="legend" style={{ marginBottom: 14 }}>
              {perf.map((p) => <span key={p.name}><i style={{ background: color(p.name) }} />{p.name} <b className={`num ${p.change >= 0 ? "up" : "down"}`}>{p.change >= 0 ? "+" : ""}{p.change.toFixed(1)}%</b></span>)}
            </div>
            {series.length ? <LineChart series={series} baseline={100} format={(v) => `${(v - 100 >= 0 ? "+" : "")}${(v - 100).toFixed(1)}%`} /> : <p className="muted">No price history available.</p>}
          </Reveal>

          <div className="metric-grid stagger" style={{ marginTop: 22 }}>
            {data.comparison.map((row: any) => {
              const vals = symbols.filter((s) => s in data.companies).map((s) => ({ s, v: row.values[s] as number | null }));
              const max = Math.max(...vals.map((x) => Math.abs(x.v ?? 0)), 0.0001);
              return (
                <div key={row.key} className="surface metric-card">
                  <h4>{row.label}</h4>
                  <div className="hint">{HINTS[row.key]}</div>
                  {vals.map(({ s, v }, i) => (
                    <div className="mbar" key={s}>
                      <span className="ticker">{s}</span>
                      <span className="mbar-track"><i style={{ width: `${(Math.abs(v ?? 0) / max) * 100}%`, background: (v ?? 0) < 0 ? "var(--coral)" : color(s), animationDelay: `${i * 120}ms` }} /></span>
                      <span className="num" style={{ textAlign: "right", fontWeight: 600 }}>{fmt(v)}{row.leader === s && symbols.length > 1 && <span className="crown">TOP</span>}</span>
                    </div>
                  ))}
                </div>
              );
            })}
          </div>

          <Reveal className="surface card-pad" as="section" >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
              <h2 className="section-title" style={{ margin: 0 }}>The companies</h2>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                <button className="btn btn-ghost btn-sm" onClick={() => download(`/api/export/compare.csv?symbols=${key}`)}>Download CSV ↓</button>
                <button className="btn btn-ghost btn-sm" onClick={save} disabled={saved}>{saved ? "Saved to Library ✓" : "Save as note"}</button>
                <Link className="btn btn-primary btn-sm" href={`/research?q=${encodeURIComponent(`Compare ${symbols.join(" and ")}`)}`}>Ask for a written brief <span className="arrow">→</span></Link>
              </div>
            </div>
            <table className="data num" style={{ marginTop: 14 }}>
              <thead><tr><th>Company</th><th className="hide-sm" style={{ textAlign: "left" }}>Sector</th><th>Price</th><th>Market value</th><th>Latest year</th></tr></thead>
              <tbody>
                {symbols.filter((s) => data.companies[s]).map((s) => {
                  const c = data.companies[s];
                  return (
                    <tr key={s} className="link" onClick={() => router.push(`/company/${s}`)}>
                      <td><span className="co-cell"><b style={{ color: color(s) }}>{s}</b><span>{short(c.name)}</span></span></td>
                      <td className="hide-sm muted" style={{ textAlign: "left" }}>{c.sector?.toLowerCase()}</td>
                      <td>{fmt(c.quote.price)}</td>
                      <td>{money(c.quote.market_cap)}</td>
                      <td className="mono">{c.annual?.[0]?.label || "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {Object.keys(data.errors).length > 0 && <p className="muted">Could not load: {Object.keys(data.errors).join(", ")}</p>}
          </Reveal>
        </>
      )}
    </div>
  );
}

export default function Page() { return <Suspense><Compare /></Suspense>; }
