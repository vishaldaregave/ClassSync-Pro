"""Socket-free failover controls using the production connection and handoff paths."""

import argparse
import asyncio
import json
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import patch

import aiohttp
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from eval.classroom_benchmark import fresh_output, write_report
from backend.service.server import Session
from backend.service.stream_asr import RecoveryAudioBuffer
from backend.asr.providers.deepgram import Connection, DeepgramProvider


FRAME = 512


def failed_connection(error):
    class FailingSession:
        calls = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def ws_connect(self, *_args, **_kwargs):
            self.calls += 1
            raise error

    provider = DeepgramProvider({"asr": {"deepgram": {"api_key": "mock-only"}}, "privacy": {}})
    connection = Connection("en")
    transport = FailingSession()
    started = time.perf_counter()
    with patch("backend.asr.providers.deepgram.aiohttp.ClientSession", return_value=transport):
        provider._run(connection, "model=nova-3")
    assert transport.calls == 1 and connection.state == "failed"
    return {"connection_attempts": transport.calls, "state": connection.state,
            "reported_error": connection.error, "mock_transport_path_ms": (time.perf_counter() - started) * 1000}


def handoff(buffer_frames, *, recover=False):
    collected = []
    initial_final = {"first_sample": 0, "last_sample": FRAME, "text": "mock cloud final"}
    total = 6 * FRAME

    class Provider:
        name = "deepgram"

        def __init__(self, connected=False):
            self.connected = connected

        def status(self, _):
            return ({"state": "connected", "error": ""} if self.connected else
                    {"state": "failed", "error": "mock established stream disconnected"})

        def close(self, _):
            self.connected = False

    class FakeSegmenter:
        def __init__(self, _cfg):
            self.pos = 0

        def push(self, frame):
            start = self.pos
            self.pos += len(frame)
            self.last_end = self.pos
            return {"first_sample": start, "last_sample": self.pos, "text": f"mock local frame {int(frame[0])}"}

    buffer = RecoveryAudioBuffer(buffer_frames * FRAME)
    for index in range(1, total // FRAME):
        buffer.append(np.full(FRAME, index, dtype=np.float32))
    session = Session.__new__(Session)
    session.automatic_fallback = True
    session.streaming = True
    session.sasr = SimpleNamespace(provider=Provider(), session_id="mock",
                                   drain_pending_finals=lambda: initial_final,
                                   diagnostics_snapshot=lambda: {"provider": {}, "stream": {}},
                                   take_recovery_frames=lambda: buffer.take(total))
    session.asr = SimpleNamespace(ready=True, running=True, busy=False, backlog=0)
    session.cfg = {}
    session._shutdown = threading.Event()
    session._fallback_ready = threading.Event()
    session._fallback_ready.set()
    session._fallback_load_error = ""
    session._fallback_notice_sent = False
    session._dispatch = collected.append
    session._invalidate_preview = lambda: None
    session._on_status = lambda _: None
    session._start_deepgram_recovery_probe = lambda: None
    started = time.perf_counter()
    with patch("backend.service.server.Segmenter", FakeSegmenter):
        assert session._maybe_auto_fallback()
    fallback_ms = (time.perf_counter() - started) * 1000
    assert session.active_provider == "whisper" and session.seg.pos == total
    gaps = [right["first_sample"] - left["last_sample"] for left, right in zip(collected, collected[1:])]
    intervals = [(item["first_sample"], item["last_sample"], item["text"]) for item in collected]
    report = {"mocked_dispatch_ms": fallback_ms, "expected_end_sample": total,
              "replayed_end_sample": session.seg.pos, "uncovered_samples": sum(max(0, gap) for gap in gaps),
              "overlapping_samples": sum(max(0, -gap) for gap in gaps),
              "duplicate_mock_caption_events": len(intervals) - len(set(intervals)),
              "monotonic_offsets": intervals == sorted(intervals), "mock_caption_events": collected}
    if recover:
        session._recovery_ready_sasr = SimpleNamespace(provider=Provider(connected=True), session_id="healthy")
        session.asr.backlog = 1
        assert not session._resume_deepgram_at_boundary()
        session.asr.backlog = 0
        started = time.perf_counter()
        assert session._resume_deepgram_at_boundary() and session.active_provider == "deepgram"
        report["mock_recovery_dispatch_ms"] = (time.perf_counter() - started) * 1000
        report["recovered_at_sample"] = session.sasr.samples
        report["recovery_offset_seconds"] = session.sasr.provider_time_offset
        report["waited_for_empty_queue"] = True
    assert report["uncovered_samples"] == max(0, 5 - buffer_frames) * FRAME
    assert report["duplicate_mock_caption_events"] == 0 and report["monotonic_offsets"]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    results = {"evidence_kind": "mocked_transport_and_sample_frames", "live_requests": 0}
    for status, name in ((401, "authentication_failure"), (503, "service_unavailable")):
        results[name] = failed_connection(aiohttp.WSServerHandshakeError(
            None, (), status=status, message="mock handshake failure"))
    results["provider_timeout"] = failed_connection(asyncio.TimeoutError())
    results["disconnection_and_recovery"] = handoff(5, recover=True)
    results["disconnection_with_buffer_overflow"] = handoff(2)
    out = fresh_output(args.output)
    write_report(out / "failover-mock.json", results)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
