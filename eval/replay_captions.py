"""Pace local PCM through the real caption WebSocket and check saved captions."""

import argparse
import asyncio
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import psutil
import soundfile
from aiohttp import ClientSession, ClientTimeout
from aiohttp.test_utils import TestClient, TestServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.bench_local import edit_counts, normalize


def stats(samples):
    if not samples:
        return None
    ordered = sorted(samples)
    return {percentile: round(ordered[math.ceil(len(ordered) * fraction) - 1], 1)
            for percentile, fraction in [('p50', .50), ('p95', .95), ('max', 1)]}


async def generate_probe():
    started = time.perf_counter()
    payload = {'model': 'qwen2.5:3b', 'stream': False,
               'prompt': 'Explain why CPU caches improve average memory access time in 150 words.',
               'options': {'num_predict': 180}, 'think': False}
    async with ClientSession(timeout=ClientTimeout(total=120)) as client:
        async with client.post('http://127.0.0.1:11434/api/generate', json=payload) as response:
            response.raise_for_status()
            data = await response.json()
    if not data.get('done') or not str(data.get('response', '')).strip():
        raise RuntimeError('Ollama did not complete the generation probe')
    return {'model': data.get('model'), 'ms': round((time.perf_counter() - started) * 1000, 1),
            'generated_tokens': data.get('eval_count')}


