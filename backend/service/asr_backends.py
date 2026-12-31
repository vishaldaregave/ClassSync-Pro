# -*- coding: utf-8 -*-
"""Speech recognition backend dispatch.

Provides offline and segment transcription backends including Indian language
models (IndicConformer, Sarvam, Bhashini, Deepgram) and local engines
(sherpa-onnx, whisper, funasr, zipformer).
"""
import os
import re
import sys
import threading
import time
import logging
import subprocess
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_ROOT = os.path.normpath(os.path.join(HERE, ".."))
if BACKEND_ROOT not in sys.path:
    sys.path.insert(0, BACKEND_ROOT)

_WHISPER_CACHE = {}
_WHISPER_INFER_LOCKS = {}
_WHISPER_CACHE_LOCK = threading.Lock()
_LOG = logging.getLogger(__name__)


def cuda_driver_available():
    try:
        return subprocess.run(["nvidia-smi", "-L"], check=False, timeout=2,
                              capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def _p(path):
    """Resolve config relative paths against this file's directory."""
    return path if os.path.isabs(path) else os.path.normpath(os.path.join(HERE, path))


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


class Backend:
    name = "base"
    supports_prompt = False

    def __init__(self, cfg):
        self.cfg = cfg

    def load(self):
        raise NotImplementedError

    def transcribe(self, audio, with_prompt=True):
        raise NotImplementedError


# --------------------------------------------------------------- ASR Adapter Wrapper
class ProviderBackend(Backend):
    """Wraps an ASR adapter provider into the legacy Backend interface."""

    def __init__(self, cfg, provider_name="indicconformer"):
        super().__init__(cfg)
        self.provider_name = provider_name
        self.name = provider_name
        import asr
        self.provider = asr.get_provider(provider_name, {"asr": cfg})

    def load(self):
        if self.provider_name == "indicconformer":
            raise RuntimeError("IndicConformer does not have a verified decoder. Select Faster Whisper instead.")
        return 0.05

    def transcribe(self, audio, with_prompt=True):
        lang = self.cfg.get("language", "en-IN")
        return self.provider.transcribe_segment(audio, language=lang)


# --------------------------------------------------------------- whisper
class WhisperBackend(Backend):
    name = "whisper"
    supports_prompt = True

    def load(self):
        import ctranslate2
        from faster_whisper import WhisperModel
        wcfg = self.cfg.get("whisper") or {}
        model_name = self.cfg.get("model") or wcfg.get("model", "small")
        cpu_compute_type = self.cfg.get("compute_type") or wcfg.get("compute_type", "int8")
        cpu_threads = int(self.cfg.get("cpu_threads") or wcfg.get("cpu_threads", 8))
        local_only = self.cfg.get("local_files_only", True)
        requested = self.cfg.get("device", wcfg.get("device", "auto"))
        if requested not in {"auto", "cpu", "cuda"}:
            raise ValueError("Whisper device must be auto, cpu, or cuda")
        candidates = []
        self.device_warning = None
        if requested != "cpu" and cuda_driver_available():
            try:
                if ctranslate2.get_cuda_device_count() > 0:
                    supported = ctranslate2.get_supported_compute_types("cuda")
                    mode = next((mode for mode in ("int8_float16", "float16") if mode in supported), None)
                    if mode:
                        candidates.append(("cuda", mode))
            except (RuntimeError, OSError) as exc:
                self.device_warning = f"CUDA probe failed ({type(exc).__name__}); using CPU"
        if requested == "cuda" and not candidates and not self.device_warning:
            self.device_warning = "CUDA is unavailable; using CPU"
        candidates.append(("cpu", cpu_compute_type))
        t0 = time.time()
        with _WHISPER_CACHE_LOCK:
            for device, compute_type in candidates:
                key = (model_name, device, compute_type, cpu_threads, local_only)
                cached = _WHISPER_CACHE.get(key)
                if cached is None:
                    try:
                        cached = WhisperModel(model_name, device=device, compute_type=compute_type,
                                              cpu_threads=cpu_threads, local_files_only=local_only)
                        if device == "cuda":
                            segments, _ = cached.transcribe(np.zeros(32000, dtype=np.float32),
                                                            language="en", beam_size=1, max_new_tokens=8)
                            list(segments)
                    except Exception as exc:
                        if device == "cpu":
                            raise RuntimeError("Whisper could not load on the CPU. Run local AI setup and preflight.") from exc
                        self.device_warning = f"CUDA decoding probe failed ({type(exc).__name__}); trying CPU fallback"
                        _LOG.warning(self.device_warning)
                        del cached
                        continue
                    _WHISPER_CACHE[key] = cached
                    _WHISPER_INFER_LOCKS[key] = threading.Lock()
                self.model = cached
                self._infer_lock = _WHISPER_INFER_LOCKS[key]
                self.device = device
                self.compute_type = compute_type
                break
        return time.time() - t0

    def transcribe(self, audio, with_prompt=True, beam_size=None):
        if len(audio) < 1600 or not np.any(audio):
            return ""
        dur = len(audio) / 16000.0
        kw = {
            "hotwords": self.cfg.get("hotwords") or None,
            "max_new_tokens": int(dur * self.cfg.get("max_tokens_per_second", 14)) + 16,
            "without_timestamps": True,
            "temperature": 0.0,
            "no_speech_threshold": 0.6,
            "compression_ratio_threshold": 2.4,
        }
        if with_prompt and self.cfg.get("prompt"):
            kw["initial_prompt"] = self.cfg["prompt"]
        lang = normalize_whisper_lang(self.cfg.get("language", "en"))
        bs = int(beam_size if beam_size is not None else self.cfg.get("beam_size", 2))
        lock = getattr(self, "_infer_lock", None)
        if lock is not None:
            with lock:
                segs, _ = self.model.transcribe(
                    audio, language=lang, beam_size=bs,
                    condition_on_previous_text=False, vad_filter=False, **kw)
                segs = list(segs)
        else:
            segs, _ = self.model.transcribe(
                audio, language=lang, beam_size=bs,
                condition_on_previous_text=False, vad_filter=False, **kw)
            segs = list(segs)
        return " ".join(s.text.strip() for s in segs if s.text and s.text.strip())


# ------------------------------------------------------------ sensevoice
class SenseVoiceBackend(Backend):
    name = "sensevoice"

    def load(self):
        import sherpa_onnx
        c = self.cfg.get("sensevoice") or {}
        d = _p(c.get("model_dir", "models/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"))
        model = os.path.join(d, "model.int8.onnx" if c.get("int8", True) else "model.onnx")
        if not os.path.exists(model):
            raise FileNotFoundError(f"SenseVoice model not found: {model}")
        t0 = time.time()
        self.rec = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=model, tokens=os.path.join(d, "tokens.txt"),
            num_threads=self.cfg.get("cpu_threads", 6),
            use_itn=c.get("use_itn", True),
            language=c.get("language", "en"),
            debug=False)
        return time.time() - t0

    def transcribe(self, audio, with_prompt=True):
        s = self.rec.create_stream()
        s.accept_waveform(16000, audio)
        self.rec.decode_stream(s)
        return re.sub(r"<\|[^|]*\|>", "", s.result.text).strip()


