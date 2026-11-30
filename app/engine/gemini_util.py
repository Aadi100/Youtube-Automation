"""One place to call Gemini for text, with backup models. The call itself is done by the llm-router package (github.com/Aadi100/llm-router).

Free-tier quotas are per model and per day, so when the main model says 429 (quota) or 503 (busy) we simply try the next
model in the list. Raises RuntimeError only when every model failed - callers then use their built-in fallback.
"""
import os
import threading
from typing import List

from llm_router import Gemini

_last = threading.local()   # AI tokens (in, out) of the call this thread just made, as reported by Gemini


def last_usage():
    return getattr(_last, "usage", (0, 0))


def last_model() -> str:
    return getattr(_last, "model", "")


BACKUPS = ["gemini-flash-lite-latest", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite", "gemini-3.5-flash-lite"]


def models(task: str = "") -> List[str]:
    """The Gemini models to try for a job: the ones the owner chose in AI -> AI models (primary, then backup), else the built-in list."""
    if task:
        try:
            from app.engine import ai_routes
            chosen = ai_routes.gemini_models(task)
            if chosen:
                return chosen
        except Exception:
            pass
    first = os.environ.get("GEMINI_MODEL") or "gemini-flash-latest"
    return list(dict.fromkeys([first] + BACKUPS))


def usage_of(data: dict):
    """(tokens in, tokens out) from a Gemini response; 'out' includes the model's thinking tokens, which are billed too."""
    m = data.get("usageMetadata") or {}
    tin = int(m.get("promptTokenCount") or 0)
    return tin, max(int(m.get("totalTokenCount") or 0) - tin, int(m.get("candidatesTokenCount") or 0))


def generate(prompt: str, timeout: int = 45, json_mode: bool = False, model: str = "") -> str:
    thinking = (os.environ.get("AI_GEMINI_THINKING") or "off").strip().lower() not in ("off", "0", "no")    # thinking tokens are billed but not needed to write a title
    # a model the owner chose for this job is the only one tried (the backup is the next provider or model in AI -> AI models)
    reply = Gemini([model] if model else models(), thinking=thinking).complete(prompt, json=json_mode, timeout=timeout)
    _last.usage = (reply.tokens_in, reply.tokens_out)
    _last.model = reply.model
    return reply.text
