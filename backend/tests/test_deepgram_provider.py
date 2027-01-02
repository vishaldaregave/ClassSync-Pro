import asyncio
import json
import logging
import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs

import aiohttp
import pytest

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
        query = parse_qs(configured_provider().query("mixed"))

    assert query["model"] == ["nova-3"]
    assert query["language"] == ["multi"]
    assert query["language_hint"] == ["en", "hi", "mr"]
    assert query["diarize_model"] == ["latest"]
    assert query["mip_opt_out"] == ["true"]
    assert query["keyterm"] == ["virtual memory", "Semaphore"]
    assert query["endpointing"] == ["100"]


@pytest.mark.parametrize(("language", "expected"), [
    ("en-IN", "en-IN"),
    ("en", "en-IN"),
    ("hi", "hi"),
    ("mr", "mr"),
])
def test_monolingual_query_uses_explicit_language_mapping(language, expected):
    query = parse_qs(configured_provider().query(language))
    assert query["language"] == [expected]
    assert "language_hint" not in query


def test_endpointing_is_profile_configurable_without_changing_global_default():
    provider = configured_provider(endpointing_ms=725, multilingual_endpointing_ms=150)

    assert parse_qs(provider.query("en-IN"))["endpointing"] == ["725"]
    assert parse_qs(provider.query("mixed"))["endpointing"] == ["150"]
    assert parse_qs(configured_provider().query("hi"))["endpointing"] == ["450"]
    assert parse_qs(configured_provider().query("mixed"))["endpointing"] == ["100"]


def test_unsupported_deepgram_language_is_rejected_instead_of_becoming_multilingual():
    with pytest.raises(ValueError, match="Unsupported ASR spoken language"):
        configured_provider().query("zh")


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


class FinalizingSocket:
    def __init__(self, close_code=1000):
        self.outgoing = []
        self.events = asyncio.Queue()
        self.close_code = close_code

    def __aiter__(self):
        return self

    async def __anext__(self):
        event = await self.events.get()
        if event is None:
            raise StopAsyncIteration
        return SimpleNamespace(type=aiohttp.WSMsgType.TEXT, data=json.dumps(event))

    async def send_bytes(self, pcm):
        self.outgoing.append(("audio", pcm))

    async def send_json(self, message):
        self.outgoing.append(("control", message["type"]))
        if message["type"] == "Finalize":
            await self.events.put({
                "type": "Results",
                "is_final": True,
                "speech_final": True,
                "from_finalize": True,
                "start": 0.0,
                "duration": 0.032,
                "channel": {"alternatives": [{"transcript": "private lecture content"}]},
            })
        elif message["type"] == "CloseStream":
            await self.events.put({"type": "Metadata", "duration": 0.032, "channels": 1})
            await self.events.put(None)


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
    assert stream.final_results == 1
    assert stream.final_transcript_chars == 5
    assert stream.nonempty_final_results == 1
    assert stream.consumed_events == 0
    provider.sessions["test"] = stream
    assert len(provider.take_events("test")) == 3
    assert stream.consumed_events == 3


def test_empty_final_is_counted_without_logging_or_inventing_caption_text():
    provider = configured_provider()
    stream = Connection("classroom")
    socket = FakeSocket([{
        "type": "Results",
        "is_final": True,
        "channel": {"alternatives": [{"transcript": ""}]},
    }])

    asyncio.run(provider._receive(socket, stream))

    events = list(stream.events.queue)
    assert provider._texts(events, True) == [""]
    assert stream.final_results == 1
    assert stream.final_transcript_chars == 0
    assert stream.nonempty_final_results == 0
    assert stream.queued_events == 1
    assert stream.dropped_events == 0


def test_finalize_then_close_drains_and_parses_final_results_without_logging_text(caplog):
    provider = configured_provider()
    stream = Connection("classroom")
    stream.state = "connected"
    stream.closing.set()
    pcm = b"\x01\x00" * 512
    stream.audio.put_nowait(pcm)
    stream.submitted = len(pcm)
    stream.submitted_chunks = 1
    socket = FinalizingSocket()

    with caplog.at_level(logging.INFO):
        asyncio.run(provider._exchange(socket, stream))

    events = list(stream.events.queue)
    assert socket.outgoing == [
        ("audio", pcm),
        ("control", "Finalize"),
        ("control", "CloseStream"),
    ]
    assert provider._texts(events, True) == ["private lecture content"]
    assert stream.finalize_requests == 1
    assert stream.finalize_acks == 1
    assert stream.final_results == 1
    assert stream.final_transcript_chars == 23
    assert stream.nonempty_final_results == 1
    assert stream.speech_final_results == 1
    assert stream.metadata_events == 1
    assert stream.queued_events == 1
    assert stream.close_code == 1000
    assert "private lecture content" not in caplog.text
    assert "transcript_chars=23" in caplog.text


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
    same_time_distinct_text = provider._unique_events(Connection("classroom"), [
        final,
        {**final, "channel": {"alternatives": [{"transcript": "A different utterance."}]}},
    ])

    assert len(unique) == 1
    assert len(later) == 1
    assert len(same_time_distinct_text) == 2
    assert stream.duplicate_finals_suppressed == 1


def test_abnormal_websocket_close_is_not_reported_as_clean_finalization():
    provider = configured_provider()
    stream = Connection("classroom")
    stream.state = "connected"
    stream.closing.set()
    stream.audio.put_nowait(b"\x01\x00" * 512)
    socket = FinalizingSocket(close_code=1006)
    provider.sessions["abnormal"] = stream

    async def exchange(_stream, _query):
        await provider._exchange(socket, stream)

    with patch.object(provider, "_connect", new=exchange):
        provider._run(stream, "model=nova-3")

    status = provider.status("abnormal")
    assert status["state"] == "failed"
    assert status["error"] == "Deepgram connection is unavailable."
    assert status["close_code"] == 1006
    assert status["nonempty_final_results"] == 1
    assert status["final_transcript_chars"] == 23
    assert status["metadata_events"] == 1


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


def test_connection_failure_exposes_only_a_sanitized_exception_type():
    provider = configured_provider()
    stream = Connection("classroom")

    with patch.object(
        provider,
        "_connect",
        new=AsyncMock(side_effect=RuntimeError("secret token and response body")),
    ):
        provider._run(stream, "model=nova-3")

    assert stream.error == "Deepgram streaming connection was interrupted (RuntimeError)."
    assert "secret token" not in stream.error


def test_failed_deepgram_connection_is_not_retried():
    class FailingClient:
        calls = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def ws_connect(self, *_args, **_kwargs):
            self.calls += 1
            raise aiohttp.ClientConnectionError("sensitive transport details")

    provider = configured_provider()
    stream = Connection("classroom")
    client = FailingClient()

    with patch("backend.asr.providers.deepgram.aiohttp.ClientSession", return_value=client):
        asyncio.run(provider._connect(stream, "model=nova-3"))

    assert client.calls == 1
    assert stream.error == "Deepgram connection is unavailable."
