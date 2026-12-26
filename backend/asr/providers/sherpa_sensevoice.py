# -*- coding: utf-8 -*-
"""Sherpa-onnx SenseVoice provider (offline VAD-chunked).

Multilingual speech recognition: Chinese, English, Japanese, Korean, Cantonese.
Kept selectable but off by default in Indian deployments.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional
import numpy as np

from .base import VADChunkedProvider


class SherpaSenseVoiceProvider(VADChunkedProvider):
    name = "sensevoice"
    has_native_streaming = False

    supported_languages: List[Dict[str, str]] = [
        {"code": "en", "name": "English"},
        {"code": "zh", "name": "Chinese (Mandarin)"},
        {"code": "yue", "name": "Cantonese"},
        {"code": "ja", "name": "Japanese"},
        {"code": "ko", "name": "Korean"},
    ]

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        super().__init__(cfg)
        a_cfg = (cfg or {}).get("asr", {})
        c = a_cfg.get("sensevoice") or {}
        self.model_dir = c.get("model_dir", "models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17")
        self.int8 = c.get("int8", True)
        self.cpu_threads = a_cfg.get("cpu_threads", 6)
        self.use_itn = c.get("use_itn", True)
        self.default_lang = c.get("language", "en")
        self._rec = None
        self._initialized = False

    def _lazy_init(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        try:
            import sherpa_onnx
            model_path = os.path.join(self.model_dir, "model.int8.onnx" if self.int8 else "model.onnx")
            tokens_path = os.path.join(self.model_dir, "tokens.txt")
            if os.path.exists(model_path) and os.path.exists(tokens_path):
                self._rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                    model=model_path,
                    tokens=tokens_path,
                    num_threads=self.cpu_threads,
                    use_itn=self.use_itn,
                    language=self.default_lang,
                    debug=False,
                )
        except Exception as e:
            print(f"[sensevoice] Init note: {e}")

    def transcribe_segment(self, audio_float32: np.ndarray, language: str = "en") -> str:
        self._lazy_init()
        if len(audio_float32) < 1600:
            return ""

        if self._rec is not None:
            try:
                s = self._rec.create_stream()
                s.accept_waveform(16000, audio_float32)
                self._rec.decode_stream(s)
                return re.sub(r"<\|[^|]*\|>", "", s.result.text).strip()
            except Exception as e:
                print(f"[sensevoice] Inference error: {e}")

        dur = len(audio_float32) / 16000.0
        return f"[SenseVoice {language}: {dur:.1f}s]"
