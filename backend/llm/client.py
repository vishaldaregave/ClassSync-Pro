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
import socket
import time
from urllib.parse import urlparse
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


class _LocalRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlparse(newurl).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise PermissionError("The LLM redirect is disabled by the cross-border transfer policy.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class LLMClient:
    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        cfg = cfg or {}
        llm_cfg = cfg.get("llm") or cfg.get("deepseek") or {}
        provider = (os.environ.get("LLM_PROVIDER") or llm_cfg.get("provider") or "ollama").strip().lower()
        self.provider = "ollama" if provider == "local" else provider
        self._availability = None
        self.allow_cross_border = cfg.get("privacy", {}).get("allow_cross_border", False)

        if provider == "gemini":
            self.base_url = "https://generativelanguage.googleapis.com/v1beta/openai"
            self.api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("LLM_API_KEY") or ""
            self.model = os.environ.get("LLM_MODEL") or "gemini-2.5-flash"
        else:
            self.base_url = (
                os.environ.get("LLM_BASE_URL") or llm_cfg.get("base_url") or "http://localhost:11434/v1"
            ).rstrip("/")
            self.api_key = (
                os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or llm_cfg.get("api_key") or ""
            )
            self.model = os.environ.get("LLM_MODEL") or llm_cfg.get("model") or "qwen2.5:3b"
            if self.provider == "ollama" and self.is_local:
                self.api_key = ""

        self.timeout = int(llm_cfg.get("timeout_s", 120))
        self.max_input_chars = int(llm_cfg.get("max_input_chars", 60000))
        self._context_tokens = max(1024, int(llm_cfg.get("context_tokens", 4096)))
        self._context_checked = False

    def context_tokens(self) -> int:
        if self.provider == "ollama" and self.is_local and not self._context_checked:
            self._context_checked = True
            root = urlparse(self.base_url)
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _LocalRedirectHandler())
            try:
                with opener.open(f"{root.scheme}://{root.netloc}/api/ps", timeout=0.5) as response:
                    models = json.load(response).get("models", [])
                for model in models:
                    length = model.get("context_length")
                    if model.get("name") == self.model and type(length) is int and length >= 1024:
                        self._context_tokens = min(length, self._context_tokens)
                        break
            except (OSError, ValueError, TypeError, AttributeError):
                pass
        return self._context_tokens

    @property
    def is_local(self) -> bool:
        return urlparse(self.base_url).hostname in {"localhost", "127.0.0.1", "::1"}

    @property
    def unavailable_reason(self) -> str:
        if self.provider == "ollama":
            if not self.is_local:
                return "Ollama requires a loopback endpoint. Configure a remote provider explicitly."
            if not self._local_model_available():
                return f"Local Ollama or model {self.model} is unavailable. Start Ollama and verify the model with preflight."
        if self.is_local:
            return ""
        if not self.allow_cross_border:
            return "The remote LLM is disabled by the cross-border transfer policy."
        if not self.api_key:
            return "The configured LLM API key is missing."
        return ""

    def _local_model_available(self) -> bool:
        now = time.monotonic()
        if self._availability and now - self._availability[0] < 5:
            return self._availability[1]
        available = False
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _LocalRedirectHandler())
        try:
            with opener.open(f"{self.base_url}/models", timeout=0.35) as response:
                models = json.load(response).get("data", [])
            available = any(model.get("id") == self.model for model in models)
        except (OSError, ValueError, AttributeError):
            pass
        self._availability = (now, available)
        return available

    @property
    def ready(self) -> bool:
        return not self.unavailable_reason

    def is_reachable(self, timeout: float = 0.35) -> bool:
        if not self.ready:
            return False
        if self.provider == "ollama":
            return True
        if not self.is_local:
            return True
        try:
            u = urlparse(self.base_url)
            host = u.hostname or "127.0.0.1"
            port = u.port or (443 if u.scheme == "https" else 80)
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            return False

    def _should_retry_http_code(self, status_code: int) -> bool:
        """Retry ONLY on 429 (rate limit) and 5xx (server errors)."""
        return status_code == 429 or (500 <= status_code <= 599)

    def chat_schema(self, system, user, schema, *, timeout=40, max_tokens=600, think=False):
        if self.provider != "ollama" or not self.is_local:
            raise PermissionError("Structured study generation requires loopback Ollama")
        if len(user) > self.max_input_chars:
            raise ValueError("Structured input exceeds the configured limit; no text was truncated")
        origin = urlparse(self.base_url)
        request = urllib.request.Request(f"{origin.scheme}://{origin.netloc}/api/chat",
            data=json.dumps({"model": self.model, "stream": False, "format": schema,
                             "think": think, "messages": [{"role": "system", "content": system},
                                                          {"role": "user", "content": user}],
                             "options": {"num_ctx": self.context_tokens(), "num_predict": max_tokens,
                                         "temperature": 0, "seed": 42}}, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _LocalRedirectHandler())
        with opener.open(request, timeout=min(timeout, self.timeout)) as response:
            payload = json.loads(response.read(512 * 1024))
        self.last_structured_stats = {key: payload.get(key) for key in (
            "done_reason", "load_duration", "total_duration", "prompt_eval_count", "eval_count",
        )}
        message = payload.get("message")
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            return None
        self.last_structured_stats["thinking_chars"] = len(message.get("thinking") or "")
        try:
            return json.loads(message["content"])
        except ValueError:
            return None

    def chat(
        self,
        system_prompt: str,
        user_message: str,
        retries: int = 2,
        temperature: float = 0.2,
        json_object: bool = False,
        max_tokens: Optional[int] = None,
    ) -> Any:
        """Execute chat completion and return parsed forgiving JSON or response string."""
        if not self.ready:
            raise PermissionError(self.unavailable_reason)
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
        if json_object and self.provider == "ollama":
            payload["response_format"] = {"type": "json_object"}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        data_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data_bytes, headers=headers)
        handlers = [urllib.request.ProxyHandler({})]
        if not self.allow_cross_border or self.provider == "ollama":
            handlers.append(_LocalRedirectHandler())
        opener = urllib.request.build_opener(*handlers)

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
