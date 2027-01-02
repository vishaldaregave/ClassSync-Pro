import numpy as np
import pytest
import threading
from types import SimpleNamespace

from backend.asr.providers.indicconformer import IndicConformerProvider
from backend.asr.providers.whisper_provider import WhisperProvider
from backend.service.asr_backends import make_backend
from backend.service.vad import FRAME, Segmenter


def test_cuda_oom_retries_same_audio_once_on_cpu(monkeypatch):
    import ctranslate2
    import faster_whisper
    from backend.service import asr_backends

    calls = []

    class Model:
        def __init__(self, name, device, compute_type, **options):
            self.device = device
            calls.append((device, compute_type))

        def transcribe(self, audio, **options):
            def segments():
                if self.device == 'cuda' and np.any(audio):
                    raise RuntimeError('CUDA failed with error out of memory')
                yield SimpleNamespace(text='real retry result')
            return segments(), None

    monkeypatch.setattr(asr_backends, 'configure_cuda_libraries', lambda: None)
    monkeypatch.setattr(asr_backends, '_WHISPER_CACHE', {})
    monkeypatch.setattr(asr_backends, '_WHISPER_INFER_LOCKS', {})
    monkeypatch.setattr(ctranslate2, 'get_cuda_device_count', lambda: 1)
    monkeypatch.setattr(ctranslate2, 'get_supported_compute_types', lambda device: {'float16'})
    monkeypatch.setattr(faster_whisper, 'WhisperModel', Model)
    backend = make_backend({'device': 'cuda', 'cuda_compute_type': 'float16'})
    backend.load()
    assert backend.device == 'cuda'
    assert backend.transcribe(np.ones(32000, dtype=np.float32)) == 'real retry result'
    assert (backend.device, backend.compute_type) == ('cpu', 'int8')
    assert 'out of memory' in backend.device_warning
    assert calls == [('cuda', 'float16'), ('cpu', 'int8')]


def test_caption_backlog_is_bounded_and_drains_in_order():
    from backend.service.asr_worker import ASRWorker

    entered = threading.Event()
    release = threading.Event()
    results = []
    notices = []

    def decode(audio, with_prompt):
        entered.set()
        assert release.wait(5)
        return 'example speech'

    worker = ASRWorker({'asr': {'max_pending_segments': 1, 'preview_mode': 'on'}},
                       lambda utt, meta, text, elapsed: results.append((utt.index, meta)), notices.append)
    worker.backend = SimpleNamespace(transcribe=decode, name='whisper')
    worker.ready = True
    worker.start()
    try:
        for index in range(3):
            utterance = SimpleNamespace(index=index, audio=np.ones(1600, dtype=np.float32))
            assert worker.submit(utterance, {}) == (index < 2)
            assert entered.wait(5)
        assert worker.backlog == worker.overloaded == 1
        assert worker.transcribe_preview(utterance.audio) == ''
        assert 'backlog full' in notices[0]
    finally:
        release.set()
        worker.stop(timeout=5)
    assert [index for index, _ in results] == [0, 1]
    assert all(meta['asr_queue_ms'] >= 0 for _, meta in results)


@pytest.mark.parametrize('mode,name,device,expected', [
    ('auto', 'whisper', 'cpu', False),
    ('adaptive', 'whisper', 'cpu', True),
    ('auto', 'whisper', 'cuda', True),
    ('auto', 'sensevoice', 'cpu', True),
    ('on', 'whisper', 'cpu', True),
    ('off', 'whisper', 'cuda', False),
])
def test_caption_preview_policy(mode, name, device, expected):
    from backend.service.asr_worker import ASRWorker

    worker = ASRWorker({'asr': {'preview_mode': mode}}, lambda *args: None)
    worker.backend = SimpleNamespace(name=name, device=device, transcribe=lambda *args, **kwargs: 'preview')
    worker.ready = worker.running = True
    audio = np.ones(1600, dtype=np.float32)
    assert worker.preview_enabled is expected
    assert worker.transcribe_preview(audio) == ('preview' if expected else '')
    if mode == 'auto' and name == 'whisper' and device == 'cuda':
        worker.backend.device = 'cpu'
        assert not worker.preview_enabled


def test_adaptive_preview_caps_audio_and_skips_silence_backlog_and_cooldown(monkeypatch):
    from backend.service import asr_worker

    worker = asr_worker.ASRWorker({'asr': {'preview_mode': 'adaptive'}}, lambda *args: None)
    worker.backend = SimpleNamespace(name='whisper', device='cpu', transcribe=lambda *args, **kwargs: 'example speech')
    worker.ready = worker.running = True
    assert worker.preview_window_frames(47, 0, 0, 0, 1) == 0
    assert worker.preview_window_frames(60, 512, 0, 0, 1) == 0
    assert worker.preview_window_frames(80, 0, 48 * 512, 0, 1) == 0
    assert worker.preview_window_frames(100, 0, 0, 0, 1) == 48
    audio = np.ones(48 * 512, dtype=np.float32)
    assert worker.transcribe_preview(audio, is_current=lambda: False) == ''
    ticks = iter((1.0, 2.0))
    monkeypatch.setattr(asr_worker.time, 'monotonic', lambda: next(ticks))
    assert worker.transcribe_preview(audio) == 'example speech'
    assert worker.preview_window_frames(48, 0, 0, 0, 3.99) == 0
    assert worker.preview_window_frames(48, 0, 0, 0, 4.0) == 48
    worker.q.put_nowait(object())
    assert worker.preview_window_frames(48, 0, 0, 0, 8.0) == 0


