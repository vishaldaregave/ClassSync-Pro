import threading
import os
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from backend.service.server import Session, resolve_automatic_backend
from backend.service.stream_asr import ProviderStreamingASR, RecoveryAudioBuffer


def test_recovery_buffer_discards_only_audio_covered_by_a_final_result():
    buffer = RecoveryAudioBuffer(2048)
    for value in (1, 2, 3):
        buffer.append(np.full(512, value, dtype=np.float32))

    removed = buffer.discard_before(end_sample=768, total_samples=1536)
    overlap_samples = buffer.replayed_overlap_samples
    replay, start_sample, _ = buffer.take(total_samples=1536)

    assert removed == 512
    assert start_sample == 512
    assert overlap_samples == 256
    assert len(replay) == 2
    assert all(frame.shape == (512,) for frame in replay)
    assert [int(frame[0]) for frame in replay] == [2, 3]


def test_provider_streaming_push_creates_final_utterance_with_timestamps():
    class Provider:
        name = "deepgram"

        def feed_pcm16k(self, _session_id, _pcm):
            return [], ["live final"]

        def take_last_events(self, _session_id):
            return [{
                "type": "Results",
                "is_final": True,
                "start": 0.0,
                "duration": 0.032,
                "channel": {"alternatives": [{"transcript": "live final"}]},
            }]

        @staticmethod
        def result_metadata(_events):
            return {}

        @staticmethod
        def status(_session_id):
            return {"error": ""}

    adapter = ProviderStreamingASR.__new__(ProviderStreamingASR)
    adapter.provider = Provider()
    adapter.session_id = "push-final"
    adapter.samples = 0
    adapter.buf = []
    adapter.buf_start_sample = 0
    adapter.seg_start = 0.0
    adapter.provider_time_offset = 0.0
    adapter.recovery_audio = RecoveryAudioBuffer(16000)
    adapter.total_proc = 0.0
    adapter.pipeline_counts = {
        "provider_events_consumed": 0,
        "parsed_transcript_events": 0,
        "interim_events_consumed": 0,
        "final_events_consumed": 0,
        "nonempty_final_events_consumed": 0,
        "empty_final_events_consumed": 0,
        "stream_utterances_created": 0,
        "empty_final_caption_candidates": 0,
    }
    adapter._provider_error_reported = False

    utterance = adapter.push(np.ones(512, dtype=np.float32) * 0.1)

    assert utterance.text == "live final"
    assert utterance.start == 0.0
    assert utterance.end == 0.032
    assert utterance.gap_before == 0.0
    assert utterance.audio.shape == (512,)


def test_empty_provider_final_does_not_clear_audio_or_become_a_caption():
    class Provider:
        name = "deepgram"

        def feed_pcm16k(self, _session_id, _pcm):
            return [], [""]

        def take_last_events(self, _session_id):
            return [{
                "type": "Results",
                "is_final": True,
                "channel": {"alternatives": [{"transcript": ""}]},
            }]

        @staticmethod
        def result_metadata(_events):
            return {}

        @staticmethod
        def status(_session_id):
            return {"error": ""}

    adapter = ProviderStreamingASR.__new__(ProviderStreamingASR)
    adapter.provider = Provider()
    adapter.session_id = "empty-final"
    adapter.samples = 0
    adapter.buf = []
    adapter.buf_start_sample = 0
    adapter.seg_start = 0.0
    adapter.provider_time_offset = 0.0
    adapter.recovery_audio = RecoveryAudioBuffer(16000)
    adapter.total_proc = 0.0
    adapter.pipeline_counts = {
        "provider_events_consumed": 0,
        "parsed_transcript_events": 0,
        "interim_events_consumed": 0,
        "final_events_consumed": 0,
        "nonempty_final_events_consumed": 0,
        "empty_final_events_consumed": 0,
        "stream_utterances_created": 0,
        "empty_final_caption_candidates": 0,
    }
    adapter._provider_error_reported = False

    assert adapter.push(np.ones(512, dtype=np.float32) * 0.1) is None

    assert adapter.samples == 512
    assert adapter.recovery_audio.samples == 512
    assert len(adapter.buf) == 1
    assert adapter.pipeline_counts["empty_final_events_consumed"] == 1
    assert adapter.pipeline_counts["empty_final_caption_candidates"] == 1
    assert adapter.pipeline_counts["stream_utterances_created"] == 0


