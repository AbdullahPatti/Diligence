# Diligence

Ask about any Pakistan Stock Exchange company in plain English. A LangGraph agent finds the company
(typos allowed, and it asks when a name is ambiguous), fetches live PSX data, does all maths in Python,
lets Gemini write a short note, then checks every number in that note against the data before you see it.

- `Backend/`: FastAPI + LangGraph + Postgres (checkpoints, chats, watchlists, alerts)
- `frontend/`: Next.js

## Run locally

```powershell
docker compose up -d                 # Postgres on port 5433
cd Backend
pip install -r requirements.txt
python run.py                        # API on http://127.0.0.1:8000  (DATA_MODE=live in .env for real PSX data)

cd ..\frontend
npm install
npm run dev                          # http://localhost:3000
```

Tests (offline, no Gemini, no PSX): `cd Backend; python -m pytest`

## Use from Claude or Cursor (MCP)

The same PSX tools are available as an MCP server: `search_companies`, `get_company`,
`compare_companies`, `get_price_history`. They are read-only.

Try it: `python scripts/try_mcp.py`

**Claude Code**

```powershell
claude mcp add diligence-psx --env DATA_MODE=live -- C:\path\to\venv\Scripts\python.exe -m app.mcp_server
```

Run it from the `Backend` folder, or the server won't find the `app` package.

**Claude Desktop** (`claude_desktop_config.json`) or **Cursor** (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "diligence-psx": {
      "command": "C:\\path\\to\\venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\Diligence\\Backend\\app\\mcp_server.py"],
      "env": { "DATA_MODE": "live" }
    }
  }
}
```

Then ask: "Compare Lucky Cement and Maple Leaf on margins."
