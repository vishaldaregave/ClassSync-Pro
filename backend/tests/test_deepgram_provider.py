import asyncio
import json
import os
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs

import aiohttp

from backend.asr.providers.deepgram import Connection, DeepgramProvider


def configured_provider(**asr_options):
    config = {
        "asr": {
            "_deepgram_authorized": True,
            "deepgram": {
                "enabled": True,
                "endpoint": "wss://api.in.deepgram.com/v1/listen",
                **asr_options,
            },
            "_deepgram_keyterms": ["virtual memory", "Semaphore", "semaphore"],
        },
        "privacy": {"data_residency_region": "in", "allow_cross_border": False},
    }
    return DeepgramProvider(config)


def test_deepgram_uses_server_environment_credentials_only():
    with patch.dict(os.environ, {"DEEPGRAM_API_KEY": "test-only-key"}):
        provider = configured_provider(api_key="must-not-be-used")
        assert provider.api_key == "test-only-key"
        assert provider.unavailable() == ""


def test_deepgram_requires_explicit_authorization_and_server_enablement():
    with patch.dict(os.environ, {"DEEPGRAM_API_KEY": "test-only-key"}):
        config = {"asr": {"deepgram": {"enabled": False}}, "privacy": {}}
        assert "not authorized" in DeepgramProvider(config).unavailable()
        config["asr"]["_deepgram_authorized"] = True
        assert "disabled" in DeepgramProvider(config).unavailable()


def test_multilingual_query_uses_nova3_hints_and_deduplicated_keyterms():
    with patch.dict(os.environ, {"DEEPGRAM_API_KEY": "test-only-key"}):
        query = parse_qs(configured_provider().query("classroom"))

    assert query["model"] == ["nova-3"]
    assert query["language"] == ["multi"]
    assert query["language_hint"] == ["en", "hi", "mr"]
    assert query["diarize_model"] == ["latest"]
    assert query["mip_opt_out"] == ["true"]
    assert query["keyterm"] == ["virtual memory", "Semaphore"]
    assert query["endpointing"] == ["450"]


class FakeSocket:
    def __init__(self, events):
        self.events = iter(events)

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            event = next(self.events)
        except StopIteration:
            raise StopAsyncIteration
        return SimpleNamespace(type=aiohttp.WSMsgType.TEXT, data=json.dumps(event))


def test_receive_keeps_final_and_interim_result_events():
    provider = configured_provider()
    stream = Connection("classroom")
    socket = FakeSocket([
        {"type": "Results", "is_final": False, "channel": {"alternatives": [{"transcript": "draft"}]}},
        {"type": "Results", "is_final": True, "channel": {"alternatives": [{"transcript": "final"}]}},
        {"type": "UtteranceEnd"},
    ])

    asyncio.run(provider._receive(socket, stream))

    events = list(stream.events.queue)
    assert [event["type"] for event in events] == ["Results", "Results", "UtteranceEnd"]
    assert provider._texts(events, False) == ["draft"]
    assert provider._texts(events, True) == ["final"]


def test_final_results_preserve_words_language_and_speaker_labels():
    metadata = DeepgramProvider.result_metadata([{
        "type": "Results",
        "is_final": True,
        "channel": {
            "alternatives": [{
                "transcript": "Virtual memory",
                "language": "en",
                "words": [
                    {"word": "Virtual", "start": 1.2, "end": 1.6, "confidence": 0.98, "speaker": 0},
                    {"word": "memory", "start": 1.7, "end": 2.0, "confidence": 0.95, "speaker": 0},
                ],
            }],
        },
    }])

    assert metadata == {
        "asr_provider": "deepgram",
        "asr_language": ["en"],
        "asr_words": [
            {"word": "Virtual", "start": 1.2, "end": 1.6, "confidence": 0.98, "speaker": 0},
            {"word": "memory", "start": 1.7, "end": 2.0, "confidence": 0.95, "speaker": 0},
        ],
        "asr_speakers": [0],
    }


def test_duplicate_final_results_at_same_audio_offset_are_dropped():
    provider = configured_provider()
    stream = Connection("classroom")
    final = {
        "type": "Results",
        "is_final": True,
        "start": 2.0,
        "duration": 1.25,
        "channel": {"alternatives": [{"transcript": "Same sentence."}]},
    }

    unique = provider._unique_events(stream, [final, dict(final)])
    later = provider._unique_events(stream, [{**final, "start": 5.0}])

    assert len(unique) == 1
    assert len(later) == 1


def test_audio_validation_and_configured_usage_cap():
    with patch.dict(os.environ, {"DEEPGRAM_API_KEY": "test-only-key"}):
        provider = configured_provider(max_audio_seconds=1)
    provider.sessions["test"] = Connection("classroom")

    try:
        provider.enqueue_audio("test", b"\x00")
        assert False, "odd byte counts must be rejected"
    except ValueError as error:
        assert "PCM16" in str(error)

    provider.enqueue_audio("test", b"\x00\x00" * 16000)
    provider.enqueue_audio("test", b"\x00\x00")
    assert provider.status("test")["error"] == "Deepgram audio usage limit reached."
    assert provider.sessions["test"].abort.is_set()