def test_automatic_backend_requires_per_recording_and_account_consent():
    cfg = {"asr": {"deepgram": {"enabled": True}}, "privacy": {
        "data_residency_region": "in", "allow_cross_border": False}}

    backend, fallback, reason = resolve_automatic_backend(cfg, False, True)

    assert (backend, fallback) == ("whisper", False)
    assert "not authorized" in reason
    assert cfg["asr"]["_deepgram_authorized"] is False

    backend, fallback, reason = resolve_automatic_backend(cfg, True, False)

    assert (backend, fallback) == ("whisper", False)
    assert "consent is missing" in reason
    assert cfg["asr"]["_deepgram_authorized"] is False


def test_automatic_backend_uses_deepgram_only_when_service_is_configured():
    cfg = {"asr": {"deepgram": {
        "enabled": True, "endpoint": "wss://api.in.deepgram.com/v1/listen",
    }}, "privacy": {"data_residency_region": "in", "allow_cross_border": False}}
    with patch.dict(os.environ, {"DEEPGRAM_API_KEY": "mock-key"}):
        backend, fallback, reason = resolve_automatic_backend(cfg, True, True)

    assert (backend, fallback, reason) == ("deepgram", True, "")
    assert cfg["asr"]["_deepgram_authorized"] is True


def test_automatic_provider_selection_does_not_rewrite_the_language_profile():
    base = {
        "asr": {
            "language": "mixed",
            "deepgram": {
                "enabled": True,
                "endpoint": "wss://api.in.deepgram.com/v1/listen",
            },
        },
        "privacy": {"data_residency_region": "in", "allow_cross_border": False},
    }
    with patch.dict(os.environ, {"DEEPGRAM_API_KEY": "mock-key"}):
        cloud_cfg = {"asr": dict(base["asr"]), "privacy": dict(base["privacy"])}
        cloud = resolve_automatic_backend(cloud_cfg, True, True)
        local_cfg = {
            "asr": {**base["asr"], "deepgram": {"enabled": False}},
            "privacy": dict(base["privacy"]),
        }
        local = resolve_automatic_backend(local_cfg, True, True)

    assert cloud[:2] == ("deepgram", True)
    assert local[:2] == ("whisper", False)
    assert cloud_cfg["asr"]["language"] == local_cfg["asr"]["language"] == "mixed"


def test_automatic_backend_falls_back_when_cloud_service_is_disabled():
    cfg = {"asr": {"deepgram": {"enabled": False}}, "privacy": {
        "data_residency_region": "in", "allow_cross_border": False}}
    with patch.dict(os.environ, {"DEEPGRAM_API_KEY": "mock-key"}):
        backend, fallback, reason = resolve_automatic_backend(cfg, True, True)

    assert (backend, fallback) == ("whisper", False)
    assert "disabled" in reason
    assert cfg["asr"]["_deepgram_authorized"] is False


def test_local_fallback_preserves_the_canonical_spoken_language():
    session = Session.__new__(Session)
    session.cfg = {"asr": {"language": "mixed", "_whisper_hotwords": "data structure"}}
    session._shutdown = threading.Event()
    session._fallback_ready = threading.Event()
    session._fallback_load_error = ""
    loads = []
    session.asr = SimpleNamespace(
        cfg={},
        load=lambda: loads.append(("load", session.asr.cfg.copy())),
        start=lambda: loads.append(("start", session.asr.cfg.copy())),
    )

    session._load_local_fallback()

    assert session.asr.cfg["language"] == "mixed"
    assert session.asr.cfg["_whisper_hotwords"] == "data structure"
    assert [item[0] for item in loads] == ["load", "start"]
    assert session._fallback_ready.is_set()


