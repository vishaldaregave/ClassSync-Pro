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
from asr.languages import provider_language

_WHISPER_CACHE = {}
_WHISPER_INFER_LOCKS = {}
_WHISPER_CACHE_LOCK = threading.Lock()
_CUDA_DLL_DIRS = {}
_LOG = logging.getLogger(__name__)
CLASSROOM_LANGUAGES = frozenset(provider_language("mixed", "whisper")["detectionLanguages"])
_DEVANAGARI = re.compile(r"[\u0900-\u097f]")


def _has_phrase_loop(text):
    words = [word.strip(".,!?;:।॥").casefold() for word in text.split()]
    for start in range(len(words) - 5):
        for width in range(2, min(24, (len(words) - start) // 2) + 1):
            phrase = words[start:start + width]
            prefix_size = width if width < 6 else (width + 1) // 2
            repeated = phrase + phrase[:prefix_size]
            if words[start + width:start + width + len(repeated)] == repeated:
                return True
    return False


def configure_cuda_libraries():
    """Register optional locally provisioned Windows CUDA libraries once."""
    if os.name != "nt":
        return
    root = os.path.join(HERE, "models", "tools", "cuda12", "nvidia")
    directories = [os.path.join(root, package, "bin") for package in ("cublas", "cudnn", "cuda_runtime")]
    override = os.environ.get("ASR_CUDA_DLL_DIRS", "")
    for path in [*directories, *filter(None, override.split(os.pathsep))]:
        path = os.path.abspath(path)
        if os.path.isdir(path) and path not in _CUDA_DLL_DIRS:
            _CUDA_DLL_DIRS[path] = os.add_dll_directory(path)
            os.environ["PATH"] = path + os.pathsep + os.environ.get("PATH", "")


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
    if primary not in WHISPER_LANGUAGES:
        raise ValueError(f"Whisper does not support language code {lang_code!r}.")
    return primary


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

    def __init__(self, cfg):
        super().__init__(cfg)
        self._decode_lock = threading.Lock()
        self.device_warning = None

    def load(self):
        return self._load()

    def _load(self, force_cpu=False):
        wcfg = self.cfg.get("whisper") or {}
        requested = "cpu" if force_cpu else self.cfg.get("device", wcfg.get("device", "auto"))
        if requested not in {"auto", "cpu", "cuda"}:
            raise ValueError("Whisper device must be auto, cpu, or cuda")
        cuda_mode = self.cfg.get("cuda_compute_type", "int8_float16")
        if cuda_mode not in {"int8_float16", "float16"}:
            raise ValueError("Whisper CUDA compute type must be int8_float16 or float16")
        if requested != "cpu":
            with _WHISPER_CACHE_LOCK:
                configure_cuda_libraries()
        import ctranslate2
        from faster_whisper import WhisperModel
        model_name = self.cfg.get("model") or wcfg.get("model", "small")
        cpu_compute_type = self.cfg.get("compute_type") or wcfg.get("compute_type", "int8")
        cpu_threads = int(self.cfg.get("cpu_threads") or wcfg.get("cpu_threads", 8))
        local_only = self.cfg.get("local_files_only", True)
        candidates = []
        if not force_cpu:
            self.device_warning = None
        if requested != "cpu":
            try:
                if ctranslate2.get_cuda_device_count() > 0:
                    supported = ctranslate2.get_supported_compute_types("cuda")
                    if cuda_mode in supported:
                        candidates.append(("cuda", cuda_mode))
            except (RuntimeError, OSError) as exc:
                self.device_warning = f"CUDA probe failed: {exc}; using CPU"
        if requested != "cpu" and not candidates and not self.device_warning:
            self.device_warning = f"CUDA {cuda_mode} is unavailable; using CPU"
        candidates.append(("cpu", cpu_compute_type))
        t0 = time.perf_counter()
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
                        self.device_warning = f"CUDA decoding probe failed: {exc}; using CPU"
                        _LOG.warning(self.device_warning)
                        del cached
                        continue
                    _WHISPER_CACHE[key] = cached
                    _WHISPER_INFER_LOCKS[key] = threading.Lock()
                self.model = cached
                self._infer_lock = _WHISPER_INFER_LOCKS[key]
                self._cache_key = key
                self.device = device
                self.compute_type = compute_type
                break
        return time.perf_counter() - t0

    def _recover_cuda(self, error):
        with _WHISPER_CACHE_LOCK:
            if _WHISPER_CACHE.get(self._cache_key) is self.model:
                _WHISPER_CACHE.pop(self._cache_key)
                _WHISPER_INFER_LOCKS.pop(self._cache_key)
            self.model = None
        self.device_warning = f"CUDA decode failed: {error}; switched to CPU"
        _LOG.warning(self.device_warning)
        self._load(force_cpu=True)

    def transcribe(self, audio, with_prompt=True, beam_size=None, preview=False):
        if len(audio) < 1600 or not np.any(audio):
            return ""
        configured_hotwords = (
            self.cfg.get("_whisper_hotwords")
            if "_whisper_hotwords" in self.cfg else self.cfg.get("hotwords")
        )
        if isinstance(configured_hotwords, (list, tuple)):
            configured_hotwords = ", ".join(str(term).strip() for term in configured_hotwords if str(term).strip())
        kw = {
            "hotwords": str(configured_hotwords or "").strip() or None,
            "without_timestamps": True,
            "temperature": 0.0,
            "no_speech_threshold": 0.6,
            "compression_ratio_threshold": 2.4,
        }
        if preview:
            kw["max_new_tokens"] = min(128, int(len(audio) / 16000 * self.cfg.get("max_tokens_per_second", 14)) + 16)
        if with_prompt and self.cfg.get("prompt"):
            kw["initial_prompt"] = self.cfg["prompt"]
        language = self.cfg.get("language", "en")
        mixed = language in ("mixed", "classroom")
        lang = None if language == "auto" or mixed else normalize_whisper_lang(language)
        bs = int(beam_size if beam_size is not None else self.cfg.get("beam_size", 2))
        with self._decode_lock:
            try:
                segs = self._segments(audio, lang, bs, kw)
                error = None
            except RuntimeError as exc:
                error = str(exc)
                if self.device != "cuda" or not any(marker in error.lower() for marker in (
                    "out of memory", "alloc_failed", "cuda failed", "cublas", "cudnn", "cuda error",
                )):
                    raise
            if error is not None:
                self._recover_cuda(error)
                segs = self._segments(audio, lang, bs, kw)
        return " ".join(s.text.strip() for s in segs if s.text and s.text.strip())

    def _segments(self, audio, language, beam_size, options):
        with self._infer_lock:
            mixed = self.cfg.get("language") in ("mixed", "classroom")
            if mixed and self.model.model.is_multilingual:
                _, _, probabilities = self.model.detect_language(audio=audio)
                candidates = [(code, confidence) for code, confidence in probabilities
                              if code in CLASSROOM_LANGUAGES]
                language = max(candidates, key=lambda candidate: candidate[1], default=(None, 0))[0]
            if language in ("hi", "mr"):
                options = dict(options)
                value = options.get("initial_prompt")
                if not mixed and isinstance(value, str) and not _DEVANAGARI.search(value):
                    options.pop("initial_prompt")
            segments, _ = self.model.transcribe(audio, language=language, beam_size=beam_size,
                                                condition_on_previous_text=False, vad_filter=False, **options)
            segments = list(segments)
            if (language in ("hi", "mr") and "max_new_tokens" not in options
                    and any(_has_phrase_loop(segment.text) for segment in segments if segment.text)):
                retry_options = {**options, "no_repeat_ngram_size": 6}
                retry, _ = self.model.transcribe(audio, language=language, beam_size=beam_size,
                                                 condition_on_previous_text=False, vad_filter=False, **retry_options)
                retry = list(retry)
                if (any(segment.text and segment.text.strip() for segment in retry)
                        and not any(_has_phrase_loop(segment.text) for segment in retry if segment.text)):
                    return retry
            return segments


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