# ------------------------------------------------------------ wenet_ctc
class WenetCtcBackend(Backend):
    name = "wenet_ctc"

    def load(self):
        import sherpa_onnx
        c = self.cfg.get("wenet_ctc") or {}
        d = _p(c.get("model_dir", "models/sherpa-onnx-wenetspeech-wu-u2pp-conformer-ctc-zh-2026-02-03"))
        model = os.path.join(d, "model.onnx")
        if not os.path.exists(model):
            raise FileNotFoundError(f"WeNet-CTC model not found: {model}")
        t0 = time.time()
        self.rec = sherpa_onnx.OfflineRecognizer.from_wenet_ctc(
            model=model, tokens=os.path.join(d, "tokens.txt"),
            num_threads=self.cfg.get("cpu_threads", 6), debug=False)
        return time.time() - t0

    def transcribe(self, audio, with_prompt=True):
        s = self.rec.create_stream()
        s.accept_waveform(16000, audio)
        self.rec.decode_stream(s)
        return (s.result.text or "").strip()


# ---------------------------------------------------------------- funasr
class FunASRBackend(Backend):
    name = "funasr"

    def load(self):
        from funasr import AutoModel
        c = self.cfg.get("funasr") or {}
        t0 = time.time()
        self.model = AutoModel(
            model=c.get("model", "iic/SenseVoiceSmall"),
            device="cpu", disable_update=True, disable_pbar=True, disable_log=True)
        self.kw = {"language": c.get("language", "en"), "use_itn": c.get("use_itn", True),
                   "batch_size_s": 60}
        return time.time() - t0

    def transcribe(self, audio, with_prompt=True):
        res = self.model.generate(input=audio, cache={}, **self.kw)
        if not res:
            return ""
        txt = res[0].get("text", "")
        return re.sub(r"<\|[^|]*\|>", "", txt).strip()


