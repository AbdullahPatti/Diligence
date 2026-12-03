// Talks to the FastAPI backend. One place for the URL, the user id and the event stream.

export const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

/** No login yet: a random id kept in this browser. */
export function userId(): string {
  let id = localStorage.getItem("diligence_user");
  if (!id) {
    id = "u_" + crypto.randomUUID().replace(/-/g, "").slice(0, 20);
    localStorage.setItem("diligence_user", id);
  }
  return id;
}

export async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(API + path);
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
  return res.json();
}

export async function send(path: string, method: "POST" | "DELETE"): Promise<any> {
  const res = await fetch(API + path, { method });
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
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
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
