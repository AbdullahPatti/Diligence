"use client";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { getJSON, post, rs, saveNote } from "@/lib/api";
import Picker from "@/components/Picker";
import { CountUp } from "@/components/Motion";

type Field = { key: string; label: string; from?: "price" | "dividend_yield" | "eps" | "pe"; suffix?: string; optional?: boolean };
type Calc = { id: string; name: string; blurb: string; fields: Field[]; usesCompany: boolean; headline: (r: any) => { label: string; value: number; prefix?: string; suffix?: string; digits?: number } };

const CALCS: Calc[] = [
  {
    id: "dividend_income", name: "Dividend income", usesCompany: true,
    blurb: "How much cash a company would pay you each year if you invested an amount today, at its current dividend yield.",
    fields: [{ key: "amount_pkr", label: "Amount to invest (Rs)" }, { key: "price", label: "Share price (Rs)", from: "price" }, { key: "dividend_yield_pct", label: "Dividend yield (%)", from: "dividend_yield" }],
    headline: (r) => ({ label: "Cash per year", value: r.yearly_income_pkr, prefix: "Rs " }),
  },
  {
    id: "shares_for_amount", name: "Shares for an amount", usesCompany: true,
    blurb: "How many whole shares an amount buys, and what's left over. Brokers' fees aren't included.",
    fields: [{ key: "amount_pkr", label: "Amount (Rs)" }, { key: "price", label: "Share price (Rs)", from: "price" }],
    headline: (r) => ({ label: "Whole shares", value: r.shares }),
  },
  {
    id: "total_return", name: "My return", usesCompany: true,
    blurb: "What a holding has really made, counting dividends, and the yearly rate if you say how long you've held it.",
    fields: [{ key: "buy_price", label: "Price you paid (Rs)" }, { key: "current_price", label: "Price now (Rs)", from: "price" }, { key: "shares", label: "Shares" }, { key: "dividends_per_share", label: "Dividends received per share (Rs)", optional: true }, { key: "years", label: "Years held", optional: true }],
    headline: (r) => ({ label: "Total return", value: r.return_pct, suffix: "%", digits: 2 }),
  },
  {
    id: "implied_price", name: "Implied price", usesCompany: true,
    blurb: "What the share would cost at a different P/E, using the latest yearly earnings per share. A way to see what's priced in.",
    fields: [{ key: "eps", label: "Earnings per share (Rs)", from: "eps" }, { key: "pe", label: "P/E to test", from: "pe" }],
    headline: (r) => ({ label: "Implied price", value: r.implied_price_pkr, prefix: "Rs ", digits: 2 }),
  },
  {
    id: "future_value", name: "Savings growth", usesCompany: false,
    blurb: "What a lump sum plus monthly saving grows to at a fixed yearly rate. An illustration of compounding, not a forecast.",
    fields: [{ key: "amount_pkr", label: "Starting amount (Rs)" }, { key: "monthly_addition_pkr", label: "Added each month (Rs)", optional: true }, { key: "yearly_rate_pct", label: "Yearly rate (%)" }, { key: "years", label: "Years" }],
    headline: (r) => ({ label: "After all those years", value: r.final_value_pkr, prefix: "Rs " }),
  },
];
const DEFAULTS: Record<string, string> = { amount_pkr: "100000", shares: "100", years: "10", yearly_rate_pct: "15", monthly_addition_pkr: "10000" };
const nice = (k: string) => k.replace(/_pkr$/, "").replace(/_pct$/, " %").replace(/_/g, " ");

