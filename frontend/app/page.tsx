"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { getJSON, post, fmt, heat, rs, signed, short } from "@/lib/api";
import LineChart from "@/components/LineChart";
import { CountUp, Reveal } from "@/components/Motion";

type Row = { symbol: string; name: string; price: number | null; change_pct: number | null; kse100: boolean };

const FEATURES = [
  {
    kicker: "Research", title: "Ask in plain words. Get the numbers, checked.",
    text: "Type “How is Lucky Cement doing?” and watch Diligence find the company, read its PSX filings and write a short brief. A checker compares every figure against the source before you see it.",
    href: "/research", cta: "Ask a question", visual: "research",
  },
  {
    kicker: "Markets", title: "The whole exchange on one calm page.",
    text: "A heatmap of the KSE-100 by sector, today’s biggest movers, and a screener you can sort by dividend yield, P/E or the past year. Export any of it to a spreadsheet.",
    href: "/markets", cta: "Open markets", visual: "markets",
  },
  {
    kicker: "Compare", title: "Put up to four companies side by side.",
    text: "Price lines start at the same point, so you can see who actually did better. Then sales growth, margins and dividends, with the leader on each one marked.",
    href: "/compare?s=FFC,EFERT,FATIMA", cta: "Compare fertilisers", visual: "compare",
  },
  {
    kicker: "Calculators", title: "The maths, done exactly. Never guessed.",
    text: "Dividend income from an amount, how many shares you can buy, your real return with dividends, and how savings grow. The AI calls these same calculators when you ask in chat.",
    href: "/calculators", cta: "Try a calculator", visual: "calc",
  },
];

