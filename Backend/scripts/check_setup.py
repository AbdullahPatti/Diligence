import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import psycopg
from langsmith import traceable

from app.config import get_settings

s = get_settings()

print("1. Settings:", s.data_mode, s.langsmith_project)

with psycopg.connect(s.database_url) as conn:
    version = conn.execute("SELECT version()").fetchone()[0]
    print("2. Postgres:", version[:40])


@traceable(name="setup_check")
def double(x: int) -> int:
    return x * 2


print("3. LangSmith test run:", double(21))