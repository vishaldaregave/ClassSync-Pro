# -*- coding: utf-8 -*-
"""Translation adapter supporting English and the 22 Eighth Schedule Indian languages.

Languages:
  Assamese (as), Bengali (bn), Bodo (brx), Dogri (doi), Gujarati (gu),
  Hindi (hi), Kannada (kn), Kashmiri (ks), Konkani (kok), Maithili (mai),
  Malayalam (ml), Manipuri (mni), Marathi (mr), Nepali (ne), Odia (or),
  Punjabi (pa), Sanskrit (sa), Santali (sat), Sindhi (sd), Tamil (ta),
  Telugu (te), Urdu (ur), and English (en).
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, List, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.normpath(os.path.join(HERE, ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from llm.client import LLMClient

SCHEDULED_LANGUAGES: Dict[str, str] = {
    "en": "English",
    "hi": "Hindi",
    "mr": "Marathi",
    "bn": "Bengali",
    "ta": "Tamil",
    "te": "Telugu",
    "gu": "Gujarati",
    "kn": "Kannada",
    "ml": "Malayalam",
    "or": "Odia",
    "pa": "Punjabi",
    "as": "Assamese",
    "ur": "Urdu",
    "sa": "Sanskrit",
    "ne": "Nepali",
    "sd": "Sindhi",
    "kok": "Konkani",
    "ks": "Kashmiri",
    "doi": "Dogri",
    "mai": "Maithili",
    "mni": "Manipuri",
    "sat": "Santali",
    "brx": "Bodo",
}


class TranslationAdapter:
    def __init__(self, cfg: Optional[Dict[str, Any]] = None):
        self.cfg = cfg or {}
        self.llm = LLMClient(cfg)

    def is_supported(self, lang_code: str) -> bool:
        return lang_code.lower() in SCHEDULED_LANGUAGES

    def translate_text(
        self,
        text: str,
        source_lang: str = "en",
        target_lang: str = "hi",
    ) -> str:
        """Translate text between English and Indian scheduled languages on demand."""
        if not text or not text.strip():
            return ""

        src_name = SCHEDULED_LANGUAGES.get(source_lang.lower(), source_lang)
        tgt_name = SCHEDULED_LANGUAGES.get(target_lang.lower(), target_lang)

        if source_lang.lower() == target_lang.lower():
            return text

        sys_prompt = (
            f"You are a professional academic translator specializing in Indian languages. "
            f"Translate the following lecture transcript text from {src_name} to {tgt_name}. "
            f"Retain mathematical formulas, LaTeX symbols, and technical variables unchanged. "
            f"Output ONLY the translated text without commentary."
        )

        try:
            res = self.llm.chat(sys_prompt, text, retries=1)
            return str(res).strip() if res else text
        except Exception as e:
            print(f"[translation] Fallback due to LLM error: {e}")
            return f"[{tgt_name}] {text}"

    def translate_summary(
        self,
        summary_data: Dict[str, Any],
        target_lang: str = "hi",
    ) -> Dict[str, Any]:
        """Translate structured summary JSON fields on demand."""
        if not summary_data:
            return {}

        tgt_name = SCHEDULED_LANGUAGES.get(target_lang.lower(), target_lang)
        sys_prompt = (
            f"Translate the text values in this structured academic summary JSON into {tgt_name}. "
            f"Keep all JSON keys intact (summary, glossary, action_items, revision_questions, key_points). "
            f"Keep LaTeX formulas unchanged. Output valid strict JSON only."
        )

        try:
            res = self.llm.chat(sys_prompt, json.dumps(summary_data, ensure_ascii=False), retries=1)
            if isinstance(res, dict):
                return res
        except Exception as e:
            print(f"[translation] Summary translation note: {e}")

        # Fallback shallow translation
        out = dict(summary_data)
        if "summary" in out and isinstance(out["summary"], str):
            out["summary"] = self.translate_text(out["summary"], "en", target_lang)
        return out
