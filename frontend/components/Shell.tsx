"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Menu } from "./Icons";
import { account, Account, send, setAccount } from "@/lib/api";

const LINKS = [
  { href: "/research", label: "Research" },
  { href: "/markets", label: "Markets" },
  { href: "/compare", label: "Compare" },
  { href: "/calculators", label: "Calculators" },
  { href: "/library", label: "Library" },
];

export default function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const [me, setMe] = useState<Account | null>(null);
  const [menu, setMenu] = useState(false);
  useEffect(() => { setOpen(false); setMenu(false); }, [path]);
  useEffect(() => {
    const on = () => setMe(account());
    on();
    window.addEventListener("diligence:auth", on);
    return () => window.removeEventListener("diligence:auth", on);
  }, []);
  const signOut = async () => { await send("/api/auth/logout", "POST").catch(() => {}); setAccount(null); window.location.href = "/"; };
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 8);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);

  return (
    <>
      <nav className={`nav ${scrolled ? "scrolled" : ""}`}>
        <div className="nav-inner">
          <Link href="/" className="logo" aria-label="Diligence home">Diligence<i>.</i></Link>
          <div className={`nav-links ${open ? "open" : ""}`}>
            {LINKS.map((l) => (
              <Link key={l.href} href={l.href} className={`nav-link ${path.startsWith(l.href) ? "on" : ""}`}>{l.label}</Link>
            ))}
          </div>
          <div className="nav-right">
            {me ? (
              <div className="account">
                <button className="avatar" aria-label="Account menu" aria-expanded={menu} onClick={() => setMenu(!menu)}>{me.user.name.trim()[0]?.toUpperCase() || "?"}</button>
                {menu && (
                  <div className="surface account-menu">
                    <div style={{ padding: "8px 12px 10px" }}><b>{me.user.name}</b><div className="muted" style={{ fontSize: 12.5 }}>{me.user.email}</div></div>
                    <Link href="/library?tab=memory" className="menu-item">What Diligence remembers</Link>
                    <Link href="/library" className="menu-item">Notes and watchlist</Link>
                    <button className="menu-item" onClick={signOut}>Sign out</button>
                  </div>
                )}
              </div>
            ) : (
              <Link href={`/signin?next=${encodeURIComponent(path)}`} className="btn btn-ghost btn-sm nav-signin">Sign in</Link>
            )}
            <Link href="/research" className="btn btn-primary btn-sm nav-ask">Ask <span className="hide-sm">&nbsp;a question</span> <span className="arrow">→</span></Link>
            <button className="nav-burger" aria-label="Menu" onClick={() => setOpen(!open)}><Menu /></button>
          </div>
        </div>
      </nav>
      <main key={path} className="page-enter">{children}</main>
    </>
  );
}
