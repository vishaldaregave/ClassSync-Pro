# -*- coding: utf-8 -*-
"""Whisper / faster-whisper provider with VAD-chunked decoding."""

from __future__ import annotations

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
        self.cpu_threads = a_cfg.get("cpu_threads", 8)
        self.beam_size = a_cfg.get("beam_size", 2)
        self.local_files_only = a_cfg.get("local_files_only", True)
        self._model = None

    def _lazy_init(self) -> None:
        if self._model is not None:
            return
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
            raise RuntimeError("Whisper model failed to load. Run the local AI setup and preflight.") from e

    def transcribe_segment(self, audio_float32: np.ndarray, language: str = "en") -> str:
        if len(audio_float32) < 1600 or not np.any(audio_float32):
            return ""
        self._lazy_init()

        lang = normalize_whisper_lang(language)
        if self._model is not None:
            try:
                segs, _ = self._model.transcribe(
                    audio_float32,
                    language=lang,
                    beam_size=self.beam_size,
                    condition_on_previous_text=False,
                    vad_filter=False,
                    temperature=0.0,
                    no_speech_threshold=0.6,
                )
                return " ".join(s.text.strip() for s in segs if s.text and s.text.strip())
            except Exception as e:
                raise RuntimeError("Whisper failed to decode the audio segment.") from e
        raise RuntimeError("Whisper model is not loaded.")
