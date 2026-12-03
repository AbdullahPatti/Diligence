"use client";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { post } from "@/lib/api";

/** Two screens: ask for a link (no token), or choose a new password (token from the email). */
function Reset() {
  const token = useSearchParams().get("token");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [done, setDone] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(""); setBusy(true);
    try {
      if (token) {
        await post("/api/auth/reset", { token, password });
        setDone("Your password is changed, and you've been signed out everywhere. Sign in with the new one.");
      } else {
        setDone((await post<{ message: string }>("/api/auth/forgot", { email })).message);
      }
    } catch (err: any) { setError(err.message); }
    setBusy(false);
  };

  return (
    <div className="page" style={{ maxWidth: 520 }}>
      <form className="surface auth-card" onSubmit={submit}>
        <span className="label">{token ? "New password" : "Forgot your password?"}</span>
        <h1 className="serif" style={{ fontSize: 38, margin: 0, lineHeight: 1.1 }}>{token ? "Choose a new password." : "We'll email you a link."}</h1>
        {done ? (
          <>
            <p style={{ margin: 0 }}>{done}</p>
            <Link href="/signin" className="btn btn-primary">Go to sign in <span className="arrow">→</span></Link>
          </>
        ) : (
          <>
            {token ? (
              <label className="field"><span>New password · at least 8 characters</span>
                <input className="input" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            ) : (
              <label className="field"><span>Email</span>
                <input className="input" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
            )}
            {error && <div className="error-box">{error}</div>}
            <button className="btn btn-primary" disabled={busy}>{busy ? "One moment…" : token ? "Save password" : "Send reset link"}</button>
            <Link href="/signin" className="linkish" style={{ textAlign: "center", fontSize: 13 }}>Back to sign in</Link>
          </>
        )}
      </form>
    </div>
  );
}

export default function Page() { return <Suspense><Reset /></Suspense>; }
