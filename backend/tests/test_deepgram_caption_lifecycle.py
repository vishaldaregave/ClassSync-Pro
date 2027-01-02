import asyncio
import json
from argparse import Namespace
from types import SimpleNamespace

import aiohttp
import numpy as np
import pytest

from backend.service import server as _service_server
import asr
from eval.replay_captions import replay


class MockDeepgramSocket:
    def __init__(self, close_code, final_events):
        self.close_code = close_code
        self.final_events = final_events
        self.events = asyncio.Queue()
        self.audio_chunks = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        event = await self.events.get()
        if event is None:
            raise StopAsyncIteration
        return SimpleNamespace(type=aiohttp.WSMsgType.TEXT, data=json.dumps(event))

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def send_bytes(self, _pcm):
        self.audio_chunks += 1
        if self.audio_chunks <= 2:
            await self.events.put({
                "type": "Results",
                "is_final": False,
                "channel": {"alternatives": [{"transcript": "interim only"}]},
            })

    async def send_json(self, message):
        if message["type"] == "Finalize":
            for event in self.final_events:
                await self.events.put(event)
        elif message["type"] == "CloseStream":
            await self.events.put({
                "type": "Metadata",
                "duration": 1.024,
                "channels": 1,
            })
            await self.events.put(None)


def replay_args(reference):
    return Namespace(
        device="cpu",
        cuda_compute_type="int8_float16",
        backend="deepgram",
        beam_size=2,
        vad_threshold=None,
        vad_exit_threshold=None,
        vad_min_speech_ms=None,
        vad_min_silence_ms=None,
        vad_max_utterance_ms=None,
        terms=None,
        model="small",
        source="en",
        recognition_language="en",
        preview_mode="off",
        repeats=1,
        gap=1.0,
        reference=reference,
        require_cuda=False,
        ollama_probe=False,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("close_code, expected_state", [(1000, "closed"), (1006, "failed")])
async def test_protocol_results_reach_shared_caption_persistence_and_websocket(
    monkeypatch, tmp_path, close_code, expected_state
):
    reference = tmp_path / "reference.txt"
    reference.write_text("Verified final caption.", encoding="utf-8")
    final_events = [
        {
            "type": "Results",
            "is_final": True,
            "speech_final": False,
            "start": 0.0,
            "duration": 0.5,
            "channel": {"alternatives": [{"transcript": "Verified final"}]},
        },
        {
            "type": "Results",
            "is_final": True,
            "speech_final": False,
            "start": 0.0,
            "duration": 0.5,
            "channel": {"alternatives": [{"transcript": "Verified final"}]},
        },
        {
            "type": "Results",
            "is_final": True,
            "speech_final": True,
            "from_finalize": True,
            "start": 0.4,
            "duration": 0.6,
            "channel": {"alternatives": [{"transcript": "caption."}]},
        },
    ]
    sockets = []

    async def mock_connect(provider, stream, _query):
        socket = MockDeepgramSocket(close_code, final_events)
        sockets.append(socket)
        stream.state = "connected"
        async with socket:
            await provider._exchange(socket, stream)

    monkeypatch.setattr(asr.REGISTRY["deepgram"], "_connect", mock_connect)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "test-only-mock-key")

    pcm = np.rint(
        np.sin(np.arange(16000, dtype=np.float32) * (2 * np.pi * 440 / 16000)) * 12000
    ).astype("<i2")
    report = await replay(replay_args(reference), pcm, str(tmp_path / "records"))

    assert report["active_provider"] == "deepgram"
    assert report["captions"] == report["saved_captions"] == 1
    assert report["duplicate_caption_segments"] == 0
    assert report["accuracy"]["caption"] == "Verified final caption."
    assert report["accuracy"]["wer"] == 0
    assert report["deepgram_final_state"] == expected_state
    assert report["deepgram_diagnostics"]["finalize_requests"] == 1
    assert report["deepgram_diagnostics"]["finalize_acks"] == 1
    assert report["deepgram_diagnostics"]["metadata_events"] == 1
    assert report["deepgram_diagnostics"]["close_code"] == close_code
    assert report["deepgram_diagnostics"]["final_results"] == 3
    assert report["deepgram_diagnostics"]["nonempty_final_results"] == 3
    assert report["deepgram_diagnostics"]["queued_events"] == 5
    assert report["deepgram_diagnostics"]["consumed_events"] == 5
    assert report["deepgram_diagnostics"]["dropped_events"] == 0
    assert report["deepgram_diagnostics"]["duplicate_finals_suppressed"] == 1
    assert report["client_delivered_caption_events"] == 1
    assert report["caption_pipeline"]["stream"] == {
        "provider_events_consumed": 4,
        "parsed_transcript_events": 4,
        "interim_events_consumed": 2,
        "final_events_consumed": 2,
        "nonempty_final_events_consumed": 2,
        "empty_final_events_consumed": 0,
        "stream_utterances_created": 1,
        "empty_final_caption_candidates": 0,
    }
    assert report["caption_pipeline"]["normalization"] == {
        "inputs": 1,
        "captions": 1,
        "dropped_by_reason": {},
    }
    assert report["caption_pipeline"]["persistence"] == {
        "attempted": 1,
        "persisted": 1,
        "failed": 0,
    }
    assert report["caption_pipeline"]["client_delivery"] == {
        "attempted": 1,
        "delivered": 1,
        "dropped_by_reason": {},
    }
    assert len(sockets) == 1
    assert sockets[0].audio_chunks > 0


@pytest.mark.asyncio
async def test_empty_final_is_counted_separately_from_application_drops(monkeypatch, tmp_path):
    reference = tmp_path / "reference.txt"
    reference.write_text("Expected caption.", encoding="utf-8")
    final_events = [{
        "type": "Results",
        "is_final": True,
        "speech_final": True,
        "from_finalize": True,
        "start": 0.0,
        "duration": 1.0,
        "channel": {"alternatives": [{"transcript": ""}]},
    }]

    async def mock_connect(provider, stream, _query):
        socket = MockDeepgramSocket(1000, final_events)
        stream.state = "connected"
        async with socket:
            await provider._exchange(socket, stream)

    monkeypatch.setattr(asr.REGISTRY["deepgram"], "_connect", mock_connect)
    monkeypatch.setenv("DEEPGRAM_API_KEY", "test-only-mock-key")
    pcm = np.rint(
        np.sin(np.arange(16000, dtype=np.float32) * (2 * np.pi * 330 / 16000)) * 10000
    ).astype("<i2")

    report = await replay(replay_args(reference), pcm, str(tmp_path / "records"))
    pipeline = report["caption_pipeline"]

    assert report["captions"] == report["saved_captions"] == 0
    assert report["deepgram_diagnostics"]["final_results"] == 1
    assert report["deepgram_diagnostics"]["nonempty_final_results"] == 0
    assert pipeline["stream"]["empty_final_events_consumed"] == 1
    assert pipeline["stream"]["empty_final_caption_candidates"] == 1
    assert pipeline["normalization"]["inputs"] == 0
    assert pipeline["normalization"]["dropped_by_reason"] == {}
    assert pipeline["persistence"] == {"attempted": 0, "persisted": 0, "failed": 0}
