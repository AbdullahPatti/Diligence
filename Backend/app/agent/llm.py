from functools import lru_cache

from langchain_google_genai import ChatGoogleGenerativeAI

from ..config import get_settings


@lru_cache
def get_llm():
    """Gemini, or None if there's no key (then the app uses the rule planner)."""
    s = get_settings()
    if not s.google_api_key:
        return None
    return ChatGoogleGenerativeAI(
        model=s.llm_model,
        temperature=0.2,
        google_api_key=s.google_api_key,
        max_retries=1,  # one quick retry, then give up and use the rule planner
        timeout=20,     # seconds; never let one call hang the whole agent
    )
