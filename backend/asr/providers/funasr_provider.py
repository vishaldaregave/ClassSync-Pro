# -*- coding: utf-8 -*-
"""FunASR provider (offline VAD-chunked).

Kept selectable for compatibility, off by default in India.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
import numpy as np

from .base import VADChunkedProvider


class FunASRProvider(VADChunkedProvider):
    name = "funasr"
    has_native_streaming = False

    supported_languages: List[Dict[str, str]] = [
        {"code": "zh", "name": "Chinese"},
        {"code": "en", "name": "English"},
    ]

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        super().__init__(cfg)
        c = (cfg or {}).get("asr", {}).get("funasr", {})
        self.model_name = c.get("model", "iic/SenseVoiceSmall")
        self.default_lang = c.get("language", "zh")
        self._model = None
        self._initialized = False

    def _lazy_init(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        try:
            from funasr import AutoModel
            self._model = AutoModel(
                model=self.model_name,
                device="cpu",
                disable_update=True,
                disable_pbar=True,
                disable_log=True,
            )
        except Exception as e:
            print(f"[funasr] Init note: {e}")

    def transcribe_segment(self, audio_float32: np.ndarray, language: str = "zh") -> str:
        self._lazy_init()
        if len(audio_float32) < 1600:
            return ""

        if self._model is not None:
            try:
                res = self._model.generate(input=audio_float32, cache={}, language=language, batch_size_s=60)
                if res:
                    txt = res[0].get("text", "")
                    return re.sub(r"<\|[^|]*\|>", "", txt).strip()
            except Exception as e:
                print(f"[funasr] Inference error: {e}")

        dur = len(audio_float32) / 16000.0
        return f"[FunASR {language}: {dur:.1f}s]"
