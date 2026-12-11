import os
import random
import time
from functools import lru_cache
from google import genai
from google.genai import errors


def get_model_name() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip()

@lru_cache(maxsize=1)
def get_client():
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured. Add it to the server .env file.")
    return genai.Client(api_key=api_key, http_options={"timeout": 60000})

def generate_text(prompt: str, attempts: int = 3) -> str:
    """Retry transient service/rate-limit failures with bounded exponential backoff."""
    client = get_client()
    model = get_model_name()
    for attempt in range(attempts):
        try:
            response = client.interactions.create(model=model, input=prompt)
            output = getattr(response, "output_text", None)
            if not output:
                raise RuntimeError("Gemini returned an empty response.")
            return output.strip()
        except Exception as exc:
            status = getattr(exc, "status_code", None) or getattr(exc, "code", None)
            transient = status in (429, 500, 502, 503, 504) or any(x in str(exc).lower() for x in ("service_unavailable", "high demand", "temporarily unavailable", "429", "503"))
            if not transient or attempt == attempts - 1:
                raise
            time.sleep(min(12, (2 ** attempt) + random.uniform(0, 0.5)))
    raise RuntimeError("Gemini request failed after retries.")
