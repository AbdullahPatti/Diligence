# Diligence

**Research Pakistan Stock Exchange companies in plain English, with every number checked.**

Diligence is a research desk for the PSX. Ask "How is Lucky Cement doing?" and an AI agent
finds the company (typos allowed), pulls live data from the exchange, does all the maths in Python,
writes a short brief, and checks every figure in that brief against the source before you see it.
Around the chat there's a live markets heatmap, side-by-side comparisons, investor calculators,
saved notes, a watchlist with alerts, and accounts with long-term memory.

It's research, not advice: Diligence never tells anyone to buy or sell.

---

## Highlights

Written in the XYZ form: *accomplished [X], as measured by [Y], by doing [Z]*.
Every number below was measured on this codebase (see [Quality](#quality-tests-and-evals)).

- **Answered real investor questions correctly**: **100%** on all 8 checks across 17 live questions
  (right intent, right companies, asks when a name is ambiguous, grounded numbers, no advice,
  injection blocked, right calculator, always answers), by grading every run in **LangSmith** against a fixed dataset.
- **Stopped the AI from inventing figures**: **100%** of reports passed the number checker, with a rewrite
  needed in only **2 of 17** answers, by extracting every number from the draft, matching it against the
  source data (with rounding tolerance), and sending anything unmatched back for one rewrite.
- **Kept the app answering through AI outages**: **0** failed questions during an eval run in which Gemini hit its
  free-tier limit of 15 requests a minute, by chaining **Gemini → Groq (`gpt-oss-120b`) → rule-based answers** for every model call.
- **Measured the backup model on its own**: **93.8%** intent and company accuracy and **100%** on the other six checks,
  median **8.6 s**, by re-running the same evals with Gemini switched off (`run_evals.py --groq`).
- **Made money maths exact instead of guessed**: **100%** of calculator questions called the correct tool
  (dividend income, shares for an amount, total return), by giving the model **5 Python calculators** as tools
  and rejecting any final answer whose numbers don't appear in a tool result.
- **Covered the whole exchange**: **656** listed companies, **97** in the KSE-100, refreshed every 5 minutes in a
  sector heatmap, movers list and sortable screener, by parsing the PSX screener and company pages
  (tables recognised by content, not by position).
- **Understood how people actually type company names**: "Lucky Cemnt" → LUCK, and "Engro" asks which of 4 companies you mean,
  by fuzzy-matching names (RapidFuzz WRatio) with a confidence rule (sure / unclear / none) and a LangGraph
  `interrupt()` that pauses the agent until the user picks one.
- **Gave each user a private, persistent research history**: chats, notes, watchlist, alerts and memory are scoped
  to one account, and guest work moves into the account on sign-up, by adding email accounts with **scrypt**
  password hashes and **SHA-256-hashed** 30-day session tokens.
- **Made the assistant remember people**: it greets users by name and recalls their interests, goals and
  researched companies across sessions, by extracting facts from messages into a Postgres memory table
  that users can view and delete on the Library page.
- **Hardened sign-in**: a password-guessing attack is cut off after **5** failures per **15 min** per email and per IP address,
  download links carry a **one-use, 60-second** ticket instead of the session token, and password resets are
  single-use and expire in **30 min**, all covered by **42** offline tests.
- **Opened the data to other AI tools**: **17** MCP tools (research, market movers, calculators, CSV/Markdown exports,
  notes, memory) usable from Claude, Cursor or any MCP client, by exposing the same Python functions the web app uses.
- **Cut font weight by 60%** (1.2 MB → 476 KB) by converting the licensed display fonts to WOFF2.

---

## What you can do

| Page | What it's for |
|---|---|
| **Landing** (`/`) | What Diligence does, with a live price chart, a real calculator receipt and a ticker tape |
| **Research** (`/research`) | Chat with the agent. Watch each step live, see tool receipts, get a checked comparison table. Copy, save as a note, export the chat |
| **Markets** (`/markets`) | KSE-100 or all shares: breadth, sector heatmap, biggest movers, sector bars, sortable screener, CSV export |
| **Compare** (`/compare`) | Up to 4 companies. A price race rebased to 100, metric bars with the leader marked, CSV export, save as note |
| **Calculators** (`/calculators`) | Dividend income, shares for an amount, total return, implied price, savings growth. Pick a company to fill in live numbers |
| **Company** (`/company/LUCK`) | Price chart (1M–3Y), key ratios explained in plain words, yearly results, quarters, announcements, Watch button |
| **Library** (`/library`) | Saved notes (Markdown export), watchlist (CSV export), alerts, chat history, and what Diligence remembers about you |
| **Sign in** (`/signin`, `/reset`) | Accounts, sign-up, password reset |

Every page works from phone to desktop.

---

## How an answer is made

```mermaid
flowchart LR
    Q[Question] --> G[guard<br/>injection check]
    G -->|blocked| R[respond]
    G --> P[plan<br/>Gemini → Groq → rules<br/>+ remember facts]
    P -->|compare / company / watchlist| RS[resolve names<br/>fuzzy match, ask if unclear]
    P -->|calculate| C[calculator agent<br/>tool calling]
    P -->|chat| CH[chat<br/>from long-term memory]
    P -->|explain| E[explain]
    P -->|off topic| R
    RS -->|watchlist| CF[confirm<br/>human approval]
    RS --> F[fetch_one ×N<br/>in parallel, retried]
    F --> CK[check] --> A[analyze<br/>Python maths]
    A --> W[write_report] --> CR[check_report<br/>every number grounded?]
    CR -->|no, once| W
    CR -->|yes| ANS[answer<br/>+ data-as-of + table]
```

1. **Guard.** Blocks prompt-injection attempts before any model sees them.
2. **Plan.** The model sorts the question (compare, company, calculate, chat, explain, watchlist, off topic) and copies the company names as written. Facts about the user ("my name is…", "I'm interested in banks") are saved to memory.
3. **Resolve.** Names become tickers. Clear matches go through; unclear ones pause the agent and ask the user.
4. **Fetch.** Every company is fetched from PSX in parallel (LangGraph `Send`), with retries.
5. **Analyze.** Python computes growth, margins, yields and the leader on each metric. The model never does maths.
6. **Write and check.** The model writes a brief from the data. A checker pulls out every number and matches it against the data; anything unmatched (or any buy/sell advice) sends the draft back for one rewrite. If it still fails, a plain template report is used.
7. **Answer.** The brief streams to the browser word by word, followed by the checked table and a "data as of" line.

Calculator questions take a different path: the model calls `get_quote` and a calculator as **tools**, Python does the arithmetic, and the final answer may only use numbers from the tool results.

---

## Tech stack

| Layer | Choice |
|---|---|
| Agent | LangGraph (state graph, parallel `Send`, `interrupt()` for approvals, Postgres checkpoints) |
| Models | Gemini (`LLM_MODEL`), Groq `openai/gpt-oss-120b` as backup (`GROQ_MODEL`), rule-based fallbacks |
| API | FastAPI, server-sent events for live steps and typing |
| Data | PSX Data Portal via `psxdata` + BeautifulSoup; RapidFuzz for name matching |
| Storage | Postgres 16 (SQLAlchemy Core): chats, accounts, sessions, memory, notes, watchlist, alerts, usage |
| Frontend | Next.js 16, React 19, TypeScript. No UI or chart libraries: hand-written SVG charts and CSS motion |
| Evals and tracing | LangSmith |
| Tools for other AIs | MCP server (Python `mcp` SDK, stdio) |

**Design:** soft ivory, forest green, sunshine yellow and coral. Gazpacho for headlines, Instrument Serif for the logo and questions,
SF Pro / Helvetica for reading, Gotham for labels, Provicali for accent words, Bustanist for stickers.
All motion switches off for people who turn on "reduce motion".

---

## Run it locally

You need Python 3.12+, Node 20+, and Docker.

```powershell
docker compose up -d                  # Postgres on port 5433

cd Backend
python -m venv ..\venv; ..\venv\Scripts\activate
pip install -r requirements.txt
python run.py                         # API on http://127.0.0.1:8000

cd ..\frontend
npm install
npm run dev                           # http://localhost:3000
```

### Settings (`Backend/.env`)

| Variable | Needed? | What it does |
|---|---|---|
| `DATABASE_URL` | yes | Postgres, e.g. `postgresql+psycopg://diligence:diligence@localhost:5433/diligence` |
| `DATA_MODE` | yes | `live` for real PSX data, `fixture` for the offline sample data used by tests |
| `GOOGLE_API_KEY` | recommended | Gemini. Without any model key the app still works, using rules and templates |
| `LLM_MODEL` | no | Gemini model name |
| `GROQ_API_KEY` | recommended | Backup model when Gemini is overloaded or out of quota |
| `GROQ_MODEL` | no | Default `openai/gpt-oss-120b`. Change it here if Groq retires the model |
| `RESEND_API_KEY` | for resets | Sends password-reset emails. Without it, the reset link is written to the server log |
| `EMAIL_FROM` | no | Sender for reset emails |
| `APP_URL` | in production | Where reset links point (your Vercel address) |
| `FRONTEND_ORIGINS` | in production | Comma-separated origins allowed by CORS |
| `DAILY_QUESTION_LIMIT` | no | Questions per user per day (default 20) |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT` | no | Tracing and evals |

Frontend: `NEXT_PUBLIC_API_URL` (default `http://127.0.0.1:8000`).

---

## Quality: tests and evals

**Tests** run offline: no model, no internet, sample data.

```powershell
cd Backend; python -m pytest          # 42 passed
```

They cover the metrics, the number checker, the report rewrite loop, name resolution (including the "Engro" question),
the PSX page parser, the daily refresh and alerts, the daily limit, the calculators and exports, the tool-calling loop,
memory extraction, the login limiter, download tickets, password hashing, and the MCP server.

**Evals** run real questions against live data and record each run in LangSmith (dataset `diligence-evals-v2`).

```powershell
python scripts/run_evals.py           # Gemini first, Groq as backup
python scripts/run_evals.py --groq    # Gemini switched off: the backup alone
```

| Check (17 questions) | Gemini + Groq backup | Groq only |
|---|---|---|
| Right intent | 100% | 93.8% |
| Right companies | 100% | 93.8% |
| Asks when a name is ambiguous | 100% | 100% |
| Every number grounded | 100% | 100% |
| No buy/sell advice | 100% | 100% |
| Injection blocked | 100% | 100% |
| Right calculator called | 100% | 100% |
| Always answers | 100% | 100% |
| Rewrites needed | 2 of 17 | 2 of 17 |
| Median / 90th percentile time | 6.8 s / 20.5 s | 8.6 s / 12.8 s |

17 questions is a small set: treat these as a baseline to compare future changes against, not a guarantee.
Groq's one miss was "Compare Meezan Bank and MCB", where it only picked up MCB.

---

## Use Diligence from Claude, Cursor or other AI tools (MCP)

```powershell
cd Backend
claude mcp add diligence --env DATA_MODE=live -- C:\path\to\venv\Scripts\python.exe -m app.mcp_server
```

Claude Desktop (`claude_desktop_config.json`) or Cursor (`.cursor/mcp.json`):

```json
{
  "mcpServers": {
    "diligence": {
      "command": "C:\\path\\to\\venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\Diligence\\Backend\\app\\mcp_server.py"],
      "env": { "DATA_MODE": "live", "DILIGENCE_USER": "mcp_local" }
    }
  }
}
```

| Group | Tools |
|---|---|
| Research | `search_companies`, `get_company`, `compare_companies`, `get_price_history`, `market_movers` |
| Calculators | `dividend_income`, `shares_for_amount`, `total_return`, `implied_price`, `future_value` |
| Exports (files in `Backend/exports/`) | `export_comparison_csv`, `export_watchlist_csv`, `export_note_markdown` |
| Records | `save_note`, `list_notes` |
| Memory | `recall_memory`, `remember_fact` |

Notes and memory belong to the user in `DILIGENCE_USER`. Try it: `python scripts/try_mcp.py`.

---

## API

36 endpoints. The main ones:

| Area | Endpoints |
|---|---|
| Chat | `POST /api/chat` (SSE stream), `POST /api/chat/{id}/resume`, `GET/DELETE /api/threads/{id}`, `GET /api/export/chat/{id}.md` |
| Accounts | `POST /api/auth/register`, `/login`, `/logout`, `/ticket`, `/forgot`, `/reset`, `GET /api/auth/me` |
| Market data | `GET /api/market`, `/api/compare?symbols=`, `/api/companies/search?q=`, `/api/companies/{symbol}`, `/api/companies/{symbol}/prices` |
| Calculators | `POST /api/calc/{name}` |
| Records | `/api/notes`, `/api/watchlist`, `/api/alerts`, `/api/memory` |
| Exports | `/api/export/market.csv`, `/api/export/compare.csv`, `/api/export/watchlist.csv`, `/api/notes/{id}.md` |
| Health | `/health`, `/health/db` |

Interactive docs: http://127.0.0.1:8000/docs.

---

## Security and privacy

- **Passwords:** scrypt with a random salt per user.
- **Sessions:** 30-day random tokens; only their SHA-256 hash is stored.
- **Ownership:** an account's data needs that account's token (`401` otherwise), and chats are checked for ownership (`403`).
- **Sign-in limits:** 5 failed logins per 15 minutes per email and per IP; at most 5 reset requests per 15 minutes per IP.
- **Downloads:** one-use, 60-second tickets instead of putting session tokens in URLs.
- **Password reset:** single-use links that expire in 30 minutes. A reset signs the user out everywhere, and "forgot password" gives the same answer whether or not an account exists.
- **Approvals:** the agent can't change a watchlist without the user approving it.
- **Guardrails:** prompt-injection screening, an advice filter, and a cost cap of 20 questions per user per day.
- **Memory:** users can see everything Diligence remembers and delete any of it.

The login limiter and download tickets are kept in memory, which is right for a single server.
Move them to Postgres or Redis before running more than one instance.

---

## Project structure

```
Backend/
  app/
    agent/      graph.py (the LangGraph agent), planner.py, calc_agent.py (tool calling),
                memory.py, guardrails.py, prompts.py, llm.py (Gemini → Groq), checkpoint.py
    api/        main.py (FastAPI routes, SSE), security.py (login limiter, download tickets)
    data/       provider.py (live PSX + fixtures), company_page.py (HTML parser), models.py
    tools/      metrics.py, calculators.py, exports.py, search.py
    store/      db.py (Postgres tables)
    jobs/       refresh.py (weekday 4:30 PM PKT refresh and alerts)
    mcp_server.py
  scripts/      run_evals.py, try_*.py demos, check_*.py
  tests/        42 offline tests
frontend/
  app/          landing, research, markets, compare, calculators, library, company, signin, reset
  components/   Chat, ReportCard, LineChart, ResultsChart, Picker, Motion, Markdown, Shell
  lib/api.ts    API client: accounts, SSE stream, downloads, formatting
docker-compose.yml   Postgres 16
```

---

## Deployment

Planned: **Supabase** (Postgres), **Render** (backend), **Vercel** (frontend) and **UptimeRobot** (pings `/health/db`,
which also keeps the free server awake for the 4:30 PM refresh).

---

## Known limits

- PSX data comes from the public data portal: if its pages change, the parser must change too (tests use saved pages).
- Memory catches common phrasing ("my name is…", "I'm interested in…", "remember that…"), not everything.
- Free model tiers have per-minute and per-day limits. The backups keep the app answering, with plainer answers when everything is exhausted.
- The frontend is tested by hand in the browser; there are no automated browser tests yet.

## Licences

The display fonts in `frontend/public/fonts/licensed/` (Gazpacho, Gotham, Helvetica, Provicali, Bustanist) are commercial fonts used under the project owner's licences.
They are not covered by this repository's code licence and must not be reused elsewhere without your own licence.