def test_rejected_speech_invalidates_pending_preview():
    from backend.service.server import Session

    session = Session.__new__(Session)
    session.running = session._partial_busy = True
    session.paused = session.streaming = session._stopping = False
    session.sasr = None
    session._partial_epoch = 2
    session._last_partial_samples = 16000
    session._last_partial_t = 1.0
    session._partial_lock = threading.Lock()
    session._preview_visible = True
    events = []
    session.emit = events.append
    session.rec = SimpleNamespace(write_audio=lambda frame: None)
    session.seg = SimpleNamespace(speaking=True)
    frames = [object()]

    def next_frame(timeout):
        if frames:
            return frames.pop()
        session.running = False
        raise TimeoutError

    def reject(frame):
        session.seg.speaking = False
        return None

    session.seg.push = reject
    session.cap = SimpleNamespace(frames=SimpleNamespace(get=next_frame))
    session._pump()
    assert session._partial_epoch == 3
    assert (session._last_partial_samples, session._last_partial_t) == (0, 0.0)
    assert events == [{'type': 'partial', 'text': ''}]


def test_whisper_duration_budget_applies_only_to_preview(monkeypatch):
    backend = make_backend({'max_tokens_per_second': 14})
    calls = []
    monkeypatch.setattr(backend, '_segments', lambda audio, language, beam, options:
                        calls.append(options) or [SimpleNamespace(text='real speech')])
    audio = np.ones(16000 * 5, dtype=np.float32)
    assert backend.transcribe(audio) == backend.transcribe(audio, preview=True)
    assert 'max_new_tokens' not in calls[0]
    assert calls[1]['max_new_tokens'] == 86


@pytest.mark.parametrize('is_multilingual,expected', [(True, ['hi', 'mr', 'en']), (False, [None, None, None])])
def test_classroom_language_detects_each_chunk_with_allowlist(is_multilingual, expected):
    backend = make_backend({'language': 'classroom'})
    backend._infer_lock = threading.Lock()
    predictions = iter([
        ('ur', 0.7, [('ur', 0.7), ('mr', 0.1), ('hi', 0.2)]),
        ('gu', 0.6, [('gu', 0.6), ('mr', 0.3), ('hi', 0.1)]),
        ('en', 0.9, [('en', 0.9), ('hi', 0.1)]),
    ])
    selected = []

    def decode(audio, *, language, **kwargs):
        selected.append(language)
        return iter([SimpleNamespace(text='caption')]), None

    backend.model = SimpleNamespace(model=SimpleNamespace(is_multilingual=is_multilingual),
                                    detect_language=lambda **kwargs: next(predictions),
                                    transcribe=decode)
    for _ in expected:
        assert backend.transcribe(np.ones(1600, dtype=np.float32)) == 'caption'
    assert selected == expected


def test_indic_decode_keeps_course_hotwords_and_script_matched_initial_prompt():
    backend = make_backend({'language': 'hi', 'hotwords': 'matrix Maxwell',
                            'prompt': '\u092f\u0939 \u0915\u0915\u094d\u0937\u093e \u0939\u0948'})
    backend._infer_lock = threading.Lock()
    options = []

    def decode(audio, **kwargs):
        options.append(kwargs)
        return iter([SimpleNamespace(text='caption')]), None

    backend.model = SimpleNamespace(transcribe=decode)
    audio = np.ones(1600, dtype=np.float32)
    backend.transcribe(audio)
    backend.cfg['language'] = 'en'
    backend.transcribe(audio)
    assert options[0]['hotwords'] == 'matrix Maxwell'
    assert options[0]['initial_prompt'] == backend.cfg['prompt']
    assert options[1]['hotwords'] == 'matrix Maxwell'
    assert options[1]['initial_prompt'] == backend.cfg['prompt']


def test_mixed_whisper_detects_one_supported_language_per_vad_chunk_and_keeps_hotwords():
    backend = make_backend({
        'language': 'mixed',
        '_whisper_hotwords': 'Operating System, संगणक प्रणाली',
    })
    backend._infer_lock = threading.Lock()
    calls = []

    def decode(audio, **kwargs):
        calls.append(kwargs)
        return iter([SimpleNamespace(text='caption')]), None

    detections = []
    predictions = iter([
        ('hi', 0.9, [('hi', 0.9), ('en', 0.1)]),
        ('en', 0.85, [('en', 0.85), ('mr', 0.15)]),
    ])

    def detect_language(**kwargs):
        detections.append(kwargs['audio'])
        return next(predictions)

    backend.model = SimpleNamespace(
        model=SimpleNamespace(is_multilingual=True),
        detect_language=detect_language,
        transcribe=decode,
    )
    backend.device = 'cpu'

    chunk = np.ones(1600, dtype=np.float32)
    assert backend.transcribe(chunk) == 'caption'
    assert backend.transcribe(chunk) == 'caption'
    assert len(detections) == 2
    assert [call['language'] for call in calls] == ['hi', 'en']
    assert calls[0]['hotwords'] == 'Operating System, संगणक प्रणाली'


