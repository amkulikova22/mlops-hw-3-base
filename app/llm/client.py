from openai import AsyncOpenAI
from app.core.config import settings


def create_llm_client() -> AsyncOpenAI:
    api_key = settings.openrouter_api_key

    if api_key is None or not api_key.get_secret_value().strip():
        raise RuntimeError(
            "OPENROUTER_API_KEY is not configured"
        )

    return AsyncOpenAI(
        api_key=api_key.get_secret_value(),
        base_url=settings.openrouter_base_url,
        timeout=45.0,
        max_retries=1,
    )