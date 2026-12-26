# -*- coding: utf-8 -*-
"""Common interface and base classes for speech recognition providers.

Interface contract:
  - stream_start(session_id: str, language: str = "en") -> None
  - feed_pcm16k(session_id: str, pcm_bytes: bytes) -> tuple[list[str], list[str]]
  - partials(session_id: str) -> list[str]
  - finals(session_id: str) -> list[str]
  - language(session_id: str) -> str
  - close(session_id: str) -> None
"""

from __future__ import annotations

import abc
import collections
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import numpy as np


class BaseASRProvider(abc.ABC):
    """Abstract base class for all ASR providers."""

    name: str = "base"
    has_native_streaming: bool = False
    supported_languages: List[Dict[str, str]] = []

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        self.cfg = cfg or {}

    @abc.abstractmethod
    def stream_start(self, session_id: str, language: str = "en") -> None:
        """Start a streaming session with the specified language."""
        raise NotImplementedError

    @abc.abstractmethod
    def feed_pcm16k(self, session_id: str, pcm_bytes: bytes) -> Tuple[List[str], List[str]]:
        """Feed 16kHz 16-bit mono PCM bytes to the provider.

        Returns:
            Tuple of (partials, finals) generated during this feed step.
        """
        raise NotImplementedError

    @abc.abstractmethod
    def partials(self, session_id: str) -> List[str]:
        """Return and retain/clear current partial recognition hypothesis."""
        raise NotImplementedError

    @abc.abstractmethod
    def finals(self, session_id: str) -> List[str]:
        """Return and clear any unconsumed finalized transcript sentences."""
        raise NotImplementedError

    @abc.abstractmethod
    def language(self, session_id: str) -> str:
        """Return active language code for the session."""
        raise NotImplementedError

    @abc.abstractmethod
    def close(self, session_id: str) -> None:
        """End the streaming session and clean up resources."""
        raise NotImplementedError

    def transcribe_segment(self, audio_float32: np.ndarray, language: str = "en") -> str:
        """Offline or segment transcription helper."""
        return ""

    @classmethod
    def get_capabilities(cls) -> Dict[str, Any]:
        """Return capability metadata for UI configuration and selection."""
        return {
            "name": cls.name,
            "has_native_streaming": cls.has_native_streaming,
            "languages": cls.supported_languages,
        }


class VADChunkedProvider(BaseASRProvider):
    """Adapter for offline/batch models to provide the streaming interface.

    Accumulates 16kHz PCM audio, tracks voice activity / utterance boundaries,
    emits intermediate partial placeholders or progress, and decodes finalized
    speech segments using transcribe_segment().
    """

    has_native_streaming: bool = False

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        super().__init__(cfg)
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        vad_cfg = (cfg or {}).get("vad", {})
        self.silence_threshold_energy = float(vad_cfg.get("energy_threshold", 0.015))
        self.min_speech_bytes = int(vad_cfg.get("min_speech_ms", 250) * 16 * 2)  # 16 samples/ms * 2 bytes/sample
        self.max_utt_bytes = int(vad_cfg.get("max_utterance_ms", 7000) * 16 * 2)
        self.silence_flush_bytes = int(vad_cfg.get("min_silence_ms", 600) * 16 * 2)

    def stream_start(self, session_id: str, language: str = "en") -> None:
        with self._lock:
            self._sessions[session_id] = {
                "language": language,
                "pcm_buffer": bytearray(),
                "speech_buffer": bytearray(),
                "silence_bytes": 0,
                "is_speaking": False,
                "partials": collections.deque(maxlen=5),
                "finals": collections.deque(),
                "last_active": time.time(),
            }

    def feed_pcm16k(self, session_id: str, pcm_bytes: bytes) -> Tuple[List[str], List[str]]:
        with self._lock:
            sess = self._sessions.get(session_id)
            if not sess:
                self.stream_start(session_id)
                sess = self._sessions[session_id]

            if not pcm_bytes:
                return list(sess["partials"]), []

            new_finals: List[str] = []
            new_partials: List[str] = []

            # Compute short-term RMS energy to detect speech presence
            audio_samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
            rms = np.sqrt(np.mean(audio_samples**2)) if len(audio_samples) > 0 else 0.0
            is_speech = rms > self.silence_threshold_energy

            if is_speech:
                sess["speech_buffer"].extend(pcm_bytes)
                sess["silence_bytes"] = 0
                sess["is_speaking"] = True
                # Partial hypothesis feedback
                speech_dur_s = len(sess["speech_buffer"]) / (16000 * 2)
                p_text = f"[{sess['language']} ~{speech_dur_s:.1f}s...]"
                sess["partials"].clear()
                sess["partials"].append(p_text)
                new_partials.append(p_text)
            else:
                if sess["is_speaking"]:
                    sess["speech_buffer"].extend(pcm_bytes)
                    sess["silence_bytes"] += len(pcm_bytes)

            # Check if an utterance is complete:
            # 1. Trailing silence threshold exceeded while speech was active and sufficiently long
            # 2. Or maximum utterance duration reached
            utt_len = len(sess["speech_buffer"])
            should_flush = False
            if sess["is_speaking"] and sess["silence_bytes"] >= self.silence_flush_bytes:
                if utt_len >= self.min_speech_bytes:
                    should_flush = True
                else:
                    # Too short, drop noise
                    sess["speech_buffer"].clear()
                    sess["is_speaking"] = False
                    sess["silence_bytes"] = 0
            elif utt_len >= self.max_utt_bytes:
                should_flush = True

            if should_flush:
                audio_bytes = bytes(sess["speech_buffer"])
                sess["speech_buffer"].clear()
                sess["silence_bytes"] = 0
                sess["is_speaking"] = False
                sess["partials"].clear()

                float_samples = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                text = self.transcribe_segment(float_samples, language=sess["language"])
                if text and text.strip():
                    clean_text = text.strip()
                    sess["finals"].append(clean_text)
                    new_finals.append(clean_text)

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
            if sess and sess["speech_buffer"] and len(sess["speech_buffer"]) >= self.min_speech_bytes:
                audio_bytes = bytes(sess["speech_buffer"])
                float_samples = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32) / 32768.0
                try:
                    text = self.transcribe_segment(float_samples, language=sess["language"])
                    if text and text.strip():
                        sess["finals"].append(text.strip())
                except Exception:
                    pass
