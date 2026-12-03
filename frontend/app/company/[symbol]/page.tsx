"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { fmt, getJSON, money, rs, send, signed, userId } from "@/lib/api";
import LineChart from "@/components/LineChart";
import { CountUp, Reveal } from "@/components/Motion";
import ResultsChart from "@/components/ResultsChart";


const RANGES = [{ label: "1M", days: 30 }, { label: "6M", days: 182 }, { label: "1Y", days: 365 }, { label: "3Y", days: 1095 }];

export default function CompanyPage() {
  const symbol = String(useParams().symbol).toUpperCase();
  const router = useRouter();
  const [co, setCo] = useState<any>(null);
  const [error, setError] = useState("");
  const [prices, setPrices] = useState<{ date: string; close: number }[] | null>(null);
  const [range, setRange] = useState(365);
  const [watching, setWatching] = useState(false);

  useEffect(() => {
    getJSON<any>(`/api/companies/${symbol}`).then(setCo).catch(() => setError(`We couldn't load ${symbol}. Check the ticker, or try again in a minute.`));
    getJSON<any[]>(`/api/companies/${symbol}/prices?days=1095`).then(setPrices).catch(() => setPrices([]));
    getJSON<{ symbols: string[] }>(`/api/watchlist?user_id=${userId()}`).then((w) => setWatching(w.symbols.includes(symbol))).catch(() => {});
  }, [symbol]);

  const shown = useMemo(() => {
    if (!prices) return [];
    const from = new Date(Date.now() - range * 86400000).toISOString().slice(0, 10);
    return prices.filter((p) => p.date >= from);
  }, [prices, range]);

  const toggleWatch = async () => {
    await send(`/api/watchlist/${symbol}?user_id=${userId()}`, watching ? "DELETE" : "POST").catch(() => {});
    setWatching(!watching);
  };

  if (error) return <div className="page"><div className="error-box">{error}</div></div>;
  if (!co) {
    return (
      <div className="page">
        <div className="skeleton" style={{ height: 70, width: "55%", marginBottom: 26 }} />
        <div className="grid-2"><div className="skeleton" style={{ height: 300 }} /><div className="skeleton" style={{ height: 300 }} /></div>
      </div>
    );
  }

  const q = co.quote;
  const latestRatios = co.ratios?.[0];
  const chg = q.change_pct;
  const up = shown.length > 1 && shown[shown.length - 1].close >= shown[0].close;
  const periodChg = shown.length > 1 ? (shown[shown.length - 1].close / shown[0].close - 1) * 100 : null;

  return (
    <div className="page">
      <header className="co-hero">
        <div>
          <span className="label"><span className="ticker" style={{ color: "var(--coral-2)" }}>{co.symbol}</span> · {co.sector?.toLowerCase()}</span>
          <h1>{co.name}</h1>
          <div className="answer-actions" style={{ marginTop: 14 }}>
            <button className={`btn ${watching ? "btn-sun" : "btn-ghost"} btn-sm`} onClick={toggleWatch}>{watching ? "★ Watching" : "☆ Watch"}</button>
            <button className="btn btn-primary btn-sm" onClick={() => router.push(`/research?q=${encodeURIComponent(`How is ${co.name} doing?`)}`)}>Research this company <span className="arrow">→</span></button>
            <Link className="btn btn-ghost btn-sm" href={`/calculators?c=dividend_income`}>Dividend calculator</Link>
            <Link className="btn btn-ghost btn-sm" href={`/compare?s=${co.symbol}`}>Compare</Link>
          </div>
        </div>
        <div className="co-price">
          <div className="big-num"><small>Rs</small>{q.price != null ? <CountUp value={q.price} digits={2} /> : "—"}</div>
          {chg !== null && <span className={`pill ${chg >= 0 ? "up" : "down"}`}>{signed(chg)} today</span>}
        </div>
      </header>

      <div className="grid-2">
        <Reveal className="surface card-pad" as="section">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 12 }}>
            <div>
              <h2 className="section-title" style={{ margin: 0 }}>Share price</h2>
              {periodChg !== null && <span className={`num ${periodChg >= 0 ? "up" : "down"}`} style={{ fontWeight: 600, fontSize: 14 }}>{signed(periodChg)} over this period</span>}
            </div>
            <div className="tabs">{RANGES.map((r) => <button key={r.label} className={`tab ${range === r.days ? "on" : ""}`} onClick={() => setRange(r.days)}>{r.label}</button>)}</div>
          </div>
          {prices === null ? <div className="skeleton" style={{ height: 260 }} /> :
            <LineChart series={[{ name: co.symbol, color: up ? "var(--forest)" : "var(--coral)", points: shown.map((p) => ({ x: p.date, y: p.close })) }]} format={(v) => rs(v, 2)} />}
        </Reveal>

        <Reveal className="surface card-pad" as="section" delay={80}>
          <h2 className="section-title">At a glance</h2>
          <div className="stats num">
            <Stat label="P/E ratio" value={fmt(q.pe_ttm)} hint="Price ÷ a year of profit per share" />
            <Stat label="Dividend yield" value={q.dividend_yield === null ? "—" : `${fmt(q.dividend_yield)}%`} hint="Cash paid each year vs the price" />
            <Stat label="Market value" value={money(q.market_cap)} hint="All shares together" />
            <Stat label="1-year change" value={signed(q.change_1y_pct)} hint="Price now vs a year ago" />
            {latestRatios && <Stat label={`Net margin ${latestRatios.year}`} value={latestRatios.net_margin === null ? "—" : `${fmt(latestRatios.net_margin)}%`} hint="Profit kept from each Rs 100 of sales" />}
            {latestRatios && <Stat label={`EPS growth ${latestRatios.year}`} value={signed(latestRatios.eps_growth)} hint="Change in profit per share" />}
          </div>
        </Reveal>
      </div>

      <div className="grid-2">
        <Reveal className="surface card-pad" as="section">
          <h2 className="section-title">Yearly results</h2>
          {co.annual?.length ? <ResultsChart periods={co.annual} /> : <p className="muted">No yearly results published on PSX.</p>}
        </Reveal>
        <Reveal className="surface card-pad" as="section" delay={80}>
          <h2 className="section-title">Latest quarters</h2>
          {co.quarterly?.length ? (
            <table className="data num">
              <thead><tr><th>Quarter</th><th>Sales</th><th>Profit</th><th>EPS</th></tr></thead>
              <tbody>
                {co.quarterly.map((p: any) => (
                  <tr key={p.label}><td className="mono">{p.label}</td><td>{money(p.sales)}</td><td className={(p.profit_after_tax ?? 0) < 0 ? "down" : ""}>{money(p.profit_after_tax)}</td><td>{fmt(p.eps)}</td></tr>
                ))}
              </tbody>
            </table>
          ) : <p className="muted">No quarterly results published on PSX.</p>}
        </Reveal>
      </div>

      <Reveal className="surface card-pad" as="section">
        <h2 className="section-title">Announcements</h2>
        {co.announcements?.length ? (
          <ul className="news">
            {co.announcements.map((a: any, i: number) => (
              <li key={i} style={{ animationDelay: `${Math.min(i, 10) * 40}ms` }}>
                <span className="mono muted" style={{ fontSize: 12.5 }}>{a.date ? new Date(a.date).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : ""}</span>
                {a.url ? <a href={a.url} target="_blank" rel="noreferrer">{a.title}</a> : <span>{a.title}</span>}
                <span className={`pill ${a.category === "results" ? "up" : a.category === "dividend" ? "sun" : ""}`}>{a.category.replace("_", " ")}</span>
              </li>
            ))}
          </ul>
        ) : <p className="muted">No recent announcements.</p>}
      </Reveal>

      <p className="mono muted" style={{ marginTop: 18, fontSize: 12.5 }}>
        Source: Pakistan Stock Exchange. Money in Pakistani rupees.{co.missing?.length ? ` Not available: ${co.missing.join(", ").replace(/_/g, " ")}.` : ""}
      </p>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div>
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      <div className="stat-hint">{hint}</div>
    </div>
  );
}
