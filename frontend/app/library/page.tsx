"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { account, copy, download, fmt, getJSON, post, send, signed, userId } from "@/lib/api";
import Markdown from "@/components/Markdown";
import Picker from "@/components/Picker";

type Note = { id: string; title: string; body: string; symbols: string; created_at: string };
type Row = { symbol: string; name: string; price: number | null; change_pct: number | null; change_1y_pct: number | null; dividend_yield: number | null };
type Memory = { id: string; kind: string; fact: string; created_at: string };
type Alert = { id: string; symbol: string; message: string; url: string | null; seen: boolean; created_at: string };
const day = (d: string) => new Date(d).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export default function Library() {
  const [tab, setTab] = useState<"notes" | "watchlist" | "alerts" | "history" | "memory">("notes");
  const [memory, setMemory] = useState<Memory[]>([]);
  const [fact, setFact] = useState("");
  const [copied, setCopied] = useState(false);
  const signedIn = typeof window !== "undefined" && !!account();
  useEffect(() => { const t = new URLSearchParams(window.location.search).get("tab"); if (t) setTab(t as any); }, []);
  const [notes, setNotes] = useState<Note[] | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [watch, setWatch] = useState<string[]>([]);
  const [market, setMarket] = useState<Row[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [threads, setThreads] = useState<{ id: string; title: string; updated_at: string }[]>([]);
  const u = typeof window === "undefined" ? "" : userId();

  const load = () => {
    getJSON<Note[]>(`/api/notes?user_id=${u}`).then((n) => { setNotes(n); setOpen((o) => o ?? n[0]?.id ?? null); }).catch(() => setNotes([]));
    getJSON<{ symbols: string[] }>(`/api/watchlist?user_id=${u}`).then((w) => setWatch(w.symbols)).catch(() => {});
    getJSON<Alert[]>(`/api/alerts?user_id=${u}`).then(setAlerts).catch(() => {});
    getJSON<any[]>(`/api/threads?user_id=${u}`).then(setThreads).catch(() => {});
    getJSON<Memory[]>(`/api/memory?user_id=${u}`).then(setMemory).catch(() => {});
  };
  useEffect(() => { load(); getJSON<Row[]>("/api/market").then(setMarket).catch(() => {}); }, []); // eslint-disable-line
  useEffect(() => { if (tab === "alerts" && alerts.some((a) => !a.seen)) send(`/api/alerts/seen?user_id=${u}`, "POST").catch(() => {}); }, [tab]); // eslint-disable-line

  const note = notes?.find((n) => n.id === open);
  const remove = async (id: string) => {
    await send(`/api/notes/${id}?user_id=${u}`, "DELETE").catch(() => {});
    setOpen(null); load();
  };
  const watchRows = watch.map((s) => market.find((r) => r.symbol === s) || { symbol: s, name: "", price: null, change_pct: null, change_1y_pct: null, dividend_yield: null });
  const unseen = alerts.filter((a) => !a.seen).length;

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <span className="label">Library</span>
          <h1>Your <span className="script">records</span>.</h1>
          <p>Saved notes from research, comparisons and calculators, the stocks you watch, their alerts, and every question you've asked.</p>
        </div>
        <div className="tabs">
          {(["notes", "watchlist", "alerts", "history", "memory"] as const).map((t) => (
            <button key={t} className={`tab ${tab === t ? "on" : ""}`} onClick={() => setTab(t)}>
              {t[0].toUpperCase() + t.slice(1)}{t === "notes" && notes ? ` · ${notes.length}` : ""}{t === "watchlist" ? ` · ${watch.length}` : ""}{t === "alerts" && unseen ? ` · ${unseen} new` : ""}
            </button>
          ))}
        </div>
      </header>

      {tab === "notes" && (
        notes === null ? <div className="skeleton" style={{ height: 300 }} /> :
        notes.length === 0 ? (
          <div className="surface empty"><span className="display">No notes yet.</span>Press “Save as note” under any answer, comparison or calculation.</div>
        ) : (
          <div className="notes">
            <div className="surface" style={{ padding: 8 }}>
              {notes.map((n, i) => (
                <button key={n.id} className={`note-item ${open === n.id ? "on" : ""}`} style={{ animationDelay: `${i * 40}ms` }} onClick={() => setOpen(n.id)}>
                  <b>{n.title}</b><small className="mono">{day(n.created_at)}{n.symbols ? ` · ${n.symbols.replace(/,/g, ", ")}` : ""}</small>
                </button>
              ))}
            </div>
            {note && (
              <article className="surface card-pad" key={note.id} style={{ animation: "rise .45s var(--ease) both" }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap", alignItems: "flex-start" }}>
                  <div>
                    <span className="label">{day(note.created_at)}</span>
                    <h2 className="serif" style={{ fontSize: 36, lineHeight: 1.1, margin: "6px 0 10px" }}>{note.title}</h2>
                    <div className="chosen">{note.symbols.split(",").filter(Boolean).map((s) => <Link key={s} href={`/company/${s}`} className="pill sun ticker">{s}</Link>)}</div>
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button className="btn btn-ghost btn-sm" onClick={() => download(`/api/notes/${note.id}.md?user_id=${u}`)}>Markdown ↓</button>
                    <button className="btn btn-ghost btn-sm" onClick={async () => { if (await copy(note.body)) { setCopied(true); setTimeout(() => setCopied(false), 1500); } }}>{copied ? "Copied ✓" : "Copy"}</button>
                    <button className="btn btn-ghost btn-sm" onClick={() => remove(note.id)}>Delete</button>
                  </div>
                </div>
                <hr style={{ border: 0, borderTop: "1px solid var(--line)", margin: "18px 0" }} />
                <Markdown text={note.body} />
              </article>
            )}
          </div>
        )
      )}

      {tab === "watchlist" && (
        <section className="surface card-pad">
          <div className="toolbar">
            <div style={{ flex: 1, minWidth: 240 }}><Picker placeholder="Watch another company" onPick={async (h) => { await send(`/api/watchlist/${h.symbol}?user_id=${u}`, "POST").catch(() => {}); load(); }} /></div>
            <button className="btn btn-ghost btn-sm" onClick={() => download(`/api/export/watchlist.csv?user_id=${u}`)}>Export CSV ↓</button>
            {watch.length > 1 && <Link className="btn btn-primary btn-sm" href={`/compare?s=${watch.slice(0, 4).join(",")}`}>Compare these →</Link>}
          </div>
          {watch.length === 0 ? <div className="empty"><span className="display">Nothing watched.</span>Search above, or press Watch on any company page.</div> : (
            <table className="data num">
              <thead><tr><th>Company</th><th>Price</th><th>Today</th><th>1 year</th><th>Div. yield</th><th /></tr></thead>
              <tbody>
                {watchRows.map((r) => (
                  <tr key={r.symbol}>
                    <td><Link href={`/company/${r.symbol}`} className="co-cell"><b>{r.symbol}</b><span>{r.name}</span></Link></td>
                    <td>{fmt(r.price)}</td>
                    <td className={(r.change_pct ?? 0) >= 0 ? "up" : "down"}>{signed(r.change_pct)}</td>
                    <td className={(r.change_1y_pct ?? 0) >= 0 ? "up" : "down"}>{signed(r.change_1y_pct)}</td>
                    <td>{r.dividend_yield ? `${fmt(r.dividend_yield)}%` : "—"}</td>
                    <td><button className="btn btn-ghost btn-sm" onClick={async () => { await send(`/api/watchlist/${r.symbol}?user_id=${u}`, "DELETE").catch(() => {}); load(); }}>Remove</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {tab === "alerts" && (
        <section className="surface card-pad">
          <p className="muted" style={{ marginTop: 0 }}>Each weekday at 4:30 PM (Pakistan time), we check your watchlist for moves of 5% or more, new results and dividends.</p>
          {alerts.length === 0 ? <div className="empty"><span className="display">All quiet.</span>Alerts will appear here after the market closes.</div> :
            alerts.map((a) => (
              <div key={a.id} className="alert-row">
                <i style={{ background: a.seen ? "var(--line-2)" : "var(--coral)" }} />
                <span><Link href={`/company/${a.symbol}`} className="ticker">{a.symbol}</Link> · {a.url ? <a href={a.url} target="_blank" rel="noreferrer" style={{ textDecoration: "underline" }}>{a.message}</a> : a.message}</span>
                <span className="mono muted" style={{ fontSize: 12 }}>{day(a.created_at)}</span>
              </div>
            ))}
        </section>
      )}

      {tab === "memory" && (
        <section className="surface card-pad">
          <h2 className="section-title">What Diligence remembers</h2>
          <p className="muted" style={{ marginTop: -6 }}>
            Picked up when you say things like “my name is…”, “I'm interested in banks” or “remember that I hold 200 FFC”, plus the companies you research.
            It uses this to greet you and keep answers relevant. Delete anything, any time.
          </p>
          {!signedIn && <div className="guest-note" style={{ margin: "0 0 14px" }}>As a guest, this memory is tied to this browser. <Link href="/signin?mode=up&next=/library?tab=memory" className="linkish" style={{ color: "inherit" }}>Create an account</Link> to keep it everywhere.</div>}
          <form className="toolbar" onSubmit={async (e) => { e.preventDefault(); if (!fact.trim()) return; await post("/api/memory", { user_id: u, fact }).catch(() => {}); setFact(""); load(); }}>
            <input className="input" placeholder="Tell it something to remember, e.g. I prefer dividend stocks" value={fact} maxLength={300} onChange={(e) => setFact(e.target.value)} />
            <button className="btn btn-primary btn-sm">Remember</button>
          </form>
          {memory.length === 0 ? <div className="empty"><span className="display">Nothing yet.</span>Tell it about yourself in Research.</div> : (
            <>
              {memory.map((m, i) => (
                <div key={m.id} className="memory-row" style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }}>
                  <span className="pill sun" style={{ padding: "2px 7px", justifyContent: "center" }}>{m.kind === "name" ? "☺" : m.kind === "interest" ? "★" : "•"}</span>
                  <span>{m.kind === "name" ? `Your name is ${m.fact}` : m.fact}</span>
                  <button className="copy-btn" aria-label={`Forget: ${m.fact}`} onClick={async () => { await send(`/api/memory?user_id=${u}&memory_id=${m.id}`, "DELETE").catch(() => {}); load(); }}>Forget</button>
                </div>
              ))}
              <div style={{ marginTop: 16 }}><button className="btn btn-ghost btn-sm" onClick={async () => { await send(`/api/memory?user_id=${u}`, "DELETE").catch(() => {}); load(); }}>Forget everything</button></div>
            </>
          )}
        </section>
      )}

      {tab === "history" && (
        <section className="surface card-pad">
          {threads.length === 0 ? <div className="empty"><span className="display">No questions yet.</span><Link href="/research" style={{ textDecoration: "underline" }}>Ask your first one</Link>.</div> :
            threads.map((t, i) => (
              <Link key={t.id} href={`/research?c=${t.id}`} className="alert-row" style={{ animationDelay: `${Math.min(i, 12) * 30}ms` }}>
                <i style={{ background: "var(--sun)" }} /><span className="serif" style={{ fontSize: 19 }}>{t.title}</span><span className="mono muted" style={{ fontSize: 12 }}>{day(t.updated_at)}</span>
              </Link>
            ))}
        </section>
      )}
    </div>
  );
}