# ------------------------------------------------------------- zipformer
class ZipformerBackend(Backend):
    name = "zipformer"

    def load(self):
        import sherpa_onnx
        c = self.cfg.get("zipformer") or {}
        d = _p(c.get("model_dir", "models/sherpa-onnx-streaming-zipformer-bilingual-zh-en-2023-02-20"))
        sfx = ".int8.onnx" if c.get("int8", True) else ".onnx"
        t0 = time.time()
        self.rec = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=os.path.join(d, "tokens.txt"),
            encoder=os.path.join(d, "encoder-epoch-99-avg-1" + sfx),
            decoder=os.path.join(d, "decoder-epoch-99-avg-1.onnx"),
            joiner=os.path.join(d, "joiner-epoch-99-avg-1" + sfx),
            num_threads=self.cfg.get("cpu_threads", 6),
            sample_rate=16000, feature_dim=80, decoding_method="greedy_search")
        self.punct = make_punct(self.cfg)
        return time.time() - t0

    def transcribe(self, audio, with_prompt=True):
        s = self.rec.create_stream()
        s.accept_waveform(16000, audio)
        s.accept_waveform(16000, __import__("numpy").zeros(int(0.4 * 16000), dtype="float32"))
        s.input_finished()
        while self.rec.is_ready(s):
            self.rec.decode_stream(s)
        txt = self.rec.get_result(s).strip()
        return self.punct(txt) if self.punct else txt


def make_punct(asr_cfg):
    c = (asr_cfg.get("zipformer") or {})
    d = _p(c.get("punct_dir", "models/sherpa-onnx-punct-ct-transformer-zh-en-vocab272727-2024-04-12"))
    model = os.path.join(d, "model.onnx")
    if not os.path.exists(model):
        return None
    try:
        import sherpa_onnx
        p = sherpa_onnx.OfflinePunctuation(
            sherpa_onnx.OfflinePunctuationConfig(
                model=sherpa_onnx.OfflinePunctuationModelConfig(ct_transformer=model, num_threads=2)))
        return lambda t: p.add_punctuation(t) if t else t
    except Exception:
        return None


BACKENDS = {
    "indicconformer": lambda cfg: ProviderBackend(cfg, "indicconformer"),
    "sarvam": lambda cfg: ProviderBackend(cfg, "sarvam"),
    "bhashini": lambda cfg: ProviderBackend(cfg, "bhashini"),
    "deepgram": lambda cfg: ProviderBackend(cfg, "deepgram"),
    "whisper": WhisperBackend,
    "sensevoice": SenseVoiceBackend,
    "wenet_ctc": WenetCtcBackend,
    "funasr": FunASRBackend,
    "zipformer": ZipformerBackend,
}


def make_backend(cfg):
    a = cfg["asr"] if "asr" in cfg else cfg
    name = (a.get("backend") or "whisper").lower()
    if name not in BACKENDS:
        # Check if registered in asr.REGISTRY
        import asr
        if name in asr.REGISTRY:
            return ProviderBackend(a, name)
        raise ValueError(f"Unknown recognition backend {name!r}, available: {', '.join(BACKENDS)}")
    factory = BACKENDS[name]
    return factory(a)
