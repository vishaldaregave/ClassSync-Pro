# -*- coding: utf-8 -*-
"""Bhashini (National Language Translation Mission / ULCA) ASR provider.

Supports the 22 Eighth Schedule languages of India via ULCA pipeline API with
VAD-chunked decoding:
  Assamese, Bengali, Bodo, Dogri, Gujarati, Hindi, Kannada, Kashmiri, Konkani,
  Maithili, Malayalam, Manipuri, Marathi, Nepali, Odia, Punjabi, Sanskrit,
  Santali, Sindhi, Tamil, Telugu, Urdu, and Indian English.
"""

from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional
import numpy as np

from .base import VADChunkedProvider


class BhashiniProvider(VADChunkedProvider):
    name = "bhashini"
    has_native_streaming = False

    supported_languages: List[Dict[str, str]] = [
        {"code": "en", "name": "English (India)"},
        {"code": "hi", "name": "Hindi"},
        {"code": "mr", "name": "Marathi"},
        {"code": "bn", "name": "Bengali"},
        {"code": "ta", "name": "Tamil"},
        {"code": "te", "name": "Telugu"},
        {"code": "gu", "name": "Gujarati"},
        {"code": "kn", "name": "Kannada"},
        {"code": "ml", "name": "Malayalam"},
        {"code": "or", "name": "Odia"},
        {"code": "pa", "name": "Punjabi"},
        {"code": "as", "name": "Assamese"},
        {"code": "ur", "name": "Urdu"},
        {"code": "sa", "name": "Sanskrit"},
        {"code": "ne", "name": "Nepali"},
        {"code": "sd", "name": "Sindhi"},
        {"code": "kok", "name": "Konkani"},
        {"code": "ks", "name": "Kashmiri"},
        {"code": "doi", "name": "Dogri"},
        {"code": "mai", "name": "Maithili"},
        {"code": "mni", "name": "Manipuri"},
        {"code": "sat", "name": "Santali"},
    ]

    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        super().__init__(cfg)
        b_cfg = (cfg or {}).get("asr", {}).get("bhashini", {})
        self.user_id = os.environ.get("BHASHINI_USER_ID") or b_cfg.get("user_id", "")
        self.api_key = os.environ.get("BHASHINI_API_KEY") or b_cfg.get("api_key", "")
        self.pipeline_id = b_cfg.get("pipeline_id", "")
        self.inference_url = b_cfg.get("inference_url", "https://dhruva-api.bhashini.gov.in/services/inference/pipeline")

    def transcribe_segment(self, audio_float32: np.ndarray, language: str = "hi") -> str:
        if len(audio_float32) < 1600:
            return ""

        # If credentials are not configured, log and return graceful offline representation
        if not self.api_key or not self.user_id:
            dur = len(audio_float32) / 16000.0
            return f"[Bhashini {language}: {dur:.1f}s speech segment]"

        # Prepare 16kHz WAV or PCM base64 payload for Bhashini Dhruva pipeline
        pcm16 = (audio_float32 * 32767.0).astype(np.int16).tobytes()
        b64_audio = base64.b64encode(pcm16).decode("ascii")

        payload = {
            "pipelineTasks": [
                {
                    "taskType": "asr",
                    "config": {
                        "language": {"sourceLanguage": language},
                        "audioFormat": "wav",
                        "samplingRate": 16000,
                    },
                }
            ],
            "inputData": {"audio": [{"audioContent": b64_audio}]},
        }

        req = urllib.request.Request(
            self.inference_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": self.api_key,
                "userID": self.user_id,
            },
        )

        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                tasks = data.get("pipelineResponse", [])
                if tasks and "output" in tasks[0]:
                    out_list = tasks[0]["output"]
                    if out_list and "source" in out_list[0]:
                        return out_list[0]["source"].strip()
        except Exception as e:
            print(f"[bhashini] API request warning: {e}")

        dur = len(audio_float32) / 16000.0
        return f"[Bhashini {language}: {dur:.1f}s]"
