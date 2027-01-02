# -*- coding: utf-8 -*-
"""Speech recognition worker thread.

Which model is used is decided in asr_backends.py (whisper / sensevoice / funasr / zipformer),
selected via `asr.backend` in config.json. This layer only handles queuing, cleanup, and stats——
swapping backends doesn't affect it.

The VAD has already segmented the speech, so we don't let the model do its own VAD here.
Each sentence is decoded independently, without prior context: in class, once the context bleeds
over, whisper easily keeps making things up following its own earlier mistake.

Backlog monitoring: if the CPU can't keep up, the queue grows, and the service reports the
backlog count to the UI, so you know right away that captions are slowing down, rather than
discovering after class that half of it was missed.
"""
import queue
import re
import threading
import time
from collections import deque

if __package__:
    from .asr_backends import make_backend
else:
    from asr_backends import make_backend

DEFAULT_DROP_TEXTS = [
    # English YouTube / Whisper artifacts
    "thank you for watching",
    "thanks for watching",
    "please like and subscribe",
    "subscribe to the channel",
    "subtitles by",
    "don't forget to subscribe",
    "see you in the next video",
    "thanks for listening",
    # Hindi / Hinglish artifacts
    "देखने के लिए धन्यवाद",
    "वीडियो देखने के लिए धन्यवाद",
    "चैनल को सब्सक्राइब करें",
    "सब्सक्राइब करना न भूलें",
    "लाइक और शेयर करें",
    "अगले वीडियो में मिलते हैं",
    "dekhne ke liye dhanyawad",
]


class ASRWorker:
    def __init__(self, cfg, on_result, on_status=None):
        a = cfg["asr"]
        self.cfg = a
        self.preview_mode = a.get("preview_mode", "auto")
        if self.preview_mode not in {"auto", "adaptive", "on", "off"}:
            raise ValueError("preview_mode must be auto, adaptive, on, or off")
        self.on_result = on_result
        self.on_status = on_status
        self.capacity = int(a.get("max_pending_segments", 8))
        if not 1 <= self.capacity <= 64:
            raise ValueError("max_pending_segments must be between 1 and 64")
        self.q = queue.Queue(maxsize=self.capacity + 1)
        self._admission = threading.Lock()
        self._decode_gate = threading.Lock()
        self._abort = threading.Event()
        self._next_preview_at = 0.0
        self.overloaded = 0
        self.backend = None
        self.thread = None
        self.running = False
        self.ready = False
        self.busy = False
        self.total_audio = 0.0
        self.total_proc = 0.0
        self._pg = None
        self.drops = deque(maxlen=128)
        self.retries = 0    # sentences saved by retrying without a prompt

    def _decode(self, audio, with_prompt):
        return self.backend.transcribe(audio, with_prompt=with_prompt)

    @property
    def preview_enabled(self):
        if self.preview_mode == "off" or self.backend is None:
            return False
        return (self.preview_mode in {"on", "adaptive"} or self.backend_name != "whisper"
                or getattr(self.backend, "device", None) == "cuda")

    def preview_window_frames(self, frame_count, silence_samples, previous_samples, previous_at, now):
        if not self.preview_enabled or not self.ready or self.busy or self.backlog:
            return 0
        if self.preview_mode == "adaptive":
            return 48 if (frame_count >= 48 and not silence_samples and not previous_samples
                          and now >= self._next_preview_at) else 0
        return 172 if (frame_count * 512 >= 16000 and frame_count * 512 - previous_samples >= 14400
                       and now - previous_at >= 0.95) else 0

    def transcribe_preview(self, audio, is_current=None):
        """Fast non-blocking preview decode for live partial captions during speech."""
        if not self.ready or self.busy or self.backlog > 0 or not self.preview_enabled:
            return ""
        if not self._decode_gate.acquire(blocking=False):
            return ""
        started = None
        try:
            if (not self.running or self.busy or self.backlog > 0
                    or (is_current is not None and not is_current())):
                return ""
            started = time.monotonic()
            if getattr(self.backend, "name", "") == "whisper":
                raw = self.backend.transcribe(audio, with_prompt=False, beam_size=1, preview=True)
            else:
                raw = self.backend.transcribe(audio, with_prompt=False)
            txt, _ = self._clean(raw, check_echo=False)
            return txt
        except Exception:
            return ""
        finally:
            if started is not None and self.preview_mode == "adaptive":
                finished = time.monotonic()
                elapsed = finished - started
                self._next_preview_at = finished + min(4.0, 2 * elapsed) if elapsed > 0.75 else finished
            self._decode_gate.release()

    def _prompt_words(self):
        """Tokenize the prompt for echo detection across English and Hindi."""
        p = re.sub(r"[,\.!?;:\s\u0964\u0965]+", " ", self.cfg.get("prompt") or "").strip().lower()
        words = p.split()
        return set(words)

    def _echoes_prompt(self, text):
        prompt_words = self._prompt_words()
        if not prompt_words or len(text) < 6:
            return False
        clean_text = re.sub(r"[,\.!?;:\s\u0964\u0965]+", " ", text).strip().lower()
        words = clean_text.split()
        if not words:
            return False
        # If noticeably longer than the prompt, it has real lecture content
        if len(words) > len(prompt_words) * 1.4:
            return False
        hit_ratio = sum(1 for w in words if w in prompt_words) / len(words)
        return hit_ratio > 0.85

    def load(self):
        self.backend = make_backend(self.cfg)
        el = self.backend.load()
        self.ready = True
        return el

    @property
    def backend_name(self):
        return self.backend.name if self.backend else (self.cfg.get("backend") or "whisper")

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True, name="asr")
        self.thread.start()

    def stop(self, wait=True, timeout=25.0):
        with self._admission:
            if self.running:
                self.running = False
                self.q.put_nowait(None)
        if wait and self.thread and self.thread.is_alive() and threading.current_thread() is not self.thread:
            self.thread.join(timeout=timeout)
            if self.thread.is_alive():
                self._abort.set()
                if self.on_status:
                    self.on_status("ASR stop timed out: pending captions may be missing; consult the recording")

    def submit(self, utt, meta):
        with self._admission:
            if not self.running:
                return False
            if self.q.qsize() < self.capacity:
                self.q.put_nowait((utt, meta, time.perf_counter()))
                return True
            self.overloaded += 1
            count = self.overloaded
        if self.on_status and (count == 1 or count % 10 == 0):
            self.on_status(f"ASR backlog full: {count} segment(s) skipped; captions may have gaps")
        return False

    @property
    def backlog(self):
        return self.q.qsize()

    @property
    def rtf(self):
        return (self.total_proc / self.total_audio) if self.total_audio > 0.5 else 0.0

    def _clean(self, text, check_echo=True):
        """Return (text, discard_reason). The discard reason is counted in stats, to help track down dropped words."""
        text = (text or "").strip()
        if not text:
            return "", "empty recognition"

        # Hallucination filter per provider and global
        provider_drops = (self.cfg.get("provider_drop_texts") or {}).get(self.backend_name, [])
        all_drop_texts = list(self.cfg.get("drop_texts") or DEFAULT_DROP_TEXTS) + provider_drops
        text_lower = text.lower()
        for bad in all_drop_texts:
            if bad.lower() in text_lower:
                return "", f"hallucinated subtitle ({bad})"

        if len(text) < self.cfg.get("min_chars", 2):
            return "", "too short"

        # Prompt echo check
        if check_echo and self.backend and getattr(self.backend, "supports_prompt", False) and self._echoes_prompt(text):
            return "", "prompt echo"

        # Repeated token decoding loop (e.g. "word word word word" or "है है है है")
        if re.search(r"\b(\w+)(?:\s+\1){3,}\b", text, re.IGNORECASE):
            return "", "decoding crash (repeated word loop)"
        if re.search(r"([\u0900-\u097F]+)(?:\s+\1){3,}", text):
            return "", "decoding crash (repeated word loop)"

        # Character repetition crash (e.g. "aaaaaa" or "............")
        if len(set(text)) <= 2 and len(text) > 6:
            return "", "decoding crash (repeated text)"

        return text, None

    def _loop(self):
        while True:
            item = self.q.get()
            if item is None:
                break
            if self._abort.is_set():
                continue
            utt, meta, queued_at = item
            decode_started = time.perf_counter()
            text = ""
            reason = None
            self.busy = True
            try:
                with self._decode_gate:
                    if self._abort.is_set():
                        continue
                    decode_started = time.perf_counter()
                    raw_text = self._decode(utt.audio, with_prompt=True)
                    text, reason = self._clean(raw_text, check_echo=True)
                    if not text and reason == "prompt echo":
                        self.retries += 1
                        raw_text = self._decode(utt.audio, with_prompt=False)
                        text, reason = self._clean(raw_text, check_echo=False)
            except Exception as e:
                reason = f"decode error ({e})"
            finally:
                self.busy = False

            dur = len(utt.audio) / 16000.0
            self.total_audio += dur
            elapsed = time.perf_counter() - decode_started
            self.total_proc += elapsed

            if text and not self._abort.is_set():
                try:
                    meta = {**(meta or {}), "asr_queue_ms": round((decode_started - queued_at) * 1000, 1)}
                    self.on_result(utt, meta, text, elapsed)
                except Exception:
                    import traceback
                    traceback.print_exc()
            elif reason:
                self.drops.append((time.time(), reason, dur))
                if self.on_status:
                    self.on_status(f"Dropped segment ({dur:.1f}s): {reason}")


