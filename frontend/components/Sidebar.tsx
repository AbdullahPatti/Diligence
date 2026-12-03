"use client";
import Link from "next/link";
import { useRouter, useSearchParams, usePathname } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { getJSON, send, signed, userId, fmt } from "@/lib/api";
import { Bell, Plus } from "./Icons";

type Thread = { id: string; title: string; updated_at: string };
type Watch = { symbol: string; price?: number | null; change?: number | null };
type Alert = { id: string; symbol: string; message: string; url: string | null; seen: boolean; created_at: string };

/** Any page can call this after something changes (new chat, watchlist edit). */
export const refreshSidebar = () => window.dispatchEvent(new Event("diligence:refresh"));

function SidebarInner({ open }: { open: boolean }) {
  const router = useRouter();
  const path = usePathname();
  const current = useSearchParams().get("c");
  const [threads, setThreads] = useState<Thread[]>([]);
  const [watch, setWatch] = useState<Watch[] | null>(null);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [showAlerts, setShowAlerts] = useState(false);

  const load = useCallback(async () => {
    const u = userId();
    getJSON<Thread[]>(`/api/threads?user_id=${u}`).then(setThreads).catch(() => {});
    getJSON<Alert[]>(`/api/alerts?user_id=${u}`).then(setAlerts).catch(() => {});
    try {
      const { symbols } = await getJSON<{ symbols: string[] }>(`/api/watchlist?user_id=${u}`);
      setWatch(symbols.map((symbol) => ({ symbol })));
      // prices come one by one; the list shows straight away
      symbols.forEach((s) =>
        getJSON<any>(`/api/companies/${s}`)
          .then((c) => setWatch((w) => w && w.map((x) => (x.symbol === s ? { ...x, price: c.quote.price, change: c.quote.change_pct } : x))))
          .catch(() => {}),
      );
    } catch {
      setWatch([]);
    }
  }, []);

  useEffect(() => {
    load();
    window.addEventListener("diligence:refresh", load);
    return () => window.removeEventListener("diligence:refresh", load);
  }, [load]);

  const unseen = alerts.filter((a) => !a.seen).length;
  const toggleAlerts = () => {
    setShowAlerts(!showAlerts);
    if (!showAlerts && unseen) {
      send(`/api/alerts/seen?user_id=${userId()}`, "POST").catch(() => {});
      setAlerts(alerts.map((a) => ({ ...a, seen: true })));
    }
  };

  const remove = async (symbol: string) => {
    await send(`/api/watchlist/${symbol}?user_id=${userId()}`, "DELETE").catch(() => {});
    load();
  };

  return (
    <aside className={`sidebar ${open ? "open" : ""}`}>
      <Link href="/" className="brand">
        <span className="brand-name">Diligence<i>.</i></span>
      </Link>

      <button className="new-btn" onClick={() => router.push("/")}><Plus /> New research</button>

      <section className="side-section">
        <div className="side-title">
          <span>Your watchlist</span>
          <button className="bell" aria-label={`Alerts${unseen ? `, ${unseen} new` : ""}`} onClick={toggleAlerts}>
            <Bell />
            {unseen > 0 && <span className="bell-dot">{unseen}</span>}
          </button>
        </div>
        {showAlerts && (
          <div className="alerts" style={{ marginBottom: 12 }}>
            {alerts.length === 0 && <div className="side-empty">No alerts yet. After the market closes each weekday, we check your stocks for big moves, results and dividends.</div>}
            {alerts.map((a) => (
              <div className="alert" key={a.id}>
                <b>{a.symbol}</b> · {a.url ? <a href={a.url} target="_blank" rel="noreferrer">{a.message.replace(`${a.symbol}: `, "")}</a> : a.message.replace(`${a.symbol} `, "")}
                <span className="alert-time">{new Date(a.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short" })}</span>
              </div>
            ))}
          </div>
        )}
        {watch === null && <div className="skeleton" style={{ height: 36, margin: "0 8px" }} />}
        {watch?.length === 0 && <div className="side-empty">Nothing here yet. Ask “add Lucky Cement to my watchlist”, or press Watch on a company page.</div>}
        {watch?.map((w) => (
          <Link key={w.symbol} href={`/company/${w.symbol}`} className="watch-row">
            <span className="watch-sym">{w.symbol}</span>
            <span style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span className="watch-price num">
                {w.price === undefined ? "…" : fmt(w.price)}
                {w.change !== undefined && w.change !== null && (
                  <span className={`chg ${w.change >= 0 ? "up" : "down"}`} style={{ display: "block" }}>{signed(w.change)}</span>
                )}
              </span>
              <button className="watch-remove" aria-label={`Remove ${w.symbol}`} onClick={(e) => { e.preventDefault(); remove(w.symbol); }}>×</button>
            </span>
          </Link>
        ))}
      </section>

      <section className="side-section">
        <div className="side-title"><span>Recent research</span></div>
        {threads.length === 0 && <div className="side-empty">Your questions will appear here.</div>}
        {threads.map((t) => (
          <Link key={t.id} style={{ animationDelay: `${Math.min(threads.indexOf(t), 10) * 30}ms` }} href={`/?c=${t.id}`} className={`thread-row ${path === "/" && current === t.id ? "active" : ""}`}>
            <span className="thread-title">{t.title}</span>
          </Link>
        ))}
      </section>

      <p className="side-foot">
        Numbers come straight from the Pakistan Stock Exchange and are checked before you see them.
        This is research, not investment advice.
      </p>
    </aside>
  );
}

export default function Sidebar({ open }: { open: boolean }) {
  return <Suspense fallback={<aside className="sidebar" />}><SidebarInner open={open} /></Suspense>;
}
