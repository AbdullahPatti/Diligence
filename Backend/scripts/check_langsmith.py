import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings

get_settings()  # loads .env into the environment

key = os.getenv("LANGSMITH_API_KEY", "")
print("TRACING :", os.getenv("LANGSMITH_TRACING"))
print("PROJECT :", os.getenv("LANGSMITH_PROJECT"))
print("ENDPOINT:", os.getenv("LANGSMITH_ENDPOINT", "not set (uses US server)"))
print("KEY     :", (key[:8] + "...") if key else "MISSING", "| length:", len(key))

from langsmith import Client, traceable

client = Client()

# 1. Can we talk to LangSmith with this key?
try:
    projects = [p.name for p in client.list_projects(limit=20)]
    print("\nConnected. Projects in this workspace:", projects)
except Exception as e:
    print("\nAPI ERROR:", e)
    sys.exit(1)


# 2. Send one trace and wait until it is really sent
@traceable(name="debug_check", client=client)
def ping() -> str:
    return "pong"


print("Sent:", ping())
client.flush()  # don't exit until the trace is uploaded
print("Flushed. Refresh LangSmith now.")