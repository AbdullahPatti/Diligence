// Talks to the FastAPI backend. One place for the URL, the user id and the event stream.

export const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

// ---------- accounts ----------
// Signed in: requests carry the session token, and data belongs to the account (acct_...).
// Guest: a random id kept in this browser; signing in moves the guest's chats into the account.

export type Account = { token: string; user: { id: string; name: string; email: string } };

export function account(): Account | null {
  if (typeof window === "undefined") return null;
  try { return JSON.parse(localStorage.getItem("diligence_account") || "null"); } catch { return null; }
}

export function setAccount(a: Account | null) {
  if (a) localStorage.setItem("diligence_account", JSON.stringify(a));
  else localStorage.removeItem("diligence_account");
  window.dispatchEvent(new Event("diligence:auth"));
}

const auth = (): Record<string, string> => { const a = account(); return a ? { Authorization: `Bearer ${a.token}` } : {}; };

/** Download a file. Links can't send the login header, so signed-in users get a one-use, one-minute ticket. */
export async function download(path: string): Promise<void> {
  let url = API + path;
  if (account()) {
    const { ticket } = await post<{ ticket: string }>("/api/auth/ticket", {});
    url += `${path.includes("?") ? "&" : "?"}ticket=${encodeURIComponent(ticket)}`;
  }
  window.location.href = url;  // the server answers with Content-Disposition: attachment, so the page stays
}

function expired(res: Response) {
  if (res.status === 401 && account()) { setAccount(null); window.location.href = "/signin?expired=1"; }
}

export function guestId(): string {
  let id = localStorage.getItem("diligence_user");
  if (!id) {
    id = "u_" + crypto.randomUUID().replace(/-/g, "").slice(0, 20);
    localStorage.setItem("diligence_user", id);
  }
  return id;
}

export const userId = (): string => account()?.user.id || guestId();

export async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(API + path, { headers: auth() });
  expired(res);
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.json();
}

export async function send(path: string, method: "POST" | "DELETE"): Promise<any> {
  const res = await fetch(API + path, { method, headers: auth() });
  expired(res);
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.json();
}

export type StreamEvent = { event: string; data: any };

/**
 * POST a body and read the server-sent events as they arrive.
 * (The browser's EventSource only does GET, so we parse the stream ourselves.)
 */
export async function stream(path: string, body: object, onEvent: (e: StreamEvent) => void): Promise<void> {
  const res = await fetch(API + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", ...auth() },
    body: JSON.stringify(body),
  });
  expired(res);
  if (!res.ok || !res.body) {
    const detail = (await res.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : "The server could not take that request.");
  }
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value.replace(/\r\n/g, "\n");
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      let event = "message";
      const data: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
      }
      if (data.length) onEvent({ event, data: JSON.parse(data.join("\n")) });
    }
  }
}

// ---------- formatting ----------

export const fmt = (v: number | null | undefined, digits = 2) =>
  v === null || v === undefined ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: digits });

/** PSX reports money in thousands of rupees. 829,927,885 thousand -> "Rs 829.9 bn" */
export function money(thousands: number | null | undefined): string {
  if (thousands === null || thousands === undefined) return "—";
  const rupees = thousands * 1000;
  if (Math.abs(rupees) >= 1e9) return `Rs ${(rupees / 1e9).toFixed(1)} bn`;
  if (Math.abs(rupees) >= 1e6) return `Rs ${(rupees / 1e6).toFixed(1)} mn`;
  return `Rs ${rupees.toLocaleString("en-US")}`;
}

export const signed = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(2)}%`;

export async function post<T = any>(path: string, body: object): Promise<T> {
  const res = await fetch(API + path, { method: "POST", headers: { "Content-Type": "application/json", ...auth() }, body: JSON.stringify(body) });
  if (!path.startsWith("/api/auth/")) expired(res);
  if (!res.ok) {
    const d = (await res.json().catch(() => ({}))).detail;
    throw new Error(typeof d === "string" ? d : "That didn't work. Check the numbers.");
  }
  return res.json();
}

export const rs = (v: number | null | undefined, digits = 0) => (v === null || v === undefined ? "—" : `Rs ${v.toLocaleString("en-US", { maximumFractionDigits: digits })}`);
export const short = (name: string) => name.replace(/\s*\(.*\)$/, "").replace(/ (Company )?(Limited|Ltd\.?)$/i, "");
export const SERIES = ["var(--forest)", "var(--coral)", "var(--sun-2)", "#5b6b8c"];
export const saveNote = (title: string, body: string, symbols: string[] = []) => post("/api/notes", { user_id: userId(), title, body, symbols });

/** Heatmap colour: deeper forest the more it rose, deeper coral the more it fell. */
export function heat(chg: number | null | undefined): { background: string; color: string } {
  const c = chg ?? 0;
  const k = Math.min(Math.abs(c) / 5, 1);
  if (Math.abs(c) < 0.05) return { background: "var(--ivory-2)", color: "var(--ink-2)" };
  if (c > 0) return { background: `color-mix(in oklab, #1f4e3c ${18 + k * 82}%, #fbf6ea)`, color: k > 0.35 ? "#fbf6ea" : "#1f4e3c" };
  return { background: `color-mix(in oklab, #ff6b57 ${18 + k * 82}%, #fbf6ea)`, color: k > 0.5 ? "#fff" : "#a8341f" };
}

/** Copy text; returns true when it worked. */
export async function copy(text: string): Promise<boolean> {
  try { await navigator.clipboard.writeText(text); return true; } catch { return false; }
}
