from functools import lru_cache

from ..config import get_settings


@lru_cache
def get_llm():
    """Gemini, with Groq as the backup when Gemini fails (overloaded, out of quota, timed out).

    None if neither key is set: then the app uses the rule planner and template reports.
    """
    s = get_settings()
    models = []
    if s.google_api_key:
        from langchain_google_genai import ChatGoogleGenerativeAI
        models.append(ChatGoogleGenerativeAI(
            model=s.llm_model, google_api_key=s.google_api_key,
            max_retries=1,  # one quick retry, then move on to the backup
            timeout=20,     # seconds; never let one call hang the whole agent
        ))
    if s.groq_api_key:
        from langchain_groq import ChatGroq
        models.append(ChatGroq(model=s.groq_model, api_key=s.groq_api_key, max_retries=1, timeout=20))
    if not models:
        return None
    return models[0].with_fallbacks(models[1:]) if len(models) > 1 else models[0]


def bind(llm, method: str, *args, **kwargs):
    """llm.with_structured_output(...) / llm.bind_tools(...) that keeps the backup model.

    A fallback chain can't be bound after it's built, so bind each model, then chain them again.
    """
    if not hasattr(llm, "fallbacks"):
        return getattr(llm, method)(*args, **kwargs)
    first = getattr(llm.runnable, method)(*args, **kwargs)
    return first.with_fallbacks([getattr(m, method)(*args, **kwargs) for m in llm.fallbacks])