async def replay(args, pcm, directory):
    os.environ.update(RECORDS_DIR=directory, EECLASS_DB_DSN=f'sqlite:///{Path(directory) / "accounts.db"}',
                      ASR_BACKEND='whisper', ASR_DEVICE=args.device, ASR_CPU_THREADS='4',
                      ASR_CUDA_COMPUTE_TYPE=args.cuda_compute_type,
                      ASR_PREVIEW_MODE=args.preview_mode, HF_HUB_OFFLINE='1', LLM_PROVIDER='ollama',
                      ALLOW_CROSS_BORDER_TRANSFER='false')
    from backend.service.server import App
    from accounts import db

    server = App()
    server.loop = asyncio.get_running_loop()
    server.token = 'isolated-replay-token'
    events = []
    active = np.flatnonzero(np.abs(pcm.astype('int32')) > 328)
    if not active.size:
        raise ValueError('No signal above -40 dBFS in speech fixture')
    first_audio = active[0] // 512 * .032
    last_audio = (active[-1] // 512 + 1) * .032
    packet_count = math.ceil(len(pcm) / 512) + math.ceil(args.gap / .032)
    period = packet_count * .032
    fixture = np.pad(pcm, (0, packet_count * 512 - len(pcm))).astype('<i2')

    async def until(ws, kind):
        while True:
            event = await ws.receive_json(timeout=40)
            if event['type'] == 'error':
                raise RuntimeError(event['msg'])
            if event['type'] == kind:
                return event

    try:
        async with TestClient(TestServer(server.build())) as client:
            async with client.ws_connect('/ws?cid=bench', headers={'X-Token': server.token}) as ws:
                await until(ws, 'hello')
                start_request = {'cmd': 'start', 'device': 'browser', 'title': 'Isolated evaluation',
                                 'model': args.model, 'translate_from': args.source, 'translate_to': args.source}
                if args.recognition_language:
                    start_request['recognition_language'] = args.recognition_language
                await ws.send_json(start_request)
                await until(ws, 'started')
                session = server.sessions['bench']['s']
                worker = session.asr
                capture = session.cap
                device = worker.backend.device
                process = psutil.Process()
                usage_samples = []

                async def receive():
                    while True:
                        event = await ws.receive_json(timeout=40)
                        events.append((time.perf_counter(), event))
                        if event['type'] == 'stopped':
                            return event
                        if event['type'] == 'error':
                            raise RuntimeError(event['msg'])

                reader = asyncio.create_task(receive())
                generation = asyncio.create_task(generate_probe()) if args.ollama_probe else None
                start = time.perf_counter()
                try:
                    for index in range(args.repeats * packet_count):
                        await asyncio.sleep(max(0, start + index * .032 - time.perf_counter()))
                        offset = index % packet_count * 512
                        await ws.send_bytes(fixture[offset:offset + 512].tobytes())
                        if index % 8 == 0:
                            usage_samples.append((worker.backlog, process.memory_info().rss,
                                                  psutil.virtual_memory().used))
                    await ws.send_json({'cmd': 'stop'})
                    stopped = await reader
                    ollama = await generation if generation is not None else None
                finally:
                    if not reader.done():
                        reader.cancel()
                        await asyncio.gather(reader, return_exceptions=True)
                    if generation is not None:
                        if not generation.done():
                            generation.cancel()
                        await asyncio.gather(generation, return_exceptions=True)
        lines = [(stamp, event) for stamp, event in events if event['type'] == 'line']
        if args.require_cuda and (device != 'cuda' or worker.backend.device != 'cuda'):
            raise RuntimeError(f'Replay did not stay on CUDA: {worker.backend.device_warning}')
        transcript_path = Path(stopped['dir']) / 'transcript.jsonl'
        saved = ([json.loads(line) for line in transcript_path.read_text(encoding='utf-8').splitlines()]
                 if transcript_path.is_file() else [])
        fields = ('id', 'start', 'end', 'text', 'highlight_spans', 'timing_ms')
        def projection(records):
            return [tuple(record.get(key) for key in fields) for record in records]

        if (not saved and not args.reference) or projection(event for _, event in lines) != projection(saved):
            raise RuntimeError(f'Live/persisted caption mismatch: {len(lines)} live, {len(saved)} saved')
        if any(left['start'] > right['start'] or left['id'] >= right['id'] for left, right in zip(saved, saved[1:])):
            raise RuntimeError('Caption order or identifiers are invalid')
        partial_ms, finalize_ms = [], []
        for index in range(args.repeats):
            offset = index * period
            onset, end = start + offset + first_audio, start + offset + last_audio
            boundary = start + offset + period
            previews = [stamp for stamp, event in events if event['type'] == 'partial'
                        and event.get('text', '').strip() and onset <= stamp < boundary]
            finals = [stamp for stamp, event in lines if offset <= (event['start'] + event['end']) / 2 < offset + period]
            if previews:
                partial_ms.append((previews[0] - onset) * 1000)
            if finals and max(finals) >= end:
                finalize_ms.append((max(finals) - end) * 1000)
        stages = ('vad_buffered_audio', 'speaker', 'asr_queue', 'asr_decode_and_clean', 'text_correction', 'highlight')
        timings = {stage: stats([line['timing_ms'][stage] for line in saved if stage in line.get('timing_ms', {})])
                   for stage in stages}
        accuracy = None
        if args.reference:
            reference = ' '.join([normalize(args.reference.read_text(encoding='utf-8-sig'))] * args.repeats)
            if not reference:
                raise ValueError('Reference transcript must not be blank')
            caption = ' '.join(line['text'] for line in saved)
            hypothesis = normalize(caption)
            words = edit_counts(reference.split(), hypothesis.split())
            ref_chars, hyp_chars = reference.replace(' ', ''), hypothesis.replace(' ', '')
            accuracy = {'wer': sum(words.values()) / len(reference.split()), 'word_edits': words,
                        'reference_words': len(reference.split()), 'caption': caption,
                        'cer': sum(edit_counts(ref_chars, hyp_chars).values()) / len(ref_chars)}
        return {'device_at_start': device, 'device_at_end': worker.backend.device,
                'compute_type_at_end': worker.backend.compute_type, 'device_warning': worker.backend.device_warning,
                'preview_mode': args.preview_mode, 'repeats': args.repeats, 'clip_seconds': len(pcm) / 16000,
                'recognition_language': worker.cfg.get('language'), 'accuracy': accuracy,
                'captions': len(lines), 'saved_captions': len(saved),
                'asr_overload_drops': worker.overloaded,
                'capture_overflow_frames': capture.overflow_count,
                'sampled_max_asr_queue_depth': max(sample[0] for sample in usage_samples),
                'sampled_peak_replay_rss_mib': round(max(sample[1] for sample in usage_samples) / 2**20, 1),
                'sampled_peak_system_used_mib': round(max(sample[2] for sample in usage_samples) / 2**20, 1),
                'ollama_probe': ollama,
                'partial_samples': len(partial_ms), 'onset_to_first_partial_ws_ms': stats(partial_ms),
                'final_samples': len(finalize_ms), 'signal_end_to_last_caption_ws_ms': stats(finalize_ms),
                'timing_ms': timings,
                'lines_with_highlights': sum(bool(line.get('highlight_spans')) for line in saved)}
    finally:
        db.reset_db_connection()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    parser.add_argument('--model', default='small')
    parser.add_argument('--cuda-compute-type', choices=('int8_float16', 'float16'), default='int8_float16')
    parser.add_argument('--require-cuda', action='store_true')
    parser.add_argument('--source', choices=('en', 'hi', 'mr'), default='en')
    parser.add_argument('--recognition-language', choices=('classroom', 'en', 'hi', 'mr'))
    parser.add_argument('--reference', type=Path, help='Score persisted captions against a matching UTF-8 reference')
    parser.add_argument('--preview-mode', choices=('auto', 'adaptive', 'on', 'off'), default='auto')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--gap', type=float, default=4.0)
    parser.add_argument('--ollama-probe', action='store_true', help='Overlap local generation from a fixed synthetic prompt')
    args = parser.parse_args()
    samples, rate = soundfile.read(args.wav, dtype='float32')
    if rate != 16000 or samples.ndim != 1 or not samples.size or args.repeats < 1 or args.gap < 1:
        parser.error('Expected mono 16 kHz PCM, positive repeats, and at least 1 second of silence between repeats')
    if not np.isfinite(samples).all():
        parser.error('Audio contains invalid samples')
    pcm = np.rint(np.clip(samples * 32768, -32768, 32767)).astype('<i2')
    with tempfile.TemporaryDirectory(prefix='classsync-replay-', ignore_cleanup_errors=True) as directory:
        print(json.dumps(asyncio.run(replay(args, pcm, directory)), indent=2))


if __name__ == '__main__':
    main()
