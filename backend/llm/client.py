# -*- coding: utf-8 -*-
"""OpenAI-compatible LLM client adapter with self-hosted default.

Features:
  - Default self-hosted OpenAI-compatible endpoint (Ollama http://localhost:11434/v1 or vLLM)
  - No API key required for self-hosted endpoints
  - Retry ONLY on HTTP 429 (Rate Limit) and 5xx (Server Errors)
  - Configurable timeout
  - Forgiving JSON parsing (markdown code fences, unescaped LaTeX, truncated brackets)
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple, Union


def close_truncated_json(t: str) -> str:
    """Repair truncated JSON: closes open strings, removes dangling keys/commas, and closes brackets."""
    stack = []
    in_str = False
    esc = False
    for ch in t:
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                stack.append("}")
            elif ch == "[":
                stack.append("]")
            elif ch in "}]" and stack:
                stack.pop()

    s = t
    if esc:
        s = s[:-1]
    if in_str:
        s += '"'
    s = re.sub(r"[,\s]*$", "", s)
    s = re.sub(r'"[^"]*"\s*:\s*$', "", s)  # dangling "key":
    s = re.sub(r"[,\s]*$", "", s)
    for closer in reversed(stack):
        s += closer
    return s


def loads_forgiving(text: str) -> Any:
    """Fault-tolerant JSON parser: strips markdown fences, repairs LaTeX backslashes, fixes truncated outputs."""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t[:4].lower() == "json":
            t = t[4:]
        t = t.strip()

    def fix_latex_backslashes(x: str) -> str:
        return re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", x)

    candidates = [
        t,
        fix_latex_backslashes(t),
        close_truncated_json(t),
        close_truncated_json(fix_latex_backslashes(t)),
    ]
    last_err = None
    for cand in candidates:
        try:
            return json.loads(cand)
        except json.JSONDecodeError as e:
            last_err = e
    if last_err:
        raise last_err
    return {}


class LLMClient:
    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        cfg = cfg or {}
        llm_cfg = cfg.get("llm") or cfg.get("deepseek") or {}

        # Default to self-hosted OpenAI-compatible endpoint (e.g. Ollama or local vLLM)
        self.base_url = (
            os.environ.get("LLM_BASE_URL")
            or llm_cfg.get("base_url")
            or "http://localhost:11434/v1"
        ).rstrip("/")

        self.api_key = (
            os.environ.get("LLM_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
            or llm_cfg.get("api_key")
            or ""
        )

        self.model = (
            os.environ.get("LLM_MODEL")
            or llm_cfg.get("model")
            or "qwen2.5:7b"
        )

        self.timeout = int(llm_cfg.get("timeout_s", 120))
        self.max_input_chars = int(llm_cfg.get("max_input_chars", 60000))

    @property
    def is_local(self) -> bool:
        low = self.base_url.lower()
        return "localhost" in low or "127.0.0.1" in low or "::1" in low

    @property
    def ready(self) -> bool:
        # Local endpoints do not require an API key
        if self.is_local:
            return True
        return bool(self.api_key)

    def _should_retry_http_code(self, status_code: int) -> bool:
        """Retry ONLY on 429 (rate limit) and 5xx (server errors)."""
        return status_code == 429 or (500 <= status_code <= 599)

    def chat(
        self,
        system_prompt: str,
        user_message: str,
        retries: int = 2,
        temperature: float = 0.2,
    ) -> Any:
        """Execute chat completion and return parsed forgiving JSON or response string."""
        url = f"{self.base_url}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message[: self.max_input_chars]},
            ],
            "temperature": temperature,
        }

        data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data_bytes, headers=headers)
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        last_err: Optional[Exception] = None
        delay = 1.0

        for attempt in range(retries + 1):
            try:
                with opener.open(req, timeout=self.timeout) as resp:
                    resp_body = resp.read().decode("utf-8")
                    parsed = json.loads(resp_body)
                    content = parsed["choices"][0]["message"]["content"]
                    try:
                        return loads_forgiving(content)
                    except Exception:
                        return content
            except urllib.error.HTTPError as e:
                last_err = e
                # Check if retry is allowed
                if self._should_retry_http_code(e.code) and attempt < retries:
                    time.sleep(delay)
                    delay *= 2.0
                    continue
                # Do NOT retry on 400, 401, 403, 404, etc.
                raise e
            except (urllib.error.URLError, TimeoutError) as e:
                last_err = e
                if attempt < retries:
                    time.sleep(delay)
                    delay *= 2.0
                    continue
                raise e

        if last_err:
            raise last_err
        raise RuntimeError("LLM request failed")
