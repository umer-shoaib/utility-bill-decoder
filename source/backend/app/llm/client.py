"""Provider-agnostic LLM adapter (OpenAI Responses API + Google Gemini via google-genai).

* Structured JSON output (strict JSON schema) for extraction and reasoning.
* Exponential backoff with jitter for transient errors (429 rate, 5xx, timeouts).
* Permanent errors (auth, model not found, zero quota) fail fast with a clear message.
* Every call is cached (content-addressed) and traced to local JSONL.
"""
from __future__ import annotations

import base64
import json
import random
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from app.cache.store import JsonCache, cache_key
from app.config import get_settings
from app.tracing.logger import Timer, trace

LLM_CACHE_VERSION = "llm-v1"
_cache = None
_sems: dict[str, threading.Semaphore] = {}
_sem_lock = threading.Lock()


class LLMError(Exception):
    """Base error; `permanent` errors should not be retried."""

    def __init__(self, msg: str, permanent: bool = False, provider: str = "", model: str = ""):
        super().__init__(msg)
        self.permanent = permanent
        self.provider = provider
        self.model = model


class MissingKeyError(LLMError):
    pass


@dataclass
class ImageInput:
    data: bytes
    mime: str = "image/png"
    sha256: str = ""
    label: str = "image"


@dataclass
class LLMResult:
    data: Any
    text: str
    provider: str
    model: str
    cached: bool = False
    duration_ms: int = 0
    usage: dict = field(default_factory=dict)
    attempts: int = 1


def _cache_obj() -> JsonCache:
    global _cache
    if _cache is None:
        _cache = JsonCache("llm")
    return _cache


def _sem(provider: str) -> threading.Semaphore:
    with _sem_lock:
        if provider not in _sems:
            _sems[provider] = threading.Semaphore(get_settings().max_concurrency)
        return _sems[provider]


def _classify_error(provider: str, model: str, e: Exception) -> LLMError:
    msg = str(e)
    status = getattr(e, "status_code", None) or getattr(e, "code", None)
    low = msg.lower()
    if isinstance(status, int):
        if status in (401, 403):
            return LLMError(f"{provider} authentication failed (check API key): {msg[:200]}", True, provider, model)
        if status == 404:
            return LLMError(f"{provider} model '{model}' not available: {msg[:200]}", True, provider, model)
        if status == 400:
            return LLMError(f"{provider} rejected request: {msg[:300]}", True, provider, model)
        if status == 429 and ("limit: 0" in msg or "insufficient_quota" in low or "per day" in low
                              or "perday" in low or "requests per day" in low):
            return LLMError(f"{provider} quota exhausted for '{model}': {msg[:200]}", True, provider, model)
    return LLMError(f"{provider} transient error: {msg[:300]}", False, provider, model)


def _call_openai(model: str, prompt: str, images: list[ImageInput], schema: dict | None,
                 schema_name: str, system: str | None, reasoning: str | None) -> tuple[str, dict]:
    from openai import OpenAI

    s = get_settings()
    client = OpenAI(api_key=s.openai_api_key, timeout=s.api_timeout_seconds, max_retries=0)
    content: list[dict] = [{"type": "input_text", "text": prompt}]
    for im in images:
        b64 = base64.b64encode(im.data).decode()
        content.append({"type": "input_image", "image_url": f"data:{im.mime};base64,{b64}", "detail": "high"})
    inp: list[dict] = []
    if system:
        inp.append({"role": "system", "content": system})
    inp.append({"role": "user", "content": content})
    kwargs: dict[str, Any] = {"model": model, "input": inp}
    if schema is not None:
        kwargs["text"] = {"format": {"type": "json_schema", "name": schema_name, "schema": schema, "strict": True}}
    if reasoning and (model.startswith("gpt-5")):
        kwargs["reasoning"] = {"effort": reasoning}
    r = client.responses.create(**kwargs)
    u = getattr(r, "usage", None)
    usage = {"input_tokens": getattr(u, "input_tokens", None), "output_tokens": getattr(u, "output_tokens", None)} if u else {}
    return r.output_text, usage


