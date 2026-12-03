"use client";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { download, fmt, getJSON, heat, signed, short } from "@/lib/api";
import { CountUp, Reveal } from "@/components/Motion";

type Row = { symbol: string; name: string; sector: string | null; price: number | null; change_pct: number | null; change_1y_pct: number | null; pe: number | null; dividend_yield: number | null; kse100: boolean; volume: number | null };
type Key = "symbol" | "price" | "change_pct" | "change_1y_pct" | "pe" | "dividend_yield";

const COLS: { key: Key; label: string }[] = [
  { key: "price", label: "Price" }, { key: "change_pct", label: "Today" }, { key: "change_1y_pct", label: "1 year" },
  { key: "pe", label: "P/E" }, { key: "dividend_yield", label: "Div. yield" },
];
const title = (s: string | null) => (s || "Other").toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase()).replace(/&/g, "&");

export default function Markets() {
  const router = useRouter();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState("");
  const [kse, setKse] = useState(true);
  const [q, setQ] = useState("");
  const [sector, setSector] = useState("");
  const [sort, setSort] = useState<{ key: Key; desc: boolean }>({ key: "change_pct", desc: true });
  const [limit, setLimit] = useState(40);

  useEffect(() => { getJSON<Row[]>("/api/market").then(setRows).catch(() => setError("Market data is not available right now.")); }, []);

  const live = useMemo(() => (rows || []).filter((r) => r.price && r.change_pct !== null && (!kse || r.kse100)), [rows, kse]);
  const up = live.filter((r) => r.change_pct! > 0).length, down = live.filter((r) => r.change_pct! < 0).length;
  const avg = live.length ? live.reduce((a, r) => a + r.change_pct!, 0) / live.length : 0;

  const sectors = useMemo(() => {
    const m = new Map<string, Row[]>();
    live.forEach((r) => m.set(title(r.sector), [...(m.get(title(r.sector)) || []), r]));
    return [...m.entries()].map(([name, rs]) => ({ name, rows: rs, avg: rs.reduce((a, r) => a + r.change_pct!, 0) / rs.length }))
      .sort((a, b) => b.rows.length - a.rows.length);
  }, [live]);
  const bySector = [...sectors].sort((a, b) => b.avg - a.avg);
  const maxAbs = Math.max(...bySector.map((s) => Math.abs(s.avg)), 0.1);
  const best = bySector[0];

  const movers = [...live].sort((a, b) => b.change_pct! - a.change_pct!);
  const gainers = movers.slice(0, 7), losers = movers.slice(-7).reverse();
  const moverMax = Math.max(...[...gainers, ...losers].map((r) => Math.abs(r.change_pct!)), 0.1);

  const table = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return (rows || [])
      .filter((r) => r.price && (!kse || r.kse100) && (!sector || title(r.sector) === sector))
      .filter((r) => !needle || r.symbol.toLowerCase().includes(needle) || r.name.toLowerCase().includes(needle))
      .sort((a, b) => {
        const x = a[sort.key], y = b[sort.key];
        if (x === null) return 1;
        if (y === null) return -1;
        return (x < y ? -1 : x > y ? 1 : 0) * (sort.desc ? -1 : 1);
      });
  }, [rows, kse, sector, q, sort]);

  const open = (s: string) => router.push(`/company/${s}`);

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <span className="label">Markets · today</span>
          <h1>The exchange, <span className="script">at a glance</span>.</h1>
          <p>Every listed company, from the PSX screener. Updated through the trading day, refreshed every five minutes here.</p>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <div className="tabs">
            <button className={`tab ${kse ? "on" : ""}`} onClick={() => setKse(true)}>KSE-100</button>
            <button className={`tab ${!kse ? "on" : ""}`} onClick={() => setKse(false)}>All shares</button>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={() => download(`/api/export/market.csv`)}>Export CSV ↓</button>
        </div>
      </header>

      {error && <div className="error-box">{error}</div>}
      {!rows && !error && <div className="skeleton" style={{ height: 420 }} />}

      {rows && (
        <>
          <div className="breadth stagger">
            <div className="surface stat-card">
              <span className="label">Going up</span><b className="up"><CountUp value={up} /></b><small>of {live.length} shares</small>
              <div className="breadth-bar"><i style={{ width: `${(up / Math.max(live.length, 1)) * 100}%`, background: "var(--forest)" }} /><i style={{ width: `${((live.length - up - down) / Math.max(live.length, 1)) * 100}%`, background: "var(--line-2)", animationDelay: ".2s" }} /><i style={{ width: `${(down / Math.max(live.length, 1)) * 100}%`, background: "var(--coral)", animationDelay: ".4s" }} /></div>
            </div>
            <div className="surface stat-card"><span className="label">Going down</span><b className="down"><CountUp value={down} /></b><small>{live.length - up - down} unchanged</small></div>
            <div className="surface stat-card"><span className="label">Average move</span><b className={avg >= 0 ? "up" : "down"}>{signed(avg)}</b><small>simple average, not the index</small></div>
            <div className="surface stat-card"><span className="label">Best sector</span><b style={{ fontSize: 26, lineHeight: 1.15 }}>{best?.name || "—"}</b><small className="up">{best ? signed(best.avg) : ""}</small></div>
          </div>

          <Reveal className="surface card-pad" as="section">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", flexWrap: "wrap", gap: 10, marginBottom: 14 }}>
              <h2 className="section-title" style={{ margin: 0 }}>Heatmap</h2>
              <div className="legend"><span><i style={{ background: "var(--coral)" }} />Falling</span><span><i style={{ background: "var(--ivory-2)" }} />Flat</span><span><i style={{ background: "var(--forest)" }} />Rising</span><span className="muted">Click a tile to open the company</span></div>
            </div>
            <div className="heatmap">
              {sectors.filter((s) => kse || s.rows.length >= 4).slice(0, kse ? 40 : 18).map((s) => (
                <div className="heat-group" key={s.name} style={{ flexBasis: Math.min(80 + s.rows.length * 48, 520) }}>
                  <span className="heat-group-name" title={s.name}>{s.name}</span>
                  <div className="heat-tiles">
                    {s.rows.slice(0, kse ? 99 : 14).map((r, i) => (
                      <button key={r.symbol} className="heat-tile" style={{ ...heat(r.change_pct), flexBasis: 70, border: 0, animationDelay: `${Math.min(i, 20) * 18}ms` }} title={`${r.name}: ${signed(r.change_pct)}`} onClick={() => open(r.symbol)}>
                        <b>{r.symbol}</b><span className="num">{signed(r.change_pct)}</span>
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </Reveal>

          <div className="grid-2" style={{ marginTop: 22 }}>
            <Reveal className="surface card-pad" as="section">
              <h2 className="section-title">Biggest moves today</h2>
              <div className="movers">
                {[{ name: "Rising", list: gainers, color: "var(--forest)" }, { name: "Falling", list: losers, color: "var(--coral)" }].map((g) => (
                  <div key={g.name}>
                    <span className="label">{g.name}</span>
                    {g.list.map((r, i) => (
                      <div key={r.symbol} className="mover" onClick={() => open(r.symbol)}>
                        <span><span className="ticker">{r.symbol}</span> <span className="muted" style={{ fontSize: 12.5 }}>{short(r.name).slice(0, 22)}</span></span>
                        <b className={`num ${r.change_pct! >= 0 ? "up" : "down"}`}>{signed(r.change_pct)}</b>
                        <span className="mover-bar"><i style={{ width: `${(Math.abs(r.change_pct!) / moverMax) * 100}%`, background: g.color, animationDelay: `${i * 60}ms` }} /></span>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            </Reveal>
            <Reveal className="surface card-pad" as="section" delay={100}>
              <h2 className="section-title">Sectors today</h2>
              <p className="muted" style={{ margin: "-8px 0 12px", fontSize: 13.5 }}>Average move of the shares in each sector. Click one to filter the table.</p>
              {bySector.slice(0, 14).map((s, i) => (
                <div key={s.name} className={`sector-row ${sector === s.name ? "on" : ""}`} onClick={() => { setSector(sector === s.name ? "" : s.name); document.getElementById("screener")?.scrollIntoView({ behavior: "smooth" }); }}>
                  <span className="name" title={s.name}>{s.name}</span>
                  <span className="diverge">
                    <i style={s.avg >= 0
                      ? { left: "50%", width: `${(s.avg / maxAbs) * 50}%`, background: "var(--forest)", transformOrigin: "left", animationDelay: `${i * 40}ms` }
                      : { right: "50%", width: `${(-s.avg / maxAbs) * 50}%`, background: "var(--coral)", transformOrigin: "right", animationDelay: `${i * 40}ms` }} />
                  </span>
                  <b className={`num ${s.avg >= 0 ? "up" : "down"}`} style={{ textAlign: "right" }}>{signed(s.avg)}</b>
                </div>
              ))}
            </Reveal>
          </div>

          <Reveal className="surface card-pad" as="section">
            <div id="screener" style={{ scrollMarginTop: 90 }} />
            <h2 className="section-title">Screener</h2>
            <div className="toolbar">
              <input className="input" placeholder="Search by name or ticker" value={q} onChange={(e) => setQ(e.target.value)} />
              <select className="select" value={sector} onChange={(e) => setSector(e.target.value)}>
                <option value="">All sectors</option>
                {[...sectors].sort((a, b) => a.name.localeCompare(b.name)).map((s) => <option key={s.name}>{s.name}</option>)}
              </select>
              <span className="muted" style={{ fontSize: 13 }}>{table.length} companies</span>
            </div>
            <div style={{ overflowX: "auto" }}>
              <table className="data num">
                <thead>
                  <tr>
                    <th className={`sortable ${sort.key === "symbol" ? "sorted" : ""}`} onClick={() => setSort({ key: "symbol", desc: sort.key === "symbol" ? !sort.desc : false })}>Company</th>
                    <th className="hide-sm" style={{ textAlign: "left" }}>Sector</th>
                    {COLS.map((c) => (
                      <th key={c.key} className={`sortable ${sort.key === c.key ? "sorted" : ""}`} onClick={() => setSort({ key: c.key, desc: sort.key === c.key ? !sort.desc : true })}>
                        {c.label} {sort.key === c.key ? (sort.desc ? "↓" : "↑") : ""}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {table.slice(0, limit).map((r) => (
                    <tr key={r.symbol} className="link" onClick={() => open(r.symbol)}>
                      <td><span className="co-cell"><b>{r.symbol}</b><span>{r.name}</span></span></td>
                      <td className="hide-sm muted" style={{ textAlign: "left", fontSize: 13 }}>{title(r.sector)}</td>
                      <td>{fmt(r.price)}</td>
                      <td className={(r.change_pct ?? 0) >= 0 ? "up" : "down"}>{signed(r.change_pct)}</td>
                      <td className={(r.change_1y_pct ?? 0) >= 0 ? "up" : "down"}>{signed(r.change_1y_pct)}</td>
                      <td>{fmt(r.pe, 1)}</td>
                      <td>{r.dividend_yield ? `${fmt(r.dividend_yield)}%` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {table.length > limit && <div style={{ textAlign: "center", marginTop: 18 }}><button className="btn btn-ghost btn-sm" onClick={() => setLimit(limit + 60)}>Show more</button></div>}
          </Reveal>
        </>
      )}
    </div>
  );
}
