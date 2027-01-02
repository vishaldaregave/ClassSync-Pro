# -*- coding: utf-8 -*-
"""Local subtitle translation adapter for the currently validated language set."""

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
from translation.languages import (
    LANGUAGES,
    MIXED_SOURCE,
    TranslationLanguageError,
    language_name,
    validate_translation_pair,
)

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
        translation_cfg = self.cfg.get("translation") or {}
        timeout = max(1, min(120, int(translation_cfg.get("timeout_s", 20))))
        self.llm.timeout = min(self.llm.timeout, timeout)

    def is_supported(self, lang_code: str) -> bool:
        return lang_code in {code for code, item in LANGUAGES.items()
                             if item.get("validated") is True}

    @property
    def local_ready(self) -> bool:
        return self.llm.provider == "ollama" and self.llm.is_local and self.llm.ready

    def translate_text(
        self,
        text: str,
        source_lang: str = "en",
        target_lang: str = "hi",
    ) -> str:
        """Translate a finalized subtitle locally without treating unchanged source as success."""
        validate_translation_pair(source_lang, target_lang)
        if not text or not text.strip():
            return ""

        if source_lang == target_lang:
            raise AlreadyInTargetLanguage("Caption already matches the selected target language")
        if self.llm.provider != "ollama" or not self.llm.is_local:
            raise PermissionError("Subtitle translation requires loopback Ollama")
        if not self.llm.ready:
            raise PermissionError(self.llm.unavailable_reason)

        src_name = language_name(source_lang)
        tgt_name = language_name(target_lang)
        sys_prompt = (
            "You are a faithful classroom subtitle translator. Return one strict JSON object with "
            'exactly the fields {"status":"translated"|"already_target","text":"..."}. '
            f"The requested target is {tgt_name}. The source hint is {src_name}; for the mixed "
            "source hint, detect English, Hindi, and Marathi independently within the caption. "
            "Even with a single-language source hint, preserve any English/Hindi/Marathi code-switches. "
            "Translate all meaningful speech into the target language, but preserve technical terms, "
            "acronyms, proper names, equations, variables, units, and numbers. Preserve negation and "
            "all factual relationships exactly. Do not add explanations or content. If all speech is "
            "already in the target language, return status already_target and the exact original text."
        )
        payload = json.dumps(
            {"source_hint": source_lang, "target": target_lang, "text": text},
            ensure_ascii=False,
        )
        res = self.llm.chat(
            sys_prompt, payload, retries=0, temperature=0, json_object=True,
            max_tokens=max(128, min(1024, len(text) * 3)),
        )
        if not isinstance(res, dict) or not isinstance(res.get("text"), str):
            raise ValueError("The translation model did not return the required response")
        if res.get("status") == "already_target" and res["text"] == text:
            raise AlreadyInTargetLanguage("Caption is already in the selected target language")
        translated = res["text"].strip()
        if res.get("status") != "translated" or not translated or translated == text.strip():
            raise ValueError("The translation model did not produce a distinct translation")
        return translated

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

        res = self.llm.chat(sys_prompt, json.dumps(summary_data, ensure_ascii=False), retries=1)
        if not isinstance(res, dict) or res.keys() != summary_data.keys():
            raise ValueError("The translation model did not return the expected summary fields")
        return res


class AlreadyInTargetLanguage(ValueError):
    """The caption is already in the requested target language; no translation is needed."""
