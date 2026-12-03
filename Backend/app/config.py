from functools import lru_cache
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(ENV_FILE)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")

    google_api_key: str = ""
    llm_model: str = "gemini-3.7-flash"
    groq_api_key: str = ""
    resend_api_key: str = ""       # password-reset emails; without it the reset link is written to the server log
    email_from: str = "Diligence <onboarding@resend.dev>"
    app_url: str = "http://localhost:3000"   # where reset links point (your Vercel address once deployed)
    groq_model: str = "openai/gpt-oss-120b"  # backup when Gemini fails; change in .env if Groq retires it
    data_mode: Literal["live", "fixture", "synced"] = "fixture"  # synced: read PSX snapshots from the DB
    sync_database_url: str = ""  # where `python -m app.jobs.sync` writes (Supabase); defaults to DATABASE_URL

    database_url: str = "postgresql://diligence:diligence@localhost:5433/diligence"

    langsmith_tracing: bool = False
    langsmith_project: str = "diligence"

    max_companies: int = 6
    max_fetch_attempts: int = 2
    max_report_rewrites: int = 1

    daily_question_limit: int = 20  # per user; protects the Gemini bill from spam

    frontend_origins: str = "http://localhost:3000"  # comma-separated, e.g. your Vercel URL


@lru_cache
def get_settings() -> Settings:
    return Settings()