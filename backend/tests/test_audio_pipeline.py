import queue
from fractions import Fraction

import numpy as np

from backend.service.audio import BrowserCapture, Capture, FRAME, TARGET_SR


def test_native_capture_resampling_preserves_duration_and_tone_across_blocks():
    sample_rate = 44100
    capture = Capture(device="sd:0", gain=1.0, agc={"enabled": False})
    capture.frames = queue.Queue(maxsize=100)
    time_axis = np.arange(sample_rate, dtype=np.float32) / sample_rate
    source = (0.3 * np.sin(2 * np.pi * 1000 * time_axis)).astype(np.float32)
    ratio = Fraction(TARGET_SR, sample_rate)

    for start in range(0, len(source), 1411):
        capture._feed(source[start:start + 1411], ratio.numerator, ratio.denominator)
    capture.stop()

    output = np.concatenate(list(capture.frames.queue))
    spectrum = np.abs(np.fft.rfft(output[:TARGET_SR] * np.hanning(TARGET_SR)))
    peak_hz = np.fft.rfftfreq(TARGET_SR, 1 / TARGET_SR)[int(np.argmax(spectrum))]

    assert abs(capture.output_samples - TARGET_SR) <= 4
    assert len(output) == FRAME * 32
    assert abs(peak_hz - 1000) <= 1
    assert 0.18 < float(np.sqrt(np.mean(output[:TARGET_SR] ** 2))) < 0.24
    assert capture.overflow_count == 0
    assert capture.dropped_samples == 0


def test_browser_capture_reassembles_pcm16_chunks_and_flushes_tail():
    capture = BrowserCapture(agc={"enabled": False})
    capture.start()
    pcm = np.arange(500, dtype=np.int16)
    payload = pcm.astype("<i2").tobytes()

    capture.push_pcm(payload[:222])
    capture.push_pcm(payload[222:714])
    capture.push_pcm(payload[714:])
    capture.stop()

    output = np.concatenate(list(capture.frames.queue))
    expected = pcm.astype(np.float32) / 32768.0

    assert capture.input_samples == len(pcm)
    assert capture.output_samples == len(pcm)
    assert capture.frames_enqueued == 1
    assert np.array_equal(output[:len(expected)], expected)
    assert np.count_nonzero(output[len(expected):]) == 0


def test_browser_capture_can_preserve_partial_cloud_stream_tail():
    capture = BrowserCapture(agc={"enabled": False})
    capture.start()
    pcm = np.arange(FRAME + 192, dtype=np.int16)

    capture.push_pcm(pcm.astype("<i2").tobytes())
    capture.stop(pad_tail=False)

    frames = list(capture.frames.queue)
    output = np.concatenate(frames)

    assert [len(frame) for frame in frames] == [FRAME, 192]
    assert capture.input_samples == len(pcm)
    assert capture.output_samples == len(pcm)
    assert np.array_equal(output, pcm.astype(np.float32) / 32768.0)


def test_browser_capture_rejects_partial_pcm16_sample():
    capture = BrowserCapture(agc={"enabled": False})
    capture.start()

    try:
        capture.push_pcm(b"\x00")
        assert False, "partial PCM16 samples must not enter the capture stream"
    except ValueError as error:
        assert "PCM16" in str(error)
