"use client";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { fmt, getJSON, money, send, signed, userId } from "@/lib/api";
import PriceChart from "@/components/PriceChart";
import ResultsChart from "@/components/ResultsChart";
import { refreshSidebar } from "@/components/Sidebar";
import { Back } from "@/components/Icons";

const RANGES = [{ label: "1M", days: 30 }, { label: "6M", days: 182 }, { label: "1Y", days: 365 }];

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
    getJSON<any[]>(`/api/companies/${symbol}/prices?days=365`).then(setPrices).catch(() => setPrices([]));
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
    refreshSidebar();
  };

  if (error) return <div className="company"><Link href="/" className="back"><Back /> Back to research</Link><div className="error-box">{error}</div></div>;
  if (!co) {
    return (
      <div className="company">
        <div className="skeleton" style={{ height: 70, width: "55%", marginBottom: 26 }} />
        <div className="grid-2"><div className="skeleton" style={{ height: 300 }} /><div className="skeleton" style={{ height: 300 }} /></div>
      </div>
    );
  }

  const q = co.quote;
  const latestRatios = co.ratios?.[0];
  const chg = q.change_pct;

  return (
    <div className="company">
      <Link href="/" className="back"><Back /> Back to research</Link>

      <header className="co-head">
        <div>
          <span className="co-sym">{co.symbol}</span>
          <h1 className="co-name">{co.name}</h1>
          <div className="co-sector">{co.sector ? co.sector.charAt(0) + co.sector.slice(1).toLowerCase() : ""}</div>
        </div>
        <div className="co-price num">
          <div className="big"><small>Rs</small>{fmt(q.price)}</div>
          {chg !== null && <span className={`chg ${chg >= 0 ? "up" : "down"}`}>{signed(chg)} today</span>}
          <div className="co-actions">
            <button className="btn" onClick={toggleWatch}>{watching ? "Watching ✓" : "Watch"}</button>
            <button className="btn primary" onClick={() => router.push(`/?q=${encodeURIComponent(`How is ${co.name} doing?`)}`)}>Research this company</button>
          </div>
        </div>
      </header>

      <div className="grid-2">
        <section className="panel">
          <div className="chart-head">
            <h2>Share price</h2>
            <div className="ranges">
              {RANGES.map((r) => <button key={r.label} className={`range ${range === r.days ? "on" : ""}`} onClick={() => setRange(r.days)}>{r.label}</button>)}
            </div>
          </div>
          {prices === null ? <div className="skeleton" style={{ height: 230 }} /> : <PriceChart points={shown} />}
        </section>

        <section className="panel">
          <h2>At a glance</h2>
          <div className="stats num">
            <Stat label="P/E ratio" value={fmt(q.pe_ttm)} hint="Price ÷ yearly profit per share" />
            <Stat label="Dividend yield" value={q.dividend_yield === null ? "—" : `${fmt(q.dividend_yield)}%`} hint="Cash paid out each year vs price" />
            <Stat label="Market value" value={money(q.market_cap)} hint="All shares together" />
            <Stat label="1-year change" value={signed(q.change_1y_pct)} hint="Price now vs a year ago" />
            {latestRatios && <Stat label={`Net margin ${latestRatios.year}`} value={latestRatios.net_margin === null ? "—" : `${fmt(latestRatios.net_margin)}%`} hint="Profit kept from each Rs 100 of sales" />}
            {latestRatios && <Stat label={`EPS growth ${latestRatios.year}`} value={signed(latestRatios.eps_growth)} hint="Change in profit per share" />}
          </div>
        </section>
      </div>

      <div className="grid-2">
        <section className="panel">
          <h2>Yearly results</h2>
          {co.annual?.length ? <ResultsChart periods={co.annual} /> : <p className="stat-hint">No yearly results published on PSX.</p>}
        </section>
        <section className="panel">
          <h2>Latest quarters</h2>
          {co.quarterly?.length ? (
            <table className="plain num">
              <thead><tr><th>Quarter</th><th>Sales</th><th>Profit</th><th>EPS</th></tr></thead>
              <tbody>
                {co.quarterly.map((p: any) => (
                  <tr key={p.label}><td>{p.label}</td><td>{money(p.sales)}</td><td>{money(p.profit_after_tax)}</td><td>{fmt(p.eps)}</td></tr>
                ))}
              </tbody>
            </table>
          ) : <p className="stat-hint">No quarterly results published on PSX.</p>}
        </section>
      </div>

      <section className="panel">
        <h2>Announcements</h2>
        {co.announcements?.length ? (
          <ul className="news">
            {co.announcements.map((a: any, i: number) => (
              <li key={i}>
                <span className="news-date">{a.date ? new Date(a.date).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : ""}</span>
                {a.url ? <a href={a.url} target="_blank" rel="noreferrer">{a.title}</a> : <span>{a.title}</span>}
                <span className={`pill ${a.category}`}>{a.category.replace("_", " ")}</span>
              </li>
            ))}
          </ul>
        ) : <p className="stat-hint">No recent announcements.</p>}
      </section>

      <p className="stat-hint" style={{ marginTop: 18 }}>
        Source: Pakistan Stock Exchange. Money in Pakistani rupees.{co.missing?.length ? ` Not available: ${co.missing.join(", ").replace(/_/g, " ")}.` : ""}
      </p>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint: string }) {
  return (
    <div className="stat">
      <div className="stat-label">{label}</div>
      <div className="stat-value">{value}</div>
      <div className="stat-hint">{hint}</div>
    </div>
  );
}
