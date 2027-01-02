import json
from pathlib import Path

import pytest

from backend.asr.languages import (
    FOLLOW_TRANSLATION_SOURCE,
    canonical_asr_language,
    provider_language,
    provider_language_options,
    resolve_asr_language,
)
from backend.asr.providers.whisper_provider import WhisperProvider


ROOT = Path(__file__).resolve().parents[2]


def test_canonical_language_profiles_map_to_provider_codes():
    assert provider_language("en-IN", "deepgram")["language"] == "en-IN"
    assert provider_language("en-IN", "whisper")["language"] == "en"
    assert provider_language("hi", "deepgram")["language"] == "hi"
    assert provider_language("hi", "whisper")["language"] == "hi"
    assert provider_language("mr", "deepgram")["language"] == "mr"
    assert provider_language("mr", "whisper")["language"] == "mr"
    assert provider_language("mixed", "deepgram") == {
        "language": "multi",
        "languageHints": ["en", "hi", "mr"],
    }
    assert provider_language("mixed", "whisper") == {
        "language": "mixed",
        "detectionLanguages": ["en", "hi", "mr"],
    }


def test_follow_source_and_legacy_language_preferences_resolve_explicitly():
    assert canonical_asr_language("classroom") == "mixed"
    assert canonical_asr_language("en") == "en-IN"
    assert resolve_asr_language("", "hi", "en-IN") == "hi"
    assert resolve_asr_language(FOLLOW_TRANSLATION_SOURCE, "hi-Latn", "en-IN") == "mixed"
    assert resolve_asr_language("", None, "classroom") == "mixed"
    assert resolve_asr_language("mr", "zh", "en-IN") == "mr"


def test_unsupported_languages_and_unresolved_follow_mode_are_rejected():
    with pytest.raises(ValueError, match="Unsupported ASR spoken language"):
        canonical_asr_language("zh")
    with pytest.raises(ValueError, match="cannot follow translation source"):
        resolve_asr_language("", "zh", "en-IN")
    with pytest.raises(ValueError, match="Resolve"):
        provider_language(FOLLOW_TRANSLATION_SOURCE, "deepgram")


def test_desktop_and_mobile_consume_the_same_language_catalog():
    catalog = json.loads((ROOT / "shared" / "asr_languages.json").read_text(encoding="utf-8"))
    assert [option["id"] for option in catalog["selectionOptions"]] == [
        "follow_translation_source", "en-IN", "hi", "mr", "mixed",
    ]
    clients = (
        ROOT / "frontend" / "src" / "pages" / "home" / "components" / "RecordingControls.tsx",
        ROOT / "mobile" / "src" / "pages" / "record" / "page.tsx",
    )

    for client in clients:
        source = client.read_text(encoding="utf-8")
        assert "shared/asr_languages.json" in source
        assert "selectionOptions.map" in source
        assert "defaultSelection" in source


def test_provider_language_capabilities_use_the_canonical_profiles():
    expected = ["en-IN", "hi", "mr", "mixed"]
    assert [option["code"] for option in provider_language_options("deepgram")] == expected
    assert [option["code"] for option in provider_language_options("whisper")] == expected


def test_whisper_stream_start_rejects_an_unsupported_catalog_language():
    provider = WhisperProvider()
    with pytest.raises(ValueError, match="Unsupported ASR spoken language"):
        provider.stream_start("unsupported", "zh")