def test_whisper_provider_uses_mixed_chunk_detection_and_hotwords():
    provider = WhisperProvider({"asr": {"_whisper_hotwords": ["data structure", "डेटा संरचना"]}})
    calls = []
    provider._model = SimpleNamespace(
        model=SimpleNamespace(is_multilingual=True),
        detect_language=lambda **kwargs: (
            "mr", 0.8, [("mr", 0.8), ("en", 0.2)],
        ),
        transcribe=lambda audio, **kwargs: (
            calls.append(kwargs) or iter([SimpleNamespace(text="caption")]),
            None,
        ),
    )

    assert provider.transcribe_segment(np.ones(1600, dtype=np.float32), language="mixed") == "caption"
    assert calls[0]["language"] == "mr"
    assert calls[0]["hotwords"] == "data structure, डेटा संरचना"


def test_indic_finals_retry_phrase_loop_without_trimming_caption():
    backend = make_backend({'language': 'mr'})
    backend._infer_lock = threading.Lock()
    calls = []
    repeated = 'a complete phrase is repeated here a complete phrase is repeated here a complete phrase'

    def decode(audio, **options):
        calls.append(options)
        text = 'recovered complete caption' if options.get('no_repeat_ngram_size') == 6 else repeated
        return iter([SimpleNamespace(text=text)]), None

    backend.model = SimpleNamespace(transcribe=decode)
    audio = np.ones(1600, dtype=np.float32)
    assert backend.transcribe(audio) == 'recovered complete caption'
    assert len(calls) == 2
    assert backend.transcribe(audio, preview=True) == repeated
    assert len(calls) == 3


@pytest.mark.parametrize('request_data,expected', [
    ({'translate_from': 'en', 'recognition_language': 'mr'}, 'mr'),
    ({'translate_from': 'en', 'recognition_language': 'classroom'}, 'mixed'),
    ({'translate_from': 'en', 'recognition_language': 'en'}, 'en-IN'),
    ({'translate_from': 'hi'}, 'hi'),
    ({'translate_from': 'hi-Latn'}, 'mixed'),
    ({'translate_from': 'zh', 'recognition_language': 'mr'}, 'mr'),
    ({}, 'en-IN'),
])
def test_whisper_recognition_hint_is_independent_of_translation(request_data, expected):
    from backend.service.server import configure_whisper_language

    config = {'language': 'en-IN'}
    configure_whisper_language(config, request_data)
    assert config['language'] == expected


@pytest.mark.parametrize('request_data', [
    {'translate_from': 'zh'},
    {'translate_from': 'en', 'recognition_language': 'invalid'},
])
def test_unsupported_recognition_configuration_is_rejected(request_data):
    from backend.service.server import configure_whisper_language

    with pytest.raises(ValueError, match='ASR|spoken language'):
        configure_whisper_language({'language': 'en-IN'}, request_data)


def test_whisper_language_normalization_does_not_silently_substitute_english():
    from backend.service.asr_backends import normalize_whisper_lang

    with pytest.raises(ValueError, match='does not support'):
        normalize_whisper_lang('not-a-language')


def test_default_backend_skips_digital_silence_without_loading():
    backend = make_backend({})
    assert backend.name == 'whisper'
    assert backend.transcribe(np.zeros(32000, dtype=np.float32)) == ''


def test_missing_whisper_weights_are_not_captions(monkeypatch):
    import faster_whisper

    def unavailable(*args, **kwargs):
        raise OSError('missing model')

    monkeypatch.setattr(faster_whisper, 'WhisperModel', unavailable)
    provider = WhisperProvider()
    for _ in range(2):
        with pytest.raises(RuntimeError, match='local AI setup'):
            provider.transcribe_segment(np.ones(32000, dtype=np.float32))


def test_unverified_indic_decoder_does_not_return_a_placeholder():
    with pytest.raises(RuntimeError, match='verified decoder'):
        IndicConformerProvider().transcribe_segment(np.ones(32000, dtype=np.float32))


@pytest.mark.parametrize('speech_frames,expected', [(1, False), (8, True)])
def test_vad_minimum_does_not_count_padding(speech_frames, expected):
    probabilities = iter([0.0] * 8 + [0.9] * speech_frames + [0.0] * 12)

    class FixtureVAD:
        def prob(self, frame):
            return next(probabilities)

    segmenter = Segmenter({'vad': {'threshold': 0.35, 'exit_threshold': 0.22,
                                   'min_speech_ms': 180, 'min_silence_ms': 360,
                                   'max_utterance_ms': 5500, 'pad_ms': 160}}, FixtureVAD())
    frame = np.zeros(FRAME, dtype=np.float32)
    utterances = [segmenter.push(frame) for _ in range(20 + speech_frames)]
    assert any(item is not None for item in utterances) is expected
