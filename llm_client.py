"""
Thin wrapper around the Groq API (free tier, OpenAI-compatible, fast Llama models).
Centralizing the call here means the retry/fallback logic (the mandatory
"real engineering improvement" for this challenge) lives in ONE place and is
reused by both the planner and the writer steps of the agent.
"""
import os
import json
import time
from groq import Groq

GROQ_MODEL_PRIMARY = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_MODEL_FALLBACK = "llama-3.1-8b-instant"  # smaller/faster model as fallback

_client = None


def get_client() -> Groq:
    global _client
    if _client is None:
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GROQ_API_KEY not set. Export it or put it in a .env file."
            )
        _client = Groq(api_key=api_key)
    return _client


def call_llm(
    system_prompt: str,
    user_prompt: str,
    json_mode: bool = False,
    max_tokens: int = 2000,
    max_retries: int = 3,
) -> str:
    """
    Calls the LLM with retry + model fallback.

    Retry/Fallback strategy (the mandatory improvement for this build):
      1. Try the primary model up to `max_retries` times with exponential backoff,
         to absorb transient rate-limit / network errors (very common on free tiers).
      2. If the primary model still fails after all retries, fall back to a
         smaller/faster Groq model that runs on a separate rate-limit bucket.
      3. If both fail, raise a clear error so the API layer can return a
         meaningful 5xx instead of hanging or crashing obscurely.
    """
    client = get_client()
    last_error = None

    for model in (GROQ_MODEL_PRIMARY, GROQ_MODEL_FALLBACK):
        for attempt in range(max_retries):
            try:
                kwargs = dict(
                    model=model,
                    max_tokens=max_tokens,
                    temperature=0.4,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                )
                if json_mode:
                    kwargs["response_format"] = {"type": "json_object"}

                resp = client.chat.completions.create(**kwargs)
                return resp.choices[0].message.content

            except Exception as e:
                last_error = e
                wait = (2 ** attempt) * 0.5
                print(f"[llm_client] {model} attempt {attempt+1} failed: {e}. "
                      f"Retrying in {wait}s..." if attempt < max_retries - 1
                      else f"[llm_client] {model} exhausted retries, trying fallback model.")
                time.sleep(wait)

    raise RuntimeError(f"All LLM calls failed (primary + fallback). Last error: {last_error}")


def call_llm_json(system_prompt: str, user_prompt: str, max_tokens: int = 2000) -> dict:
    """Convenience wrapper that parses JSON output, with a repair retry if parsing fails."""
    raw = call_llm(system_prompt, user_prompt, json_mode=True, max_tokens=max_tokens)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # One repair attempt: ask the model to fix its own broken JSON.
        repaired = call_llm(
            "You output ONLY valid JSON. Fix the following broken JSON and "
            "return just the corrected JSON, nothing else.",
            raw,
            json_mode=True,
            max_tokens=max_tokens,
        )
        return json.loads(repaired)