def _call_gemini(model: str, prompt: str, images: list[ImageInput], schema: dict | None,
                 system: str | None) -> tuple[str, dict]:
    from google import genai
    from google.genai import types

    s = get_settings()
    client = genai.Client(api_key=s.gemini_api_key,
                          http_options=types.HttpOptions(timeout=int(s.api_timeout_seconds * 1000)))
    parts: list[Any] = [types.Part.from_bytes(data=im.data, mime_type=im.mime) for im in images]
    parts.append(prompt)
    cfg: dict[str, Any] = {"temperature": 0}
    if system:
        cfg["system_instruction"] = system
    if schema is not None:
        cfg["response_mime_type"] = "application/json"
        cfg["response_json_schema"] = schema
    r = client.models.generate_content(model=model, contents=parts, config=types.GenerateContentConfig(**cfg))
    um = getattr(r, "usage_metadata", None)
    usage = {"input_tokens": getattr(um, "prompt_token_count", None),
             "output_tokens": getattr(um, "candidates_token_count", None)} if um else {}
    return r.text or "", usage


def generate(
    *,
    provider: str,
    model: str,
    prompt: str,
    images: list[ImageInput] | None = None,
    schema: dict | None = None,
    schema_name: str = "result",
    system: str | None = None,
    purpose: str = "",
    run_id: str = "",
    fresh: bool = False,
    reasoning: str | None = "medium",
    validate=None,
) -> LLMResult:
    """Call a model. If `schema` is given the response is parsed JSON (and passed to `validate`,
    which may raise ValueError to trigger a bounded retry for malformed output)."""
    s = get_settings()
    images = images or []
    allowed = {m.strip() for m in s.allowed_models.split(",") if m.strip()}
    if model not in allowed:
        raise LLMError(f"Model '{model}' is not in the allowed model list ({', '.join(sorted(allowed))}).",
                       True, provider, model)
    key = cache_key(v=LLM_CACHE_VERSION, provider=provider, model=model, prompt=prompt, system=system,
                    schema=schema, images=[im.sha256 or str(hash(im.data)) for im in images],
                    reasoning=reasoning)
    cache = _cache_obj()
    if not fresh:
        hit = cache.get(key)
        if hit is not None:
            trace("llm_call", run_id=run_id, purpose=purpose, provider=provider, model=model, cache="hit",
                  cache_key=key)
            return LLMResult(data=hit.get("data"), text=hit.get("text", ""), provider=provider, model=model,
                             cached=True, usage=hit.get("usage", {}))

    if not s.key_for(provider):  # checked after the cache so cached runs reproduce without keys
        raise MissingKeyError(f"Missing API key for provider '{provider}'. Set it in source/.env.",
                              True, provider, model)
    last: Exception | None = None
    attempts = 0
    for attempt in range(s.max_retries + 1):
        attempts = attempt + 1
        try:
            with _sem(provider), Timer() as t:
                if provider == "openai":
                    text, usage = _call_openai(model, prompt, images, schema, schema_name, system, reasoning)
                elif provider == "gemini":
                    text, usage = _call_gemini(model, prompt, images, schema, system)
                else:
                    raise LLMError(f"Unknown provider {provider}", True, provider, model)
            data: Any = None
            if schema is not None:
                try:
                    data = json.loads(text)
                    if validate:
                        validate(data)
                except (json.JSONDecodeError, ValueError) as ve:
                    trace("llm_call", run_id=run_id, purpose=purpose, provider=provider, model=model,
                          attempt=attempts, status="malformed", error=str(ve)[:500], response=text[:4000])
                    last = LLMError(f"malformed structured output: {ve}", False, provider, model)
                    continue
            trace("llm_call", run_id=run_id, purpose=purpose, provider=provider, model=model, cache="miss",
                  cache_key=key, attempt=attempts, duration_ms=t.ms, usage=usage, prompt=prompt, system=system,
                  images=[im.label for im in images], response=text)
            cache.put(key, {"data": data, "text": text, "usage": usage, "model": model, "provider": provider})
            return LLMResult(data=data, text=text, provider=provider, model=model, duration_ms=t.ms,
                             usage=usage, attempts=attempts)
        except LLMError as e:
            last = e
            if e.permanent:
                break
        except Exception as e:  # noqa: BLE001 - classify SDK exceptions
            err = _classify_error(provider, model, e)
            last = err
            trace("llm_call", run_id=run_id, purpose=purpose, provider=provider, model=model, attempt=attempts,
                  status="error", permanent=err.permanent, error=str(err)[:500])
            if err.permanent:
                break
        if attempt < s.max_retries:
            time.sleep(min(60.0, (2 ** attempt) * 2) + random.uniform(0, 1.5))
    assert last is not None
    if isinstance(last, LLMError):
        raise last
    raise LLMError(str(last), False, provider, model)
