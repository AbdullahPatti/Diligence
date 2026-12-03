"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { account, copy, download, getJSON, saveNote, send, stream, userId, StreamEvent } from "@/lib/api";
import Markdown from "./Markdown";
import ReportCard, { Report } from "./ReportCard";
import { Check, Chevron, Cross, Send } from "./Icons";

type Step = { label: string; status: "running" | "done" | "error" };
type Ask = { action: "add_to_watchlist" | "choose_company"; message: string; symbols?: string[]; options?: { symbol: string; name: string }[]; answered?: string };
type Tool = { name: string; label: string; args: Record<string, any>; result: Record<string, any> };
type Turn = { question: string; steps: Step[]; text: string; report?: Report; ask?: Ask; tools?: Tool[]; error?: string; busy: boolean; showSteps?: boolean; saved?: boolean };
type Thread = { id: string; title: string; updated_at: string };

const SUGGESTIONS = [
  { kind: "Compare", icon: "⇄", bg: "var(--forest-soft)", text: "How do Fauji Fertilizer and Engro Fertilizers compare on dividends?" },
  { kind: "Calculate", icon: "÷", bg: "var(--sun-soft)", text: "If I put Rs 100,000 into Meezan Bank, how much would I get in dividends a year?" },
  { kind: "One company", icon: "◎", bg: "var(--coral-soft)", text: "How is Lucky Cement doing?" },
  { kind: "Learn", icon: "?", bg: "var(--ivory-2)", text: "What does a P/E ratio tell me?" },
  { kind: "Watchlist", icon: "★", bg: "var(--sun-soft)", text: "Add Systems Limited to my watchlist" },
];

