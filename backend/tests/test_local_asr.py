import numpy as np
import pytest

from backend.asr.providers.indicconformer import IndicConformerProvider
from backend.asr.providers.whisper_provider import WhisperProvider
from backend.service.asr_backends import make_backend
from backend.service.vad import FRAME, Segmenter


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