export default function Landing() {
  const [tape, setTape] = useState<Row[]>([]);
  const [prices, setPrices] = useState<{ x: string; y: number }[]>([]);
  const [calc, setCalc] = useState<any>(null);
  const [ffc, setFfc] = useState<any>(null);

  useEffect(() => {
    getJSON<Row[]>("/api/market").then((rows) => setTape(rows.filter((r) => r.kse100 && r.change_pct !== null).slice(0, 40))).catch(() => {});
    getJSON<{ date: string; close: number }[]>("/api/companies/FFC/prices?days=182").then((p) => setPrices(p.map((x) => ({ x: x.date, y: x.close })))).catch(() => {});
    getJSON<any>("/api/companies/FFC").then((c) => {
      setFfc(c);
      if (c.quote.price && c.quote.dividend_yield)
        post("/api/calc/dividend_income", { args: { amount_pkr: 100000, price: c.quote.price, dividend_yield_pct: c.quote.dividend_yield } }).then(setCalc).catch(() => {});
    }).catch(() => {});
  }, []);

  return (
    <>
      <section className="hero">
        <div>
          <span className="hero-badge"><span className="live-dot" /> Live from the Pakistan Stock Exchange</span>
          <h1>Know a company <span className="hl">before</span> you <span className="script">trust</span> it.</h1>
          <p className="hero-sub">
            Diligence reads PSX filings for you, checks every number, and explains what matters in plain English.
            Research, compare, calculate and keep notes, all in one place.
          </p>
          <div className="hero-ctas">
            <Link href="/research" className="btn btn-primary">Start researching <span className="arrow">→</span></Link>
            <Link href="/markets" className="btn btn-ghost">See today’s market</Link>
          </div>
          <div className="hero-proof">
            <div><b><CountUp value={650} suffix="+" /></b><span>listed companies</span></div>
            <div><b><CountUp value={100} suffix="%" /></b><span>of figures checked</span></div>
            <div><b>0</b><span>buy or sell tips</span></div>
          </div>
        </div>

        <div className="stage" aria-hidden="true">
          <div className="surface stage-chart">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 12 }}>
              <div>
                <span className="ticker">FFC · 6 months</span>
                <div className="serif" style={{ fontSize: 22 }}>{ffc ? short(ffc.name) : "Fauji Fertilizer"}</div>
              </div>
              <div style={{ textAlign: "right" }}>
                <div className="display num" style={{ fontSize: 30 }}>{ffc ? fmt(ffc.quote.price) : "—"}</div>
                {ffc?.quote.change_1y_pct != null && <span className={`pill ${ffc.quote.change_1y_pct >= 0 ? "up" : "down"}`}>{signed(ffc.quote.change_1y_pct)} in a year</span>}
              </div>
            </div>
            {prices.length > 1 ? <LineChart series={[{ name: "FFC", color: "var(--forest)", points: prices }]} height={200} /> : <div className="skeleton" style={{ height: 200 }} />}
          </div>

          <div className="surface stage-ask">
            <span className="label">You asked</span>
            <div className="serif">If I put Rs 100,000 into FFC, what dividends would I get?</div>
          </div>

          <div className="surface stage-receipt">
            <span className="stamp">CHECKED</span>
            <span className="label" style={{ color: "var(--coral-2)" }}>dividend_income()</span>
            <div className="mono" style={{ marginTop: 8 }}>
              <div className="receipt-row"><span>shares</span><span>{calc ? calc.shares : "…"}</span></div>
              <div className="receipt-row"><span>cost</span><span>{calc ? rs(calc.cost_pkr) : "…"}</span></div>
              <div className="receipt-row"><span>per year</span><b style={{ color: "var(--forest)" }}>{calc ? rs(calc.yearly_income_pkr) : "…"}</b></div>
              <div className="receipt-row" style={{ border: 0 }}><span>per month</span><span>{calc ? rs(calc.monthly_average_pkr) : "…"}</span></div>
            </div>
          </div>

          <div className="sticker-badge" style={{ right: 30, top: -6 }}>no tips, just facts</div>
        </div>
      </section>

      {tape.length > 0 && (
        <div className="tape">
          <div className="tape-track">
            {[...tape, ...tape].map((r, i) => (
              <Link key={i} href={`/company/${r.symbol}`} className="tape-item" aria-hidden={i >= tape.length}>
                <span className="ticker">{r.symbol}</span>
                <span className="num">{fmt(r.price)}</span>
                <span className={`num ${(r.change_pct ?? 0) >= 0 ? "up" : "down"}`} style={{ fontWeight: 600 }}>{(r.change_pct ?? 0) >= 0 ? "▲" : "▼"} {signed(r.change_pct)}</span>
              </Link>
            ))}
          </div>
        </div>
      )}

      <section className="band">
        <Reveal className="band-head">
          <span className="label">What you can do</span>
          <h2>More than a chatbot. A whole <span className="script">research desk</span>.</h2>
          <p>Every page uses the same live PSX data and the same checked maths, so the chat, the charts and your exports always agree.</p>
        </Reveal>
        <div>
          {FEATURES.map((f, i) => (
            <Reveal key={f.kicker} className="feature">
              <div className="feature-text">
                <span className="feature-num">0{i + 1} · {f.kicker}</span>
                <h3>{f.title}</h3>
                <p>{f.text}</p>
                <Link href={f.href} className="btn btn-ghost">{f.cta} <span className="arrow">→</span></Link>
              </div>
              <div className="surface feature-visual"><Visual kind={f.visual} tape={tape} /></div>
            </Reveal>
          ))}
        </div>
      </section>

      <section className="band" style={{ paddingTop: 20 }}>
        <Reveal className="band-head">
          <span className="label">How an answer is made</span>
          <h2>Four steps, all in the open.</h2>
        </Reveal>
        <Reveal className="flow">
          {[
            ["Understand", "Works out what you’re asking, and asks you back when a name could mean two companies."],
            ["Fetch", "Pulls prices, results and announcements from PSX for every company at once."],
            ["Calculate", "Python does all the maths: growth, margins, dividends, returns. The AI never guesses a number."],
            ["Check", "Every figure in the answer is matched against the data. Anything made up is sent back and rewritten."],
          ].map(([t, p]) => (
            <div className="flow-step" key={t}><span className="dot" /><h4>{t}</h4><p>{p}</p></div>
          ))}
        </Reveal>
      </section>

      <section className="dark-band">
        <div className="band split">
          <Reveal>
            <span className="label">For Claude, Cursor and other AI tools</span>
            <h2 className="display" style={{ fontSize: "clamp(38px,4.6vw,60px)", lineHeight: .95, margin: "12px 0 16px" }}>Plug Diligence into your own AI.</h2>
            <p className="muted" style={{ fontSize: 17 }}>
              The MCP server gives any AI assistant 17 tools: search, company data, comparisons, market movers, the same calculators, memory,
              saved notes, and CSV or Markdown exports written straight to files.
            </p>
          </Reveal>
          <Reveal delay={120}>
            <pre className="code">