export default function Chat() {
  const router = useRouter();
  const params = useSearchParams();
  const urlThread = params.get("c");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
  const [threads, setThreads] = useState<Thread[]>([]);
  const [me, setMe] = useState<string | null>(null);  // first name when signed in
  const [copied, setCopied] = useState<number | null>(null);
  const asked = useRef<string | null>(null);  // the ?q= we already sent (effects can run twice in dev)
  useEffect(() => { setMe(account()?.user.name.split(" ")[0] || null); }, []);
  const loadThreads = useCallback(() => { getJSON<Thread[]>(`/api/threads?user_id=${userId()}`).then(setThreads).catch(() => {}); }, []);
  useEffect(loadThreads, [loadThreads]);
  const thread = useRef<string | null>(null);  // the chat we are streaming into
  const bottom = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  const busy = turns.some((t) => t.busy);
  const waiting = turns.some((t) => t.ask && !t.ask.answered);

  // Opening an old chat (or "New research"): load its history.
  useEffect(() => {
    if (urlThread === thread.current) return;  // that's the chat we just started; nothing to load
    thread.current = urlThread;
    if (!urlThread) { setTurns([]); return; }
    getJSON<any>(`/api/threads/${urlThread}?user_id=${userId()}`)
      .then((t) => {
        const loaded: Turn[] = [];
        for (const m of t.messages) {
          if (m.role === "user") loaded.push({ question: m.content, steps: [], text: "", busy: false });
          else if (loaded.length) loaded[loaded.length - 1].text = m.content;
        }
        if (t.pending_approval && loaded.length) loaded[loaded.length - 1].ask = t.pending_approval;
        setTurns(loaded);
      })
      .catch(() => setTurns([{ question: "", steps: [], text: "", busy: false, error: "That chat could not be opened." }]));
  }, [urlThread]);

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [turns]);

  const update = (fn: (t: Turn) => Turn) => setTurns((ts) => ts.map((t, i) => (i === ts.length - 1 ? fn(t) : t)));

  const onEvent = useCallback((e: StreamEvent) => {
    switch (e.event) {
      case "thread":
        if (thread.current !== e.data.thread_id) {
          thread.current = e.data.thread_id;
          router.replace(`/research?c=${e.data.thread_id}`, { scroll: false });
        }
        break;
      case "step":
        // a resumed chat re-runs its last step ("Finding the companies"); show it once
        update((t) => (t.steps.some((s) => s.label === e.data.label) ? t : { ...t, steps: [...t.steps, e.data] }));
        break;
      case "token":
        update((t) => ({ ...t, text: t.text + e.data.text }));
        break;
      case "reset_text":
        update((t) => ({ ...t, text: "" }));
        break;
      case "report":
        update((t) => ({ ...t, report: e.data }));
        break;
      case "answer":
        update((t) => ({ ...t, text: e.data.text }));
        break;
      case "tool":
        update((t) => ({ ...t, tools: [...(t.tools || []), e.data] }));
        break;
      case "approval":
        update((t) => ({ ...t, ask: e.data }));
        break;
      case "error":
        update((t) => ({ ...t, error: e.data.message }));
        break;
    }
  }, [router]);

  const run = async (path: string, body: object) => {
    try {
      await stream(path, { user_id: userId(), ...body }, onEvent);
    } catch (err: any) {
      update((t) => ({ ...t, error: err.message }));
    }
    update((t) => ({ ...t, busy: false }));
    loadThreads();
  };

  const ask = (question: string) => {
    question = question.trim();
    if (!question || busy || waiting) return;
    setInput("");
    setTurns((ts) => [...ts, { question, steps: [], text: "", busy: true }]);
    run("/api/chat", { message: question, thread_id: thread.current || undefined });
  };

  const answer = (value: { decision?: string; choice?: string }, label: string) => {
    update((t) => ({ ...t, ask: t.ask && { ...t.ask, answered: label }, busy: true }));
    run(`/api/chat/${thread.current}/resume`, value);
  };

  // "Research this company" on a company page arrives as ?q=...
  const q = params.get("q");
  useEffect(() => {
    if (q && !urlThread && asked.current !== q) { asked.current = q; router.replace("/research"); ask(q); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const save = async (i: number) => {
    const t = turns[i];
    const symbols = t.report ? Object.keys(t.report.companies) : [];
    await saveNote(t.question.slice(0, 200), t.text, symbols).catch(() => {});
    setTurns((ts) => ts.map((x, j) => (j === i ? { ...x, saved: true } : x)));
  };

  const doCopy = async (i: number) => {
    if (await copy(turns[i].text)) { setCopied(i); setTimeout(() => setCopied(null), 1600); }
  };

  const removeThread = async (id: string) => {
    await send(`/api/threads/${id}?user_id=${userId()}`, "DELETE").catch(() => {});
    if (urlThread === id) router.push("/research");
    loadThreads();
  };

  const grow = () => {
    const el = box.current;
    if (el) { el.style.height = "auto"; el.style.height = Math.min(el.scrollHeight, 160) + "px"; }
  };

  return (
    <div className="research">
      <aside className="rail">
        <button className="btn btn-primary btn-sm" style={{ width: "100%", marginBottom: 18 }} onClick={() => router.push("/research")}>+ New research</button>
        <span className="label" style={{ padding: "0 12px" }}>Recent</span>
        <div style={{ marginTop: 8 }}>
          {threads.length === 0 && <p className="muted" style={{ fontSize: 13, padding: "0 12px" }}>Your questions will appear here.</p>}
          {threads.slice(0, 40).map((t, i) => (
            <div key={t.id} className="rail-row">
              <Link href={`/research?c=${t.id}`} title={t.title} className={`rail-item ${urlThread === t.id ? "on" : ""}`} style={{ animationDelay: `${Math.min(i, 12) * 25}ms` }}>{t.title}</Link>
              <button className="rail-del" aria-label={`Delete "${t.title}"`} onClick={() => removeThread(t.id)}>×</button>
            </div>
          ))}
        </div>
        {!me && (
          <div className="guest-note">
            You're browsing as a guest. <Link href="/signin?mode=up&next=/research" className="linkish" style={{ color: "inherit" }}>Create an account</Link> to keep your history on every device and let Diligence remember you.
          </div>
        )}
      </aside>

      <div className="chat">
        {turns.length === 0 && (
          <div className="chat-welcome">
            <span className="label">Research</span>
            <h1>{me ? <>Hi {me}. What do you want to <span className="script">know</span>?</> : <>What do you want to <span className="script">know</span>?</>}</h1>
            <p>Ask in your own words. Diligence reads PSX filings, runs the maths with real calculators, and checks every number before you see it.</p>
            {threads.length > 0 && <Link href="/library?tab=history" className="btn btn-ghost btn-sm show-sm" style={{ marginBottom: 16 }}>Your past chats ({threads.length}) →</Link>}
            <div className="prompts">
              {SUGGESTIONS.map((s, i) => (
                <button key={s.text} className="prompt" style={{ animationDelay: `${150 + i * 70}ms` }} onClick={() => ask(s.text)}>
                  <span className="prompt-icon" style={{ background: s.bg }}>{s.icon}</span>
                  <span className="prompt-text"><span className="prompt-kind">{s.kind}</span>{s.text}</span>
                  <span className="arrow">→</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((t, i) => (
          <div className="turn" key={i}>
            {t.question && <><span className="label">You asked</span><h2 className="q">{t.question}</h2></>}
            {t.ask?.answered && <AskCard ask={t.ask} onAnswer={answer} />}
            <Steps turn={t} toggle={() => setTurns((ts) => ts.map((x, j) => (j === i ? { ...x, showSteps: !x.showSteps } : x)))} />
            {t.tools?.map((tool, k) => <ToolCard key={k} tool={tool} />)}
            {t.text && <Markdown text={t.text} typing={t.busy && !t.ask} />}
            {t.report && !t.busy && <ReportCard report={t.report} />}
            {t.ask && !t.ask.answered && <AskCard ask={t.ask} onAnswer={answer} />}
            {t.error && <div className="error-box">{t.error}</div>}
            {!t.busy && t.text && t.question && (
              <div className="answer-actions">
                <button className="btn btn-ghost btn-sm" onClick={() => doCopy(i)}>{copied === i ? "Copied ✓" : "Copy"}</button>
                <button className="btn btn-ghost btn-sm" onClick={() => save(i)} disabled={t.saved}>{t.saved ? "Saved to Library ✓" : "Save as note"}</button>
                {i === turns.length - 1 && thread.current && <button className="btn btn-ghost btn-sm" onClick={() => download(`/api/export/chat/${thread.current}.md?user_id=${userId()}`)}>Export chat ↓</button>}
                {t.report && Object.keys(t.report.companies).length > 1 && <>
                  <Link className="btn btn-ghost btn-sm" href={`/compare?s=${Object.keys(t.report.companies).join(",")}`}>Open in Compare</Link>
                  <button className="btn btn-ghost btn-sm" onClick={() => download(`/api/export/compare.csv?symbols=${Object.keys(t.report!.companies).join(",")}`)}>CSV ↓</button>
                </>}
                {t.report && Object.keys(t.report.companies).length === 1 && <Link className="btn btn-ghost btn-sm" href={`/company/${Object.keys(t.report.companies)[0]}`}>Charts and news →</Link>}
              </div>
            )}
          </div>
        ))}
        <div ref={bottom} />
      </div>

      <div className="composer-wrap">
        <div className="composer-inner">
          <div />
          <div className="composer-col">
            <form className="composer" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
              <textarea
                ref={box}
                rows={1}
                value={input}
                maxLength={2000}
                placeholder={waiting ? "Answer the question above first" : "Ask about a company, or “what would Rs 50,000 in OGDC pay me?”"}
                disabled={waiting}
                onChange={(e) => { setInput(e.target.value); grow(); }}
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } }}
                aria-label="Your question"
              />
              <button className="send" type="submit" disabled={!input.trim() || busy || waiting} aria-label="Send"><Send /></button>
            </form>
            <p className="composer-note">Research, not advice. Diligence never tells you to buy or sell.</p>
          </div>
        </div>
      </div>
    </div>
  );
}

function ToolCard({ tool }: { tool: Tool }) {
  const shown = Object.entries(tool.result).filter(([, v]) => typeof v === "number" || (typeof v === "string" && v.length < 40));
  return (
    <div className="tool-card">
      <span className="label">Tool · {tool.name}({Object.values(tool.args).map((v) => JSON.stringify(v)).join(", ")})</span>
      <div className="mono" style={{ marginTop: 6 }}>
        {shown.slice(0, 7).map(([k, v]) => (
          <div key={k} className="receipt-row"><span>{k.replace(/_/g, " ")}</span><span>{typeof v === "number" ? v.toLocaleString("en-US") : v}</span></div>
        ))}
      </div>
    </div>
  );
}

function Steps({ turn, toggle }: { turn: Turn; toggle: () => void }) {
  if (!turn.steps.length) {
    return turn.busy ? <ul className="steps"><li className="step"><span className="step-icon"><span className="spinner" /></span>Reading your question</li></ul> : null;
  }
  // While working, show the trail live. Once done, fold it into one line you can open.
  if (!turn.busy && !turn.showSteps) {
    return (
      <button className="steps-toggle" onClick={toggle}>
        <span className="dot" /> Researched in {turn.steps.length} steps <Chevron open={false} />
      </button>
    );
  }
  return (
    <>
      {!turn.busy && <button className="steps-toggle" onClick={toggle}><Chevron open /> How I got this</button>}
      <ul className="steps">
        {turn.steps.map((s, i) => {
          const last = i === turn.steps.length - 1;
          const status = s.status === "running" && (!last || !turn.busy) ? "done" : s.status;
          return (
            <li key={i} className={`step ${status}`} style={{ animationDelay: `${i * 40}ms` }}>
              <span className="step-icon">
                {status === "running" ? <span className="spinner" /> : status === "error" ? <Cross /> : <Check />}
              </span>
              {s.label}
            </li>
          );
        })}
      </ul>
    </>
  );
}

function AskCard({ ask, onAnswer }: { ask: Ask; onAnswer: (v: { decision?: string; choice?: string }, label: string) => void }) {
  if (ask.answered) {
    return <p className="steps-toggle" style={{ cursor: "default" }}><Check /> You chose: {ask.answered}</p>;
  }
  if (ask.action === "choose_company") {
    return (
      <div className="surface ask-card">
        <h4>{ask.message}</h4>
        <p>A few companies match. Pick the one you meant.</p>
        {ask.options?.map((o) => (
          <button key={o.symbol} className="option" onClick={() => onAnswer({ choice: o.symbol }, `${o.symbol}, ${o.name}`)}>
            <span className="ticker">{o.symbol}</span>
            <span>{o.name}</span>
          </button>
        ))}
      </div>
    );
  }
  return (
    <div className="surface ask-card">
      <h4>{ask.message}</h4>
      <p>Nothing changes until you say so. You’ll get an alert when these stocks move sharply or post results.</p>
      <div className="answer-actions">
        <button className="btn btn-primary" onClick={() => onAnswer({ decision: "approve" }, "Yes, add them")}>Yes, add {ask.symbols?.join(", ")}</button>
        <button className="btn btn-ghost" onClick={() => onAnswer({ decision: "reject" }, "Not now")}>Not now</button>
      </div>
    </div>
  );
}
