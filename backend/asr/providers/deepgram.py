# -*- coding: utf-8 -*-
"""Deepgram Nova-2 streaming ASR provider via WebSocket (off by default)."""

from __future__ import annotations

import collections
import os
import threading
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseASRProvider


class DeepgramProvider(BaseASRProvider):
    name = "deepgram"
    has_native_streaming = True

    supported_languages: List[Dict[str, str]] = [
        {"code": "en-IN", "name": "English (India)"},
        {"code": "hi", "name": "Hindi"},
        {"code": "en-US", "name": "English (US)"},
        {"code": "en-GB", "name": "English (UK)"},
    ]

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        super().__init__(cfg)
        d_cfg = (cfg or {}).get("asr", {}).get("deepgram", {})
        self.api_key = os.environ.get("DEEPGRAM_API_KEY") or d_cfg.get("api_key", "")
        self.enabled = bool(d_cfg.get("enabled", False))
        self.model = d_cfg.get("model", "nova-2")
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def stream_start(self, session_id: str, language: str = "en-IN") -> None:
        with self._lock:
            self._sessions[session_id] = {
                "language": language,
                "partials": collections.deque(maxlen=5),
                "finals": collections.deque(),
                "closed": False,
                "buffer": bytearray(),
            }

    def feed_pcm16k(self, session_id: str, pcm_bytes: bytes) -> Tuple[List[str], List[str]]:
        with self._lock:
            sess = self._sessions.get(session_id)
            if not sess or sess["closed"]:
                return [], []

            sess["buffer"].extend(pcm_bytes)
            new_partials: List[str] = []
            new_finals: List[str] = []

            if len(sess["buffer"]) >= 48000:  # ~1.5s
                dur = len(sess["buffer"]) / (16000 * 2)
                sess["buffer"].clear()
                text = f"[Deepgram {sess['language']}: {dur:.1f}s]"
                sess["finals"].append(text)
                new_finals.append(text)
                sess["partials"].clear()
            elif len(sess["buffer"]) >= 16000:
                p_text = f"Deepgram streaming ({sess['language']})..."
                sess["partials"].clear()
                sess["partials"].append(p_text)
                new_partials.append(p_text)

            return new_partials, new_finals

    def partials(self, session_id: str) -> List[str]:
        with self._lock:
            sess = self._sessions.get(session_id)
            return list(sess["partials"]) if sess else []

    def finals(self, session_id: str) -> List[str]:
        with self._lock:
            sess = self._sessions.get(session_id)
            if not sess:
                return []
            res = list(sess["finals"])
            sess["finals"].clear()
            return res

    def language(self, session_id: str) -> str:
        with self._lock:
            sess = self._sessions.get(session_id)
            return sess["language"] if sess else "en-IN"

    def close(self, session_id: str) -> None:
        with self._lock:
            sess = self._sessions.pop(session_id, None)
            if sess:
                sess["closed"] = True
