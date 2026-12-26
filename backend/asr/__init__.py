# -*- coding: utf-8 -*-
"""ASR adapter layer for eeclass.

Manages modular speech recognition providers (local IndicConformer, Sarvam,
Bhashini, Deepgram, Sherpa, Whisper, FunASR), common streaming interface,
and dynamic language capabilities.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Type

from .providers.base import BaseASRProvider, VADChunkedProvider
from .providers.indicconformer import IndicConformerProvider
from .providers.sarvam import SarvamStreamingProvider
from .providers.bhashini import BhashiniProvider
from .providers.deepgram import DeepgramProvider
from .providers.sherpa_sensevoice import SherpaSenseVoiceProvider
from .providers.sherpa_zipformer import SherpaZipformerProvider
from .providers.whisper_provider import WhisperProvider
from .providers.funasr_provider import FunASRProvider

try:
    from service.asr_worker import ASRWorker
except Exception:
    try:
        from asr_worker import ASRWorker  # type: ignore
    except Exception:
        ASRWorker = None

REGISTRY: Dict[str, Type[BaseASRProvider]] = {
    "indicconformer": IndicConformerProvider,
    "sarvam": SarvamStreamingProvider,
    "bhashini": BhashiniProvider,
    "deepgram": DeepgramProvider,
    "sensevoice": SherpaSenseVoiceProvider,
    "zipformer": SherpaZipformerProvider,
    "whisper": WhisperProvider,
    "funasr": FunASRProvider,
}


def get_provider(name: Optional[str] = None, cfg: Optional[Dict[str, Any]] = None) -> BaseASRProvider:
    """Instantiate an ASR provider by name (or from cfg['asr']['backend'])."""
    cfg = cfg or {}
    if not name:
        name = cfg.get("asr", {}).get("backend", "whisper")
    cls = REGISTRY.get(name.lower())
    if not cls:
        print(f"[asr] Unknown provider '{name}', falling back to 'whisper'")
        cls = WhisperProvider
    return cls(cfg)


def list_providers() -> List[Dict[str, Any]]:
    """Return capability definitions of all registered providers."""
    return [cls.get_capabilities() for cls in REGISTRY.values()]


def get_languages(provider_name: Optional[str] = None) -> List[Dict[str, str]]:
    """Return supported language dictionaries for a given provider (or all supported languages)."""
    if provider_name and provider_name in REGISTRY:
        return REGISTRY[provider_name].supported_languages

    langs: Dict[str, str] = {}
    for prov in REGISTRY.values():
        for item in prov.supported_languages:
            langs[item["code"]] = item["name"]
    return [{"code": k, "name": v} for k, v in sorted(langs.items())]
