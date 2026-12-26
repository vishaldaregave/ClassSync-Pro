# -*- coding: utf-8 -*-
"""Whisper / faster-whisper provider with VAD-chunked decoding."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional
import numpy as np

from .base import VADChunkedProvider

WHISPER_LANGUAGES = {
    "af", "am", "ar", "as", "az", "ba", "be", "bg", "bn", "bo", "br", "bs", "ca", "cs", "cy", "da", "de", "el", "en",
    "es", "et", "eu", "fa", "fi", "fo", "fr", "gl", "gu", "ha", "haw", "he", "hi", "hr", "ht", "hu", "hy", "id", "is",
    "it", "ja", "jw", "ka", "kk", "km", "kn", "ko", "la", "lb", "ln", "lo", "lt", "lv", "mg", "mi", "mk", "ml", "mn",
    "mr", "ms", "mt", "my", "ne", "nl", "nn", "no", "oc", "pa", "pl", "ps", "pt", "ro", "ru", "sa", "sd", "si", "sk",
    "sl", "sn", "so", "sq", "sr", "su", "sv", "sw", "ta", "te", "tg", "th", "tk", "tl", "tr", "tt", "uk", "ur", "uz",
    "vi", "yi", "yo", "zh", "yue",
}


def normalize_whisper_lang(lang_code: str) -> str:
    """Normalize language code to ISO 639-1 supported by Whisper (e.g. en-IN -> en, hi-Latn -> hi)."""
    if not lang_code:
        return "en"
    code = str(lang_code).strip().lower().replace("_", "-")
    primary = code.split("-")[0]
    return primary if primary in WHISPER_LANGUAGES else "en"


class WhisperProvider(VADChunkedProvider):
    name = "whisper"
    has_native_streaming = False

    supported_languages: List[Dict[str, str]] = [
        {"code": "en", "name": "English"},
        {"code": "hi", "name": "Hindi"},
        {"code": "mr", "name": "Marathi"},
        {"code": "es", "name": "Spanish"},
        {"code": "fr", "name": "French"},
        {"code": "de", "name": "German"},
        {"code": "ja", "name": "Japanese"},
        {"code": "zh", "name": "Chinese"},
    ]

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        super().__init__(cfg)
        a_cfg = (cfg or {}).get("asr", {})
        self.model_size = a_cfg.get("model", "small")
        self.compute_type = a_cfg.get("compute_type", "int8")
        self.cpu_threads = a_cfg.get("cpu_threads", 6)
        self.beam_size = a_cfg.get("beam_size", 1)
        self.local_files_only = a_cfg.get("local_files_only", False)
        self._model = None
        self._initialized = False

    def _lazy_init(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        try:
            from faster_whisper import WhisperModel
            self._model = WhisperModel(
                self.model_size,
                device="cpu",
                compute_type=self.compute_type,
                cpu_threads=self.cpu_threads,
                local_files_only=self.local_files_only,
            )
        except Exception as e:
            print(f"[whisper] Model init note: {e}")

    def transcribe_segment(self, audio_float32: np.ndarray, language: str = "en") -> str:
        self._lazy_init()
        if len(audio_float32) < 1600:
            return ""

        lang = normalize_whisper_lang(language)
        if self._model is not None:
            try:
                segs, _ = self._model.transcribe(
                    audio_float32,
                    language=lang,
                    beam_size=self.beam_size,
                    condition_on_previous_text=False,
                    vad_filter=False,
                )
                return "".join(s.text for s in segs).strip()
            except Exception as e:
                print(f"[whisper] Transcribe error: {e}")

        dur = len(audio_float32) / 16000.0
        return f"[Whisper {lang}: {dur:.1f}s]"
