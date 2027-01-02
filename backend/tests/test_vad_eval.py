from eval.bench_vad import PROFILES, score_intervals


def test_vad_profiles_are_comparable_without_changing_current_defaults():
    assert PROFILES["current"] == {
        "threshold": 0.35,
        "exit_threshold": 0.22,
        "min_speech_ms": 180,
        "min_silence_ms": 360,
        "max_utterance_ms": 5500,
        "pad_ms": 160,
    }
    assert PROFILES["quiet"]["threshold"] < PROFILES["current"]["threshold"]
    assert PROFILES["noise_rejection"]["threshold"] > PROFILES["current"]["threshold"]
    assert PROFILES["short_pauses"]["min_silence_ms"] < PROFILES["current"]["min_silence_ms"]
    assert PROFILES["long_pauses"]["min_silence_ms"] > PROFILES["current"]["min_silence_ms"]


def test_vad_interval_metrics_report_misses_and_false_activation():
    metrics = score_intervals(
        reference=[(1.0, 3.0)],
        predicted=[(1.2, 2.8), (4.0, 4.1)],
        duration_seconds=5.0,
    )
    assert metrics["speech_precision"] == 160 / 170
    assert metrics["speech_recall"] == 0.8
    assert metrics["false_speech_seconds_per_non_speech_minute"] == 2.0
    assert metrics["onset_clipped_ms"] == [200]
    assert metrics["end_clipped_ms"] == [200]
    assert metrics["speech_uncovered_ms"] == 400


def test_vad_noise_only_fixture_has_no_fake_speech_recall():
    metrics = score_intervals(reference=[], predicted=[(1.0, 1.2)], duration_seconds=60.0)
    assert metrics["speech_precision"] == 0.0
    assert metrics["speech_recall"] is None
    assert metrics["false_speech_seconds_per_non_speech_minute"] == 0.2