# Expose ASR provider registry & factory functions for compatibility
try:
    import sys, os
    _backend_dir = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
    if _backend_dir not in sys.path:
        sys.path.insert(0, _backend_dir)
    from asr.providers.indicconformer import IndicConformerProvider
    from asr.providers.sarvam import SarvamStreamingProvider
    from asr.providers.bhashini import BhashiniProvider
    from asr.providers.deepgram import DeepgramProvider
    from asr.providers.sherpa_sensevoice import SherpaSenseVoiceProvider
    from asr.providers.sherpa_zipformer import SherpaZipformerProvider
    from asr.providers.whisper_provider import WhisperProvider
    from asr.providers.funasr_provider import FunASRProvider

    REGISTRY = {
        "indicconformer": IndicConformerProvider,
        "sarvam": SarvamStreamingProvider,
        "bhashini": BhashiniProvider,
        "deepgram": DeepgramProvider,
        "sensevoice": SherpaSenseVoiceProvider,
        "zipformer": SherpaZipformerProvider,
        "whisper": WhisperProvider,
        "funasr": FunASRProvider,
    }

    def get_provider(name=None, cfg=None):
        cfg = cfg or {}
        if not name:
            name = cfg.get("asr", {}).get("backend", "whisper")
        cls = REGISTRY.get(name.lower(), IndicConformerProvider)
        return cls(cfg)

    def list_providers():
        return [cls.get_capabilities() for cls in REGISTRY.values()]

    def get_languages(provider_name=None):
        if provider_name and provider_name.lower() in REGISTRY:
            return REGISTRY[provider_name.lower()].supported_languages
        return IndicConformerProvider.supported_languages
except Exception:
    pass