def test_deepgram_recovery_probe_preserves_the_canonical_spoken_language():
    captured = []

    class Shutdown:
        @staticmethod
        def is_set():
            return False

        @staticmethod
        def wait(_timeout):
            return False

    class Provider:
        @staticmethod
        def status(_session_id):
            return {"state": "connected", "error": ""}

        @staticmethod
        def close(_session_id):
            pass

    class Adapter:
        def __init__(self, config, provider_name, language):
            captured.append((config["asr"]["language"], provider_name, language))
            self.session_id = "recovery-probe"
            self.provider = Provider()

    session = Session.__new__(Session)
    session.cfg = {"asr": {"language": "mr"}}
    session._shutdown = Shutdown()
    session._on_status = lambda _message: None
    session._recovery_lock = threading.Lock()
    session._recovery_ready_sasr = None
    session.fallback_status = "local-fallback"
    session.fallback_notice = ""

    with patch.dict("sys.modules", {"stream_asr": SimpleNamespace(ProviderStreamingASR=Adapter)}):
        session._probe_deepgram_recovery()

    assert captured == [("mr", "deepgram", "mr")]
    assert session._recovery_ready_sasr is not None
    assert session.fallback_status == "recovery-ready"


def test_recovery_audio_buffer_keeps_bounded_order_and_absolute_offset():
    buffer = RecoveryAudioBuffer(1024)
    frames = [np.full(512, value, dtype=np.float32) for value in (1, 2, 3)]
    for frame in frames:
        buffer.append(frame)

    replay, start_sample, dropped_seconds = buffer.take(total_samples=1536)

    assert [int(frame[0]) for frame in replay] == [2, 3]
    assert start_sample == 512
    assert dropped_seconds == 512 / 16000
    assert buffer.samples == 0


def test_recovered_provider_word_timestamps_use_the_session_timeline():
    adapter = ProviderStreamingASR.__new__(ProviderStreamingASR)
    adapter.provider_time_offset = 12.5
    adapter.provider = SimpleNamespace(result_metadata=lambda _events: {
        "asr_words": [{"word": "cache", "start": 0.2, "end": 0.6}],
    })

    metadata = adapter._result_metadata([])

    assert metadata["asr_words"] == [{"word": "cache", "start": 12.7, "end": 13.1}]


def test_automatic_fallback_replays_audio_in_order_with_continuous_sample_position():
    class Provider:
        name = "deepgram"

        def __init__(self):
            self.closed = False

        def status(self, _session_id):
            return {"state": "failed", "error": "Deepgram disconnected."}

        def close(self, _session_id):
            self.closed = True

    class Segmenter:
        def __init__(self, _cfg):
            self.pos = 0
            self.last_end = 0
            self.frames = []

        def push(self, frame):
            self.frames.append(frame)

    provider = Provider()
    frames = [np.full(512, value, dtype=np.float32) for value in (4, 5)]
    stream = SimpleNamespace(
        provider=provider,
        session_id="session",
        take_recovery_frames=lambda: (frames, 32000, 0.0),
        drain_pending_finals=lambda: None,
        diagnostics_snapshot=lambda: {"provider": {}, "stream": {}},
    )
    session = Session.__new__(Session)
    session.automatic_fallback = True
    session.streaming = True
    session.sasr = stream
    session._shutdown = threading.Event()
    session._fallback_ready = threading.Event()
    session._fallback_ready.set()
    session._fallback_load_error = ""
    session._fallback_notice_sent = False
    session._recovery_attempted = True
    session._recovery_ready_sasr = None
    session.asr = SimpleNamespace(ready=True, running=True)
    session.cfg = {}
    session.active_provider = "deepgram"
    session.fallback_status = "standby"
    session.fallback_notice = ""
    session.provider_error = ""
    session._invalidate_preview = lambda: None
    session._on_status = lambda _message: None
    session._dispatch = lambda _utterance: None
    session._start_deepgram_recovery_probe = lambda: None

    with patch("backend.service.server.Segmenter", Segmenter):
        assert session._maybe_auto_fallback()

    assert provider.closed
    assert session.streaming is False
    assert session.active_provider == "whisper"
    assert session.fallback_status == "local-fallback"
    assert session.seg.pos == 32000
    assert session.seg.last_end == 32000
    assert [int(frame[0]) for frame in session.seg.frames] == [4, 5]


