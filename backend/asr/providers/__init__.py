# -*- coding: utf-8 -*-
"""ASR providers registry and package exports."""

from .base import BaseASRProvider, VADChunkedProvider
from .indicconformer import IndicConformerProvider
from .sarvam import SarvamStreamingProvider
from .bhashini import BhashiniProvider
from .deepgram import DeepgramProvider
from .sherpa_sensevoice import SherpaSenseVoiceProvider
from .sherpa_zipformer import SherpaZipformerProvider
from .whisper_provider import WhisperProvider
from .funasr_provider import FunASRProvider

__all__ = [
    "BaseASRProvider",
    "VADChunkedProvider",
    "IndicConformerProvider",
    "SarvamStreamingProvider",
    "BhashiniProvider",
    "DeepgramProvider",
    "SherpaSenseVoiceProvider",
    "SherpaZipformerProvider",
    "WhisperProvider",
    "FunASRProvider",
]