<span className="k">claude mcp add</span> diligence -- python -m app.mcp_server{"\n\n"}
<span className="muted">› </span>Compare FFC and EFERT, then export it{"\n"}
{"  "}<span className="s">compare_companies</span>(["FFC","EFERT"]){"\n"}
{"  "}<span className="s">export_comparison_csv</span>(["FFC","EFERT"]){"\n"}
{"  "}→ exports/compare-ffc-efert.csv
            </pre>
          </Reveal>
        </div>
      </section>

      <section className="cta-band">
        <Reveal>
          <h2>Do the <span className="script" style={{ color: "var(--coral)", fontWeight: 400 }}>homework</span>.<br />Then decide.</h2>
          <Link href="/research" className="btn btn-sun">Ask your first question <span className="arrow">→</span></Link>
        </Reveal>
      </section>

      <footer className="footer">
        <span className="logo" style={{ fontSize: 22 }}>Diligence<i>.</i></span>
        <span>Data from dps.psx.com.pk. Research, not investment advice.</span>
      </footer>
    </>
  );
}

function Visual({ kind, tape }: { kind: string; tape: Row[] }) {
  if (kind === "research") {
    return (
      <div>
        <div className="serif" style={{ fontSize: 26, lineHeight: 1.15, marginBottom: 16 }}>How is Lucky Cement doing?</div>
        <ul className="steps">
          {["Understanding your question", "Found LUCK: Lucky Cement Limited", "Fetching LUCK from PSX", "Writing the report", "All numbers verified"].map((s, i) => (
            <li key={s} className="step done" style={{ animationDelay: `${i * 120}ms` }}><span className="step-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg></span>{s}</li>
          ))}
        </ul>
        <span className="verified">✓ Every figure checked against PSX</span>
      </div>
    );
  }
  if (kind === "markets") {
    const rows = tape.slice(0, 24);
    if (!rows.length) return <div className="skeleton" style={{ height: 230 }} />;
    return (
      <div className="heat-tiles">
        {rows.map((r, i) => (
          <div key={r.symbol} className="heat-tile" style={{ ...heat(r.change_pct), flexBasis: 78, animationDelay: `${i * 25}ms` }}>
            <b>{r.symbol}</b><span>{signed(r.change_pct)}</span>
          </div>
        ))}
      </div>
    );
  }
  if (kind === "compare") {
    const bars = [["FFC", 92, "var(--forest)"], ["EFERT", 74, "var(--coral)"], ["FATIMA", 58, "var(--sun-2)"]] as const;
    return (
      <div>
        <div className="serif" style={{ fontSize: 22, marginBottom: 4 }}>Dividend yield</div>
        <div className="muted" style={{ fontSize: 13, marginBottom: 20 }}>Yearly cash paid out, as % of the price (illustration)</div>
        {bars.map(([s, w, c], i) => (
          <div className="mbar" key={s}>
            <span className="ticker">{s}</span>
            <span className="mbar-track"><i style={{ width: `${w}%`, background: c, animationDelay: `${i * 140}ms` }} /></span>
            <span>{i === 0 && <span className="crown">TOP</span>}</span>
          </div>
        ))}
      </div>
    );
  }
  return (
    <div>
      <span className="label">Rs 10,000 a month for 10 years, at 15%</span>
      <div className="big-num" style={{ margin: "10px 0 18px" }}><small>Rs</small><CountUp value={2.75} digits={2} suffix=" mn" /></div>
      <div style={{ display: "flex", gap: 6, alignItems: "flex-end", height: 110 }}>
        {Array.from({ length: 10 }, (_, i) => (
          <span key={i} className="col-grow" style={{ flex: 1, height: `${(i + 1) * 10 * Math.pow(1.15, i) / 3.52}%`, background: i === 9 ? "var(--sun)" : "var(--forest)", borderRadius: "6px 6px 2px 2px", animationDelay: `${i * 60}ms` }} />
        ))}
      </div>
      <div className="mono muted" style={{ fontSize: 12, marginTop: 8 }}>future_value(0, 15, 10, 10000)</div>
    </div>
  );
}