def test_automatic_fallback_dispatches_pending_cloud_final_before_replaying_tail():
    from backend.asr.providers.deepgram import Connection, DeepgramProvider

    config = {"asr": {}, "privacy": {}}
    provider = DeepgramProvider(config)
    connection = Connection("en")
    connection.state = "failed"
    connection.error = "Deepgram disconnected."
    provider.sessions["pending-final"] = connection
    connection.events.put_nowait({
        "type": "Results",
        "is_final": True,
        "start": 0.0,
        "duration": 0.048,
        "channel": {"alternatives": [{"transcript": "accepted final"}]},
    })

    frames = [np.full(512, value, dtype=np.float32) for value in (1, 2, 3, 4)]
    stream = ProviderStreamingASR.__new__(ProviderStreamingASR)
    stream.provider = provider
    stream.session_id = "pending-final"
    stream.samples = 2048
    stream.buf = list(frames)
    stream.buf_start_sample = 0
    stream.seg_start = 0.0
    stream.provider_time_offset = 0.0
    stream.recovery_audio = RecoveryAudioBuffer(4096)
    for frame in frames:
        stream.recovery_audio.append(frame)
    stream.pipeline_counts = {
        "provider_events_consumed": 0,
        "parsed_transcript_events": 0,
        "interim_events_consumed": 0,
        "final_events_consumed": 0,
        "nonempty_final_events_consumed": 0,
        "empty_final_events_consumed": 0,
        "stream_utterances_created": 0,
        "empty_final_caption_candidates": 0,
    }
    stream.provider_diagnostics = {}
    stream.provider_final_state = ""
    stream.provider_final_error = ""

    persisted = []
    client_messages = []

    class Recorder:
        n = 0

        def write(self, record):
            persisted.append(record)
            self.n += 1

    class Speaker:
        enabled = True
        last_emb = None

        @staticmethod
        def identify(_audio):
            return 0, 0.9

        @staticmethod
        def match_name(_sid):
            return None

    class Highlighter:
        @staticmethod
        def judge(_text, _start):
            return "", 0, []

        @staticmethod
        def spans(_text, _reasons):
            return []

    class Segmenter:
        def __init__(self, _cfg):
            self.pos = 0
            self.last_end = 0
            self.frames = []

        def push(self, frame):
            self.frames.append(frame)
            self.pos += len(frame)

    session = Session.__new__(Session)
    session.automatic_fallback = True
    session.streaming = True
    session.sasr = stream
    session._shutdown = threading.Event()
    session._fallback_ready = threading.Event()
    session._fallback_ready.set()
    session._fallback_load_error = ""
    session._fallback_notice_sent = False
    session._recovery_attempted = True
    session._recovery_ready_sasr = None
    session.asr = SimpleNamespace(ready=True, running=True)
    session.sepworker = None
    session.cfg = {}
    session.active_provider = "deepgram"
    session.fallback_status = "standby"
    session.fallback_notice = ""
    session.provider_error = ""
    session._caption_metrics_lock = threading.Lock()
    session._caption_metrics = {
        "normalization_inputs": 0,
        "normalized_captions": 0,
        "normalization_drops": {},
        "persistence_attempts": 0,
        "persisted_captions": 0,
        "persistence_failures": 0,
        "client_delivery_attempts": 0,
        "client_delivered_captions": 0,
        "client_delivery_drops": {},
    }
    session.spk = Speaker()
    session._utt_recs = []
    session._apply_merges = lambda: None
    session.tfix = None
    session.corrections = []
    session.cfg = {
        "asr": {"greek_symbols": False},
        "paragraph": {
            "max_para_chars": 1000,
            "max_para_seconds": 60,
            "break_on_speaker_change": True,
            "new_para_gap_ms": 500,
        },
    }
    session.smart_seg = False
    session.seg_pool = None
    session.segmenter_ds = False
    session._emit_lock = threading.Lock()
    session.hl = Highlighter()
    session.pending_key = 0
    session.para_chars = 0
    session.para_start = None
    session.last_speaker = None
    session.line_id = 0
    session.last_line_id = None
    session.t_offset = 0.0
    session.names = {}
    session.name_of = lambda _sid: "Instructor"
    session.rec = Recorder()
    session.word = None
    session._stopping = True
    session.ai_correct = False
    session.translate_wu = False
    session.translate_from = "en"
    session.translate_to = "en"
    session.translate_pool = None
    session._invalidate_preview = lambda: None
    session._on_status = lambda _message: None
    session.emit = lambda message: client_messages.append((session.streaming, message))
    session._start_deepgram_recovery_probe = lambda: None

    with patch("backend.service.server.Segmenter", Segmenter):
        assert session._maybe_auto_fallback()

    assert len(persisted) == len(client_messages) == 1
    assert persisted[0]["text"] == "accepted final"
    assert persisted[0]["start"] == 0.0
    assert persisted[0]["end"] == 0.05
    assert client_messages[0][0] is True
    assert client_messages[0][1]["text"] == "accepted final"
    assert provider.status("pending-final")["state"] == "closed"
    assert session.seg.pos == 2048
    assert [int(frame[0]) for frame in session.seg.frames] == [2, 3, 4]
    assert session._last_stream_diagnostics["stream"]["stream_utterances_created"] == 1
    assert session._last_stream_diagnostics["recovery_audio"][
        "frame_alignment_overlap_samples"
    ] == 256


