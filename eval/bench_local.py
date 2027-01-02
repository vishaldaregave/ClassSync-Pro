"""Measure local Whisper decode on a supplied 16 kHz mono WAV and reference."""

import argparse
import json
import subprocess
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
    counts = edit_counts(reference, output)
    return sum(counts.values()) / len(reference) if reference else None


def edit_counts(reference, output):
    previous = [(0, 0, index) for index in range(len(output) + 1)]
    for row, expected in enumerate(reference, 1):
        current = [(0, row, 0)]
        for column, observed in enumerate(output, 1):
            sub, delete, insert = previous[column - 1]
            above = previous[column]
            left = current[-1]
            current.append(min(((sub + (expected != observed), delete, insert),
                                (above[0], above[1] + 1, above[2]),
                                (left[0], left[1], left[2] + 1)), key=sum))
        previous = current
    return dict(zip(('substitutions', 'deletions', 'insertions'), previous[-1]))


def gpu_used_mib():
    try:
        query = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                               capture_output=True, text=True, check=True, timeout=3)
        return [int(value.strip()) for value in query.stdout.splitlines()]
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav', type=Path)
    parser.add_argument('reference', type=Path, help='UTF-8 transcript of this actual WAV')
    parser.add_argument('--fixture-kind', choices=('synthetic-speech', 'human-speech'), required=True)
    parser.add_argument('--language', default='en')
    parser.add_argument('--model', default='small')
    parser.add_argument('--device', choices=('auto', 'cpu', 'cuda'), default='cpu')
    parser.add_argument('--cuda-compute-type', choices=('int8_float16', 'float16'), default='int8_float16')
    parser.add_argument('--require-cuda', action='store_true')
    parser.add_argument('--terms', type=Path, help='UTF-8 text, one expected term per line')
    parser.add_argument('--threads', type=int, default=4)
    parser.add_argument('--beam-size', type=int, default=2)
    parser.add_argument('--trials', type=int, default=3)
    args = parser.parse_args()
    audio, rate = soundfile.read(args.wav, dtype='float32')
    if (rate != 16000 or audio.ndim != 1 or len(audio) < 1600 or args.trials < 1
            or args.threads < 1 or not 1 <= args.beam_size <= 10):
        parser.error('Expected mono 16 kHz audio at least 100 ms long, positive trials, threads, and beam size 1-10')
    reference = normalize(args.reference.read_text(encoding='utf-8-sig'))
    if not reference:
        parser.error('The reference transcript must not be blank')
    terms = [normalize(term) for term in args.terms.read_text(encoding='utf-8-sig').splitlines()] if args.terms else []
    terms = sorted(set(filter(None, terms)))
    count = lambda text, term: len(re.findall(r'(?<!\S)' + re.escape(term) + r'(?!\S)', text))
    expected_terms = sum(count(reference, term) for term in terms)
    backend = make_backend({'model': args.model, 'language': args.language, 'device': args.device,
                            'cuda_compute_type': args.cuda_compute_type,
                            'cpu_threads': args.threads, 'local_files_only': True,
                            'beam_size': args.beam_size})
    vram_before = gpu_used_mib()
    load_seconds = backend.load()
    if args.require_cuda and backend.device != 'cuda':
        parser.exit(2, f'CUDA not verified: {backend.device_warning}\n')
    report = {'fixture_kind': args.fixture_kind, 'model': args.model, 'device': backend.device,
              'compute_type': backend.compute_type, 'device_warning': backend.device_warning,
              'audio_seconds': len(audio) / rate, 'load_seconds': load_seconds, 'trials': [],
              'whole_gpu_mib_before_load': vram_before, 'language': args.language, 'cpu_threads': args.threads}
    report['beam_size'] = args.beam_size
    process = psutil.Process()
    for _ in range(args.trials):
        cpu_before = sum(process.cpu_times()[:2])
        start = time.perf_counter()
        hypothesis = backend.transcribe(audio, with_prompt=False)
        elapsed = time.perf_counter() - start
        normalized = normalize(hypothesis)
        if args.require_cuda and backend.device != 'cuda':
            parser.exit(2, f'CUDA transcription failed: {backend.device_warning}\n')
        missed = sum(max(0, count(reference, term) - count(normalized, term)) for term in terms)
        report['trials'].append({'hypothesis': hypothesis, 'decode_seconds': elapsed,
                                 'device': backend.device, 'compute_type': backend.compute_type,
                                 'rtf': elapsed * rate / len(audio),
                                 'rss_mib': process.memory_info().rss / 2**20,
                                 'process_cpu_percent_one_core': 100 * (sum(process.cpu_times()[:2]) - cpu_before) / elapsed,
                                 'whole_gpu_mib_after_decode': gpu_used_mib(),
                                 'word_edits': edit_counts(reference.split(), normalized.split()),
                                 'technical_term_miss_rate': missed / expected_terms if expected_terms else None,
                                 'wer': error_rate(reference.split(), normalized.split()),
                                 'cer': error_rate(reference.replace(' ', ''), normalized.replace(' ', ''))})
    report['digital_silence'] = backend.transcribe(np.zeros(rate * 2, dtype=np.float32))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
