"use client";
import { useEffect, useState } from "react";
import { getJSON } from "@/lib/api";

type Hit = { symbol: string; name: string };

/** Type a name or ticker; pick from live PSX matches. */
export default function Picker({ onPick, placeholder = "Add a company, e.g. Meezan or LUCK", disabled = false }: { onPick: (h: Hit) => void; placeholder?: string; disabled?: boolean }) {
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [i, setI] = useState(0);

  useEffect(() => {
    if (!q.trim()) { setHits([]); return; }
    const t = setTimeout(() => getJSON<Hit[]>(`/api/companies/search?q=${encodeURIComponent(q.trim())}`).then((h) => { setHits(h.slice(0, 6)); setI(0); }).catch(() => setHits([])), 160);
    return () => clearTimeout(t);
  }, [q]);

  const pick = (h: Hit) => { onPick(h); setQ(""); setHits([]); };

  return (
    <div className="picker">
      <input className="input" value={q} disabled={disabled} placeholder={placeholder} aria-label="Find a company"
        onChange={(e) => setQ(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") { e.preventDefault(); setI(Math.min(i + 1, hits.length - 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setI(Math.max(i - 1, 0)); }
          if (e.key === "Enter" && hits[i]) { e.preventDefault(); pick(hits[i]); }
          if (e.key === "Escape") setHits([]);
        }} />
      {hits.length > 0 && (
        <div className="surface picker-menu" role="listbox">
          {hits.map((h, j) => (
            <div key={h.symbol} role="option" aria-selected={i === j} className={`picker-item ${i === j ? "on" : ""}`} onMouseEnter={() => setI(j)} onMouseDown={(e) => { e.preventDefault(); pick(h); }}>
              <span className="ticker">{h.symbol}</span><span>{h.name}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