def test_recovered_deepgram_resumes_only_at_a_healthy_transcription_boundary():
    class Provider:
        def status(self, _session_id):
            return {"state": "connected", "error": ""}

    stream = SimpleNamespace(provider=Provider(), session_id="recovered")
    session = Session.__new__(Session)
    session._recovery_ready_sasr = stream
    session.streaming = False
    session.seg = SimpleNamespace(pos=48000, last_end=46400)
    session.asr = SimpleNamespace(busy=False, backlog=0)
    session.active_provider = "whisper"
    session.fallback_status = "recovery-ready"
    session.fallback_notice = ""
    session.provider_error = "old interruption"
    session._on_status = lambda _message: None

    assert session._resume_deepgram_at_boundary()

    assert session.streaming is True
    assert session.active_provider == "deepgram"
    assert session.fallback_status == "recovered"
    assert stream.samples == 48000
    assert stream.seg_start == 46400 / 16000


def test_recovery_that_drops_before_boundary_stays_offline():
    class Provider:
        def status(self, _session_id):
            return {"state": "failed", "error": "connection lost"}

        def close(self, _session_id):
            self.closed = True

    provider = Provider()
    stream = SimpleNamespace(provider=provider, session_id="failed")
    session = Session.__new__(Session)
    session._recovery_ready_sasr = stream
    session.streaming = False
    session.seg = SimpleNamespace(pos=48000, last_end=46400)
    session.asr = SimpleNamespace(busy=False, backlog=0)
    session.active_provider = "whisper"
    session.fallback_status = "recovery-ready"
    session.fallback_notice = ""
    session._on_status = lambda _message: None

    assert not session._resume_deepgram_at_boundary()

    assert provider.closed
    assert session.streaming is False
    assert session.active_provider == "whisper"
    assert session._recovery_ready_sasr is None
    assert session.fallback_status == "local-fallback"
