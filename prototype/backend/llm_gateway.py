"""OpenAI-compatible LLM Gateway with latency/token accounting, retries, and clean fallback signaling."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx


def _load_dotenv_if_present() -> None:
    """Lightweight .env loader (no hard dependency on python-dotenv)."""
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


@dataclass
class LLMCallResult:
    ok: bool
    content: str
    latency_ms: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    retries: int
    fallback_used: bool
    model: str
    error: Optional[str] = None

    def to_meta(self) -> Dict[str, Any]:
        return {
            "latency_ms": self.latency_ms,
            "tokens": self.total_tokens,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "retries": self.retries,
            "fallback_used": self.fallback_used,
            "model": self.model,
        }

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class LLMGateway:
    """Unified OpenAI-compatible chat completion client with retry and accounting."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout_sec: Optional[float] = None,
        max_retries: int = 2,
    ) -> None:
        _load_dotenv_if_present()
        self.api_key = (api_key if api_key is not None else os.getenv("LLM_API_KEY", "")).strip()
        self.base_url = (
            base_url if base_url is not None else os.getenv("LLM_BASE_URL", "https://api.openai.com/v1")
        ).rstrip("/")
        self.model = (model if model is not None else os.getenv("LLM_MODEL", "gpt-4o-mini")).strip()
        self.timeout_sec = float(
            timeout_sec if timeout_sec is not None else os.getenv("LLM_TIMEOUT_SEC", "45")
        )
        self.max_retries = max(0, int(max_retries))

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key) and self.api_key != "your_api_key_here"

    def chat(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 512,
        seed: Optional[int] = None,
        json_mode: bool = False,
    ) -> LLMCallResult:
        t0 = time.perf_counter()
        if not self.is_configured:
            return LLMCallResult(
                ok=False,
                content="",
                latency_ms=int((time.perf_counter() - t0) * 1000),
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                retries=0,
                fallback_used=True,
                model=self.model,
                error="LLM_API_KEY not configured",
            )

        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if seed is not None:
            payload["seed"] = int(seed)
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        last_err: Optional[str] = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_sec) as client:
                    resp = client.post(url, headers=headers, json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    content = (
                        data.get("choices", [{}])[0]
                        .get("message", {})
                        .get("content", "")
                        .strip()
                    )
                    usage = data.get("usage") or {}
                    p_tok = int(usage.get("prompt_tokens", 0))
                    c_tok = int(usage.get("completion_tokens", 0))
                    t_tok = int(usage.get("total_tokens", p_tok + c_tok))
                    if content:
                        return LLMCallResult(
                            ok=True,
                            content=content,
                            latency_ms=int((time.perf_counter() - t0) * 1000),
                            prompt_tokens=p_tok,
                            completion_tokens=c_tok,
                            total_tokens=t_tok,
                            retries=attempt,
                            fallback_used=False,
                            model=self.model,
                        )
                    last_err = f"Empty content on HTTP 200 (completion_tokens={c_tok})"
                else:
                    last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
            except Exception as exc:  # noqa: BLE001
                last_err = f"{type(exc).__name__}: {exc}"

            if attempt < self.max_retries:
                time.sleep(min(1.5 * (attempt + 1), 3.0))

        return LLMCallResult(
            ok=False,
            content="",
            latency_ms=int((time.perf_counter() - t0) * 1000),
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            retries=self.max_retries,
            fallback_used=True,
            model=self.model,
            error=last_err or "unknown gateway error",
        )


def extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    """Extract a JSON object from plain JSON or markdown-fenced LLM output."""
    text = (raw_text or "").strip()
    if not text:
        return None
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
    return None
