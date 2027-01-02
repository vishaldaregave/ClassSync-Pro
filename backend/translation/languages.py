"""Canonical subtitle-translation language catalog shared with both clients."""

from __future__ import annotations

import json
import os

_CATALOG_PATH = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "shared", "translation_languages.json")
)
with open(_CATALOG_PATH, encoding="utf-8") as _catalog_file:
    CATALOG = json.load(_catalog_file)

LANGUAGES = {item["code"]: item for item in CATALOG["languages"]}
VALIDATED_LANGUAGES = {
    code for code, item in LANGUAGES.items() if item.get("validated") is True
}
MIXED_SOURCE = CATALOG["mixedSource"]["code"]
SOURCE_LANGUAGES = VALIDATED_LANGUAGES | {MIXED_SOURCE}


class TranslationLanguageError(ValueError):
    """Raised when a requested translation language is not in the validated catalog."""


def validate_translation_pair(source_lang: str, target_lang: str) -> tuple[str, str]:
    if not isinstance(source_lang, str) or source_lang not in SOURCE_LANGUAGES:
        raise TranslationLanguageError(f"Unsupported translation source language: {source_lang!r}")
    if not isinstance(target_lang, str) or target_lang not in VALIDATED_LANGUAGES:
        raise TranslationLanguageError(f"Unsupported translation target language: {target_lang!r}")
    return source_lang, target_lang


def language_name(code: str) -> str:
    if code == MIXED_SOURCE:
        return CATALOG["mixedSource"]["label"]
    item = LANGUAGES.get(code)
    if not item or item.get("validated") is not True:
        raise TranslationLanguageError(f"Unsupported translation language: {code!r}")
    return item["label"]
