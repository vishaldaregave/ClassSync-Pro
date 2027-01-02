"""Canonical spoken-language profiles shared with desktop and mobile clients."""

from __future__ import annotations

import json
from pathlib import Path


_CATALOG_PATH = Path(__file__).resolve().parents[2] / "shared" / "asr_languages.json"
with _CATALOG_PATH.open(encoding="utf-8") as _catalog_file:
    LANGUAGE_CATALOG = json.load(_catalog_file)

FOLLOW_TRANSLATION_SOURCE = LANGUAGE_CATALOG["followTranslationSource"]
DEFAULT_ASR_LANGUAGE = LANGUAGE_CATALOG["defaultProfile"]
_PROFILES = {item["id"]: item for item in LANGUAGE_CATALOG["profiles"]}
_PROFILE_IDS = {code.casefold(): code for code in _PROFILES}
_LEGACY_ALIASES = {
    alias.casefold(): canonical
    for alias, canonical in LANGUAGE_CATALOG["legacyAliases"].items()
}
_SOURCE_ALIASES = {
    source.casefold(): canonical
    for source, canonical in LANGUAGE_CATALOG["sourceAliases"].items()
}


def canonical_asr_language(value):
    """Resolve a canonical identifier or an explicitly supported legacy alias."""
    if value is None or not str(value).strip():
        return FOLLOW_TRANSLATION_SOURCE
    value = str(value).strip()
    folded = value.casefold()
    if folded == FOLLOW_TRANSLATION_SOURCE.casefold():
        return FOLLOW_TRANSLATION_SOURCE
    canonical = _PROFILE_IDS.get(folded) or _LEGACY_ALIASES.get(folded)
    if canonical is not None:
        return canonical
    choices = ", ".join(f"{item['label']} ({item['id']})" for item in LANGUAGE_CATALOG["profiles"])
    raise ValueError(f"Unsupported ASR spoken language {value!r}. Choose one of: {choices}.")


def resolve_asr_language(selection, translation_source=None, default_language=DEFAULT_ASR_LANGUAGE):
    """Resolve the UI's follow-source choice to a supported ASR profile."""
    selected = canonical_asr_language(selection)
    if selected != FOLLOW_TRANSLATION_SOURCE:
        return selected

    source = str(translation_source or "").strip()
    if not source:
        selected = canonical_asr_language(default_language)
        if selected == FOLLOW_TRANSLATION_SOURCE:
            raise ValueError("Follow translation source has no configured spoken-language default.")
        return selected

    folded = source.casefold()
    mapped = _SOURCE_ALIASES.get(folded)
    if mapped is None:
        choices = ", ".join(f"{item['label']} ({item['id']})" for item in LANGUAGE_CATALOG["profiles"])
        raise ValueError(
            f"ASR cannot follow translation source {source!r}; choose an explicit supported spoken language "
            f"or one of: {choices}."
        )
    return mapped


def provider_language(language, provider):
    """Return a profile's explicit provider mapping; never substitute an unknown language."""
    canonical = canonical_asr_language(language)
    if canonical == FOLLOW_TRANSLATION_SOURCE:
        raise ValueError("Resolve 'follow translation source' before starting an ASR provider.")
    try:
        return _PROFILES[canonical]["providers"][provider]
    except KeyError as exc:
        raise ValueError(f"ASR provider {provider!r} has no mapping for language {canonical!r}.") from exc


def provider_language_options(provider):
    """Return supported canonical language options in catalog order."""
    return [
        {"code": profile["id"], "name": profile["label"]}
        for profile in LANGUAGE_CATALOG["profiles"]
        if provider in profile["providers"]
    ]