function Calculators() {
  const params = useSearchParams();
  const [id, setId] = useState(params.get("c") || "dividend_income");
  const calc = CALCS.find((c) => c.id === id) || CALCS[0];
  const [values, setValues] = useState<Record<string, string>>(DEFAULTS);
  const [company, setCompany] = useState<{ symbol: string; name: string } | null>(null);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const [run, setRun] = useState(0);

  // Pick a company: fill its live numbers into the form.
  const pickCompany = async (h: { symbol: string; name: string }) => {
    setCompany(h);
    const c = await getJSON<any>(`/api/companies/${h.symbol}`).catch(() => null);
    if (!c) return;
    const src: Record<string, number | null> = { price: c.quote.price, dividend_yield: c.quote.dividend_yield, eps: c.annual?.[0]?.eps ?? null, pe: c.quote.pe_ttm };
    setValues((v) => {
      const next = { ...v };
      for (const calc of CALCS) for (const f of calc.fields) if (f.from && src[f.from] != null) next[f.key] = String(src[f.from]);
      return next;
    });
  };

  useEffect(() => { if (!company && calc.usesCompany) pickCompany({ symbol: "FFC", name: "Fauji Fertilizer Company Limited" }); /* a sensible start */ }, []); // eslint-disable-line

  const args = () => Object.fromEntries(calc.fields.filter((f) => values[f.key] !== undefined && values[f.key] !== "").map((f) => [f.key, Number(values[f.key])]));

  useEffect(() => {
    setSaved(false);
    const t = setTimeout(() => {
      post(`/api/calc/${calc.id}`, { args: args() }).then((r) => { setResult(r); setError(""); setRun((n) => n + 1); }).catch((e) => setError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [calc.id, JSON.stringify(values)]); // eslint-disable-line

  const head = result && !error ? calc.headline(result) : null;
  const details = result ? Object.entries(result).filter(([k, v]) => typeof v === "number" && k !== calc.id) : [];

  const save = async () => {
    const who = calc.usesCompany && company ? ` · ${company.symbol}` : "";
    const body = [calc.blurb, "", "**Inputs**", ...calc.fields.filter((f) => values[f.key]).map((f) => `- ${f.label}: ${values[f.key]}`), "", "**Result**",
      ...details.map(([k, v]) => `- ${nice(k)}: ${(v as number).toLocaleString("en-US")}`), ...(result.assumes ? ["", `> Assumes ${result.assumes}.`] : [])].join("\n");
    await saveNote(`${calc.name}${who}`, body, calc.usesCompany && company ? [company.symbol] : []);
    setSaved(true);
  };

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <span className="label">Calculators</span>
          <h1>Do the <span className="script">maths</span>, exactly.</h1>
          <p>Pick a company to fill in its live numbers, or type your own. These are the same calculators the AI uses in Research.</p>
        </div>
      </header>

      <div className="tabs" style={{ marginBottom: 22 }}>
        {CALCS.map((c) => <button key={c.id} className={`tab ${c.id === id ? "on" : ""}`} onClick={() => { setId(c.id); setResult(null); }}>{c.name}</button>)}
      </div>

      <div className="calc">
        <form className="surface calc-form" onSubmit={(e) => e.preventDefault()} key={calc.id}>
          <p style={{ margin: 0, color: "var(--ink-2)" }}>{calc.blurb}</p>
          {calc.usesCompany && (
            <label className="field">
              <span>Company {company && <b className="ticker" style={{ color: "var(--forest)" }}>· {company.symbol}</b>}</span>
              <Picker onPick={pickCompany} placeholder={company ? company.name : "Search a company"} />
            </label>
          )}
          {calc.fields.map((f) => (
            <label className="field" key={f.key}>
              <span>{f.label}{f.optional ? " · optional" : ""}{f.from && company ? " · live" : ""}</span>
              <input className="input num" inputMode="decimal" value={values[f.key] ?? ""} onChange={(e) => setValues({ ...values, [f.key]: e.target.value.replace(/[^\d.\-]/g, "") })} />
            </label>
          ))}
        </form>

        <section className="surface calc-result">
          {error && <div className="error-box">{error}</div>}
          {!result && !error && <div className="skeleton" style={{ height: 300 }} />}
          {head && (
            <div key={run === 1 ? "first" : "live"}>
              <span className="label">{head.label}</span>
              <div className="big-num" style={{ margin: "6px 0 0" }}>
                {head.prefix && <small>{head.prefix.trim()}</small>}
                <CountUp value={head.value} digits={head.digits ?? 0} suffix={head.suffix} ms={run === 1 ? 1100 : 450} />
              </div>
              <div className="result-grid stagger">
                {details.filter(([k]) => !k.includes("value_by_year")).slice(0, 6).map(([k, v]) => (
                  <div key={k}><span className="label">{nice(k)}</span><b className="num">{k.endsWith("pct") ? `${v}%` : k === "shares" ? (v as number).toLocaleString() : rs(v as number, 2)}</b></div>
                ))}
              </div>
              {calc.id === "future_value" && result.value_by_year_pkr && <GrowthBars years={result.value_by_year_pkr} putIn={result.total_put_in_pkr} start={Number(values.amount_pkr || 0)} monthly={Number(values.monthly_addition_pkr || 0)} />}
              <div className="receipt">
                <div><span className="label" style={{ color: "var(--coral-2)" }}>{calc.id}()</span></div>
                {Object.entries(args()).map(([k, v]) => <div key={k}>{k} = {v.toLocaleString("en-US")}</div>)}
                {result.formula && <div>formula: {result.formula}</div>}
                {result.assumes && <div style={{ marginTop: 6 }}>Assumes {result.assumes}.</div>}
              </div>
              <div className="answer-actions">
                <button className="btn btn-ghost btn-sm" onClick={save} disabled={saved}>{saved ? "Saved to Library ✓" : "Save as note"}</button>
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function GrowthBars({ years, putIn, start, monthly }: { years: number[]; putIn: number; start: number; monthly: number }) {
  const max = Math.max(...years, 1);
  const show = years.length > 20 ? years.filter((_, i) => (i + 1) % Math.ceil(years.length / 20) === 0 || i === years.length - 1) : years;
  return (
    <div style={{ margin: "6px 0 22px" }}>
      <div className="legend" style={{ marginBottom: 10 }}><span><i style={{ background: "var(--forest)" }} />Money you put in</span><span><i style={{ background: "var(--sun)" }} />Growth</span></div>
      <div style={{ display: "flex", gap: 5, alignItems: "flex-end", height: 160 }}>
        {show.map((v, i) => {
          const y = years.indexOf(v) + 1;
          const paid = Math.min(start + monthly * 12 * y, v);
          return (
            <div key={i} title={`Year ${y}: ${rs(v)}`} className="col-grow" style={{ flex: 1, height: `${(v / max) * 100}%`, display: "flex", flexDirection: "column", borderRadius: "6px 6px 2px 2px", overflow: "hidden", animationDelay: `${i * 40}ms` }}>
              <span style={{ flex: v - paid, background: "var(--sun)" }} /><span style={{ flex: paid, background: "var(--forest)" }} />
            </div>
          );
        })}
      </div>
      <div className="mono muted" style={{ display: "flex", justifyContent: "space-between", fontSize: 12, marginTop: 6 }}><span>year 1</span><span>year {years.length}</span></div>
      <p className="muted" style={{ fontSize: 13 }}>You'd put in {rs(putIn)}; the rest is compounding.</p>
    </div>
  );
}

export default function Page() { return <Suspense><Calculators /></Suspense>; }
