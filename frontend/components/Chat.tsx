"use client";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { getJSON, stream, userId, StreamEvent } from "@/lib/api";
import Markdown from "./Markdown";
import ReportCard, { Report } from "./ReportCard";
import { refreshSidebar } from "./Sidebar";
import { Check, Chevron, Cross, Send } from "./Icons";

type Step = { label: string; status: "running" | "done" | "error" };
type Ask = { action: "add_to_watchlist" | "choose_company"; message: string; symbols?: string[]; options?: { symbol: string; name: string }[]; answered?: string };
type Turn = { question: string; steps: Step[]; text: string; report?: Report; ask?: Ask; error?: string; busy: boolean; showSteps?: boolean };

const SUGGESTIONS = [
  { kind: "Compare", text: "How do Fauji Fertilizer and Engro Fertilizers compare on dividends?" },
  { kind: "One company", text: "How is Lucky Cement doing?" },
  { kind: "Learn", text: "What does a P/E ratio tell me?" },
  { kind: "Watchlist", text: "Add Meezan Bank to my watchlist" },
];

export default function Chat() {
  const router = useRouter();
  const params = useSearchParams();
  const urlThread = params.get("c");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [input, setInput] = useState("");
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
          router.replace(`/?c=${e.data.thread_id}`, { scroll: false });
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
    refreshSidebar();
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
    if (q && !urlThread) { router.replace("/"); ask(q); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q]);

  const grow = () => {
    const el = box.current;
    if (el) { el.style.height = "auto"; el.style.height = Math.min(el.scrollHeight, 160) + "px"; }
  };

  return (
    <>
      <div className="chat">
        {turns.length === 0 && (
          <div className="welcome">
            <p className="eyebrow">Live Pakistan Stock Exchange data</p>
            <h1>Understand a company <em>before</em> you trust it.</h1>
            <p>Ask in your own words. Diligence reads the exchange’s filings, checks every number, and explains what matters in plain English.</p>
            <div className="suggestions">
              {SUGGESTIONS.map((s, i) => (
                <button key={s.text} className="suggestion" style={{ animationDelay: `${150 + i * 70}ms` }} onClick={() => ask(s.text)}>
                  <span className="suggestion-kind">{s.kind}</span>
                  <span className="suggestion-text">{s.text}</span>
                  <span className="suggestion-arrow">→</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {turns.map((t, i) => (
          <div className="turn" key={i}>
            {t.question && <div className="you"><span className="you-label">You asked</span><div className="you-bubble">{t.question}</div></div>}
            {t.ask?.answered && <AskCard ask={t.ask} onAnswer={answer} />}
            <Steps turn={t} toggle={() => setTurns((ts) => ts.map((x, j) => (j === i ? { ...x, showSteps: !x.showSteps } : x)))} />
            {t.text && <Markdown text={t.text} typing={t.busy && !t.ask} />}
            {t.report && !t.busy && <ReportCard report={t.report} />}
            {t.ask && !t.ask.answered && <AskCard ask={t.ask} onAnswer={answer} />}
            {t.error && <div className="error-box">{t.error}</div>}
          </div>
        ))}
        <div ref={bottom} />
      </div>

      <div className="composer-wrap">
        <form className="composer" onSubmit={(e) => { e.preventDefault(); ask(input); }}>
          <textarea
            ref={box}
            rows={1}
            value={input}
            maxLength={2000}
            placeholder={waiting ? "Answer the question above first" : "Ask about a company, e.g. “Is Meezan Bank growing?”"}
            disabled={waiting}
            onChange={(e) => { setInput(e.target.value); grow(); }}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } }}
            aria-label="Your question"
          />
          <button className="send" type="submit" disabled={!input.trim() || busy || waiting} aria-label="Send"><Send /></button>
        </form>
        <p className="composer-note">Research, not advice. Diligence never tells you to buy or sell.</p>
      </div>
    </>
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
      <div className="card ask">
        <p className="ask-title">{ask.message}</p>
        <p className="ask-sub">A few companies match. Pick the one you meant.</p>
        {ask.options?.map((o) => (
          <button key={o.symbol} className="option" onClick={() => onAnswer({ choice: o.symbol }, `${o.symbol}, ${o.name}`)}>
            <span className="option-sym">{o.symbol}</span>
            <span className="option-name">{o.name}</span>
          </button>
        ))}
      </div>
    );
  }
  return (
    <div className="card ask">
      <p className="ask-title">{ask.message}</p>
      <p className="ask-sub">Nothing changes until you say so. You’ll get an alert when these stocks move sharply or post results.</p>
      <div className="ask-actions">
        <button className="btn primary" onClick={() => onAnswer({ decision: "approve" }, "Yes, add them")}>Yes, add {ask.symbols?.join(", ")}</button>
        <button className="btn" onClick={() => onAnswer({ decision: "reject" }, "Not now")}>Not now</button>
      </div>
    </div>
  );
}
