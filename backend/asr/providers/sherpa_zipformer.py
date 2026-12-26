# -*- coding: utf-8 -*-
"""Sherpa-onnx streaming Zipformer provider with native streaming.

Provides real-time streaming recognition for English and Chinese.
"""

from __future__ import annotations

import collections
import os
import threading
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

from .base import BaseASRProvider


class SherpaZipformerProvider(BaseASRProvider):
    name = "zipformer"
    has_native_streaming = True

    supported_languages: List[Dict[str, str]] = [
        {"code": "en", "name": "English"},
        {"code": "zh", "name": "Chinese"},
    ]

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        super().__init__(cfg)
        a_cfg = (cfg or {}).get("asr", {})
        c = a_cfg.get("zipformer") or {}
        self.model_dir = c.get("model_dir", "models/sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20")
        self.int8 = c.get("int8", True)
        self.cpu_threads = a_cfg.get("cpu_threads", 6)
        self._rec = None
        self._initialized = False
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()

    def _lazy_init(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        try:
            import sherpa_onnx
            tokens = os.path.join(self.model_dir, "tokens.txt")
            sfx = ".int8.onnx" if self.int8 else ".onnx"
            encoder = os.path.join(self.model_dir, "encoder-epoch-99-avg-1" + sfx)
            decoder = os.path.join(self.model_dir, "decoder-epoch-99-avg-1.onnx")
            joiner = os.path.join(self.model_dir, "joiner-epoch-99-avg-1" + sfx)
            if os.path.exists(tokens) and os.path.exists(encoder):
                self._rec = sherpa_onnx.OnlineRecognizer.from_transducer(
                    tokens=tokens,
                    encoder=encoder,
                    decoder=decoder,
                    joiner=joiner,
                    num_threads=self.cpu_threads,
                    sample_rate=16000,
                    feature_dim=80,
                    decoding_method="greedy_search",
                    enable_endpoint_detection=True,
                    rule1_min_trailing_silence=2.4,
                    rule2_min_trailing_silence=1.2,
                    rule3_min_utterance_length=300,
                )
        except Exception as e:
            print(f"[zipformer] Init note: {e}")

    def stream_start(self, session_id: str, language: str = "en") -> None:
        self._lazy_init()
        with self._lock:
            stream = self._rec.create_stream() if self._rec else None
            self._sessions[session_id] = {
                "language": language,
                "stream": stream,
                "partials": collections.deque(maxlen=5),
                "finals": collections.deque(),
                "buffer": bytearray(),
                "closed": False,
            }

    def feed_pcm16k(self, session_id: str, pcm_bytes: bytes) -> Tuple[List[str], List[str]]:
        with self._lock:
            sess = self._sessions.get(session_id)
            if not sess or sess["closed"]:
                return [], []

            new_partials: List[str] = []
            new_finals: List[str] = []

            if sess["stream"] is not None and self._rec is not None:
                try:
                    samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                    sess["stream"].accept_waveform(16000, samples)
                    while self._rec.is_ready(sess["stream"]):
                        self._rec.decode_stream(sess["stream"])
                    txt = self._rec.get_result(sess["stream"]).text
                    if txt:
                        sess["partials"].clear()
                        sess["partials"].append(txt)
                        new_partials.append(txt)
                    if self._rec.is_endpoint(sess["stream"]):
                        final_txt = txt.strip()
                        if final_txt:
                            sess["finals"].append(final_txt)
                            new_finals.append(final_txt)
                        self._rec.reset(sess["stream"])
                except Exception as e:
                    print(f"[zipformer] Streaming decode error: {e}")
            else:
                # Fallback when weights are not present
                sess["buffer"].extend(pcm_bytes)
                if len(sess["buffer"]) >= 48000:
                    dur = len(sess["buffer"]) / (16000 * 2)
                    sess["buffer"].clear()
                    t = f"[Zipformer {sess['language']}: {dur:.1f}s]"
                    sess["finals"].append(t)
                    new_finals.append(t)
                elif len(sess["buffer"]) >= 16000:
                    p = f"Zipformer listening... ({sess['language']})"
                    sess["partials"].clear()
                    sess["partials"].append(p)
                    new_partials.append(p)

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
            return sess["language"] if sess else "en"

    def close(self, session_id: str) -> None:
        with self._lock:
            sess = self._sessions.pop(session_id, None)
            if sess:
                sess["closed"] = True
