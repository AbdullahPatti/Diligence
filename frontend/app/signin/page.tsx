"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { guestId, post, setAccount } from "@/lib/api";

function SignIn() {
  const router = useRouter();
  const params = useSearchParams();
  const [mode, setMode] = useState<"in" | "up">(params.get("mode") === "up" ? "up" : "in");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(params.get("expired") ? "Your session ended. Please sign in again." : "");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      const body = mode === "up" ? { name, email, password, guest_id: guestId() } : { email, password, guest_id: guestId() };
      setAccount(await post(`/api/auth/${mode === "up" ? "register" : "login"}`, body));
      router.push(params.get("next") || "/research");
    } catch (err: any) {
      setError(err.message);
    }
    setBusy(false);
  };

  return (
    <div className="auth">
      <div className="auth-side">
        <span className="label" style={{ color: "var(--sun)" }}>Your own research desk</span>
        <h1>Pick up <span className="script">right</span> where you left off.</h1>
        <ul>
          <li>Every chat saved to your account, on any device</li>
          <li>Diligence remembers your name, interests and goals</li>
          <li>Your notes, watchlist and alerts, kept private</li>
        </ul>
        <p className="muted" style={{ fontSize: 13 }}>Anything you did before signing in moves into your account.</p>
      </div>

      <form className="surface auth-card" onSubmit={submit}>
        <div className="tabs" style={{ alignSelf: "flex-start" }}>
          <button type="button" className={`tab ${mode === "in" ? "on" : ""}`} onClick={() => setMode("in")}>Sign in</button>
          <button type="button" className={`tab ${mode === "up" ? "on" : ""}`} onClick={() => setMode("up")}>Create account</button>
        </div>
        <h2 className="serif" style={{ fontSize: 34, margin: "8px 0 0", lineHeight: 1.1 }}>{mode === "in" ? "Welcome back." : "Nice to meet you."}</h2>
        {mode === "up" && (
          <label className="field"><span>Your name</span>
            <input className="input" autoComplete="name" required maxLength={80} value={name} onChange={(e) => setName(e.target.value)} /></label>
        )}
        <label className="field"><span>Email</span>
          <input className="input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
        <label className="field"><span>Password{mode === "up" ? " · at least 8 characters" : ""}</span>
          <input className="input" type="password" autoComplete={mode === "up" ? "new-password" : "current-password"} required minLength={mode === "up" ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        {mode === "in" && <Link href="/reset" className="linkish" style={{ fontSize: 13, justifySelf: "end", marginTop: -8 }}>Forgot password?</Link>}
        {error && <div className="error-box">{error}</div>}
        <button className="btn btn-primary" disabled={busy} style={{ width: "100%" }}>{busy ? "One moment…" : mode === "in" ? "Sign in" : "Create account"} <span className="arrow">→</span></button>
        <p className="muted" style={{ fontSize: 13, margin: 0, textAlign: "center" }}>
          {mode === "in" ? <>New here? <button type="button" className="linkish" onClick={() => setMode("up")}>Create an account</button></> : <>Have an account? <button type="button" className="linkish" onClick={() => setMode("in")}>Sign in</button></>}
          {" · "}<Link href="/research" className="linkish">Continue as guest</Link>
        </p>
      </form>
    </div>
  );
}

export default function Page() { return <Suspense><SignIn /></Suspense>; }
