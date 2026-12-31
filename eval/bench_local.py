"""Measure local Whisper decode on a supplied 16 kHz mono WAV and reference."""

import argparse
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import psutil
import soundfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.service.asr_backends import make_backend


def normalize(text):
    text = unicodedata.normalize('NFC', text).casefold()
    text = ''.join(' ' if unicodedata.category(char).startswith('P') else char for char in text)
    return re.sub(r'\s+', ' ', text).strip()


def error_rate(reference, output):
    if not reference:
        return None
    previous = list(range(len(output) + 1))
    for row, expected in enumerate(reference, 1):
        current = [row]
        for column, observed in enumerate(output, 1):
            current.append(min(current[-1] + 1, previous[column] + 1,
                               previous[column - 1] + (expected != observed)))
        previous = current
    return previous[-1] / len(reference)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav', type=Path)
    parser.add_argument('reference', type=Path, help='UTF-8 transcript of this actual WAV')
    parser.add_argument('--fixture-kind', choices=('synthetic-speech', 'human-speech'), required=True)
    parser.add_argument('--language', default='en')
    parser.add_argument('--model', default='small')
    parser.add_argument('--device', choices=('auto', 'cpu', 'cuda'), default='cpu')
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--trials', type=int, default=3)
    args = parser.parse_args()
    audio, rate = soundfile.read(args.wav, dtype='float32')
    if rate != 16000 or audio.ndim != 1 or len(audio) < 1600 or args.trials < 1 or args.threads < 1:
        parser.error('Expected mono 16 kHz audio at least 100 ms long, positive trials and threads')
    reference = normalize(args.reference.read_text(encoding='utf-8-sig'))
    if not reference:
        parser.error('The reference transcript must not be blank')
    backend = make_backend({'model': args.model, 'language': args.language, 'device': args.device,
                            'cpu_threads': args.threads, 'local_files_only': True})
    load_seconds = backend.load()
    report = {'fixture_kind': args.fixture_kind, 'model': args.model, 'device': backend.device,
              'compute_type': backend.compute_type, 'device_warning': backend.device_warning,
              'audio_seconds': len(audio) / rate, 'load_seconds': load_seconds, 'trials': []}
    for _ in range(args.trials):
        start = time.perf_counter()
        hypothesis = backend.transcribe(audio, with_prompt=False)
        elapsed = time.perf_counter() - start
        normalized = normalize(hypothesis)
        report['trials'].append({'hypothesis': hypothesis, 'decode_seconds': elapsed,
                                 'rtf': elapsed * rate / len(audio),
                                 'rss_mib': psutil.Process().memory_info().rss / 2**20,
                                 'wer': error_rate(reference.split(), normalized.split()),
                                 'cer': error_rate(reference.replace(' ', ''), normalized.replace(' ', ''))})
    report['digital_silence'] = backend.transcribe(np.zeros(rate * 2, dtype=np.float32))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
