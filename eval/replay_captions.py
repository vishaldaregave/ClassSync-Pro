"""Pace local PCM through the real caption WebSocket and check saved captions."""

import argparse
from collections import Counter
import asyncio
import copy
import hashlib
import json
import math
import os
import re
import sys
import subprocess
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

MAX_CLOUD_SECONDS = 30


def stats(samples):
    if not samples:
        return None
    ordered = sorted(samples)
    return {percentile: round(ordered[math.ceil(len(ordered) * fraction) - 1], 1)
            for percentile, fraction in [('p50', .50), ('p95', .95), ('max', 1)]}


def score_transcript(reference, hypothesis, terms=()):
    reference = normalize(reference)
    hypothesis = normalize(hypothesis)
    words = edit_counts(reference.split(), hypothesis.split())
    ref_chars, hyp_chars = reference.replace(' ', ''), hypothesis.replace(' ', '')
    term_stats = None
    if terms:
        def count(text, term):
            return len(re.findall(r'(?<!\S)' + re.escape(term) + r'(?!\S)', text))

        expected = sum(count(reference, term) for term in terms)
        hits = sum(min(count(reference, term), count(hypothesis, term)) for term in terms)
        false_positives = sum(max(0, count(hypothesis, term) - count(reference, term))
                              for term in terms)
        term_stats = {
            'expected_occurrences': expected,
            'recognized_occurrences': hits,
            'misses': expected - hits,
            'false_positives': false_positives,
            'miss_rate': (expected - hits) / expected if expected else None,
        }
    return {
        'wer': sum(words.values()) / len(reference.split()) if reference else None,
        'word_edits': words,
        'reference_words': len(reference.split()),
        'cer': sum(edit_counts(ref_chars, hyp_chars).values()) / len(ref_chars) if ref_chars else None,
        'technical_terms': term_stats,
    }


def raw_segments(captions):
    """Recover original utterances once even if one utterance became several caption rows."""
    records = {}
    for line in captions:
        segments = line.get('source_segments') or [{
            'start': line['start'], 'end': line['end'], 'raw_text': line.get('raw_segment_text') or line['text'],
        }]
        for item in segments:
            text = item['raw_text']
            key = (item['start'], item['end'], text)
            records.setdefault(key, {'start': item['start'], 'end': item['end'], 'text': text})
    return sorted(records.values(), key=lambda item: (item['start'], item['end']))


def gpu_usage():
    try:
        result = subprocess.run(
            ['nvidia-smi', '--query-gpu=utilization.gpu,memory.used',
             '--format=csv,noheader,nounits'],
            capture_output=True, text=True, check=True, timeout=3)
        return [tuple(map(int, line.strip().split(','))) for line in result.stdout.splitlines()]
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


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
    replay_environment = {
        'RECORDS_DIR': directory,
        'EECLASS_DB_DSN': f'sqlite:///{Path(directory) / "accounts.db"}',
        'ASR_MODE': 'cloud' if args.backend == 'deepgram' else 'offline',
        'STORAGE_BACKEND': 'local',
        'ASR_BACKEND': 'whisper',
        'ASR_DEVICE': args.device,
        'ASR_CPU_THREADS': '4',
        'ASR_CUDA_COMPUTE_TYPE': args.cuda_compute_type,
        'ASR_PREVIEW_MODE': args.preview_mode,
        'HF_HUB_OFFLINE': '1',
        'HF_DATASETS_OFFLINE': '1',
        'LLM_BASE_URL': 'http://127.0.0.1:11434/v1',
        'LLM_PROVIDER': 'ollama',
        'ALLOW_CROSS_BORDER_TRANSFER': 'false',
    }
    previous_environment = {key: os.environ.get(key) for key in replay_environment}
    os.environ.update(replay_environment)
    from backend.service import server as service_server
    from accounts import db

    original_load_config = service_server.load_config
    config = service_server.load_config()
    config['asr']['mode'] = replay_environment['ASR_MODE']
    config['asr']['local_files_only'] = True
    speaker_opt_in = getattr(args, 'speaker_opt_in', False)
    config['speaker']['enabled'] = speaker_opt_in
    if speaker_opt_in and args.backend != 'whisper':
        raise ValueError('Replay speaker clustering is local only')
    if getattr(args, 'glossary', None):
        config['asr']['hotwords'] = args.glossary
    config['asr']['beam_size'] = args.beam_size
    for key, value in (
        ('threshold', args.vad_threshold),
        ('exit_threshold', args.vad_exit_threshold),
        ('min_speech_ms', args.vad_min_speech_ms),
        ('min_silence_ms', args.vad_min_silence_ms),
        ('max_utterance_ms', args.vad_max_utterance_ms),
    ):
        if value is not None:
            config['vad'][key] = value
    if args.terms:
        config['asr']['terms'] = [line.strip() for line in args.terms.read_text(encoding='utf-8-sig').splitlines()
                                  if line.strip()]
    if args.backend == 'deepgram':
        config['asr']['deepgram']['enabled'] = True
        config['asr']['deepgram']['max_audio_seconds'] = MAX_CLOUD_SECONDS
    service_server.load_config = lambda: copy.deepcopy(config)
    server = service_server.App()
    server.loop = asyncio.get_running_loop()
    server.token = 'isolated-replay-token'
    token = server.token
    if speaker_opt_in:
        from privacy import consent
        email = 'benchmark-speaker@example.test'
        token, _ = server.accounts.register(email, 'Isolated Benchmark', 'Benchmark-Isolated-2027!')
        if not consent.record_consent(email, 'voiceprint', True):
            raise RuntimeError('Unable to record consent in the isolated benchmark account')
    events = []
    active = np.flatnonzero(np.abs(pcm.astype('int32')) > 328)
    if not active.size and not getattr(args, 'bounded_scoring', False):
        raise ValueError('No signal above -40 dBFS in speech fixture')
    first_audio = active[0] // 512 * .032 if active.size else 0
    last_audio = (active[-1] // 512 + 1) * .032 if active.size else len(pcm) / 16000
    if args.backend == 'deepgram':
        replay_audio = np.concatenate((
            pcm,
            np.zeros(round(args.gap * 16000), dtype='<i2'),
        ))
        packet_count = math.ceil(len(replay_audio) / 512)
        fixture = replay_audio
        expected_audio_samples = len(replay_audio) * args.repeats
    else:
        packet_count = math.ceil(len(pcm) / 512) + math.ceil(args.gap / .032)
        fixture = np.pad(pcm, (0, packet_count * 512 - len(pcm))).astype('<i2')
        expected_audio_samples = packet_count * 512 * args.repeats
    period = packet_count * .032

    async def until(ws, kind):
        while True:
            event = await ws.receive_json(timeout=40)
            if event['type'] == 'error':
                raise RuntimeError(event['msg'])
            if event['type'] == kind:
                return event

    try:
        async with TestClient(TestServer(server.build())) as client:
            async with client.ws_connect('/ws?cid=bench', headers={'X-Token': token}) as ws:
                await until(ws, 'hello')
                start_request = {'cmd': 'start', 'device': 'browser', 'title': 'Isolated evaluation',
                                 'model': args.model, 'backend': args.backend,
                                 'cloud_authorized': args.backend == 'deepgram',
                                 'translate_from': args.source,
                                 'translate_to': getattr(args, 'translation_target', None) or args.source}
                if args.recognition_language:
                    start_request['recognition_language'] = args.recognition_language
                await ws.send_json(start_request)
                await until(ws, 'started')
                session = server.sessions['bench']['s']
                worker = session.asr
                capture = session.cap
                device = getattr(worker.backend, 'device', None)
                process = psutil.Process()
                process.cpu_percent(interval=None)
                usage_samples = []
                translation_depths = []
                packet_ms = []
                record_timeline = getattr(args, 'timeline', False)

                async def sample_usage():
                    while True:
                        with session._translation_future_lock:
                            translation_depths.append(len(session._translation_futures))
                        usage_samples.append((worker.backlog, process.memory_info().rss,
                                              psutil.virtual_memory().used,
                                              process.cpu_percent(interval=None),
                                              await asyncio.to_thread(gpu_usage)))
                        await asyncio.sleep(.5)


                async def receive():
                    while True:
                        event = await ws.receive_json()
                        events.append((time.perf_counter(), event))
                        if event['type'] == 'stopped':
                            return event
                        if event['type'] == 'error':
                            raise RuntimeError(event['msg'])

                reader = asyncio.create_task(receive())
                monitor = asyncio.create_task(sample_usage())
                generation = asyncio.create_task(generate_probe()) if args.ollama_probe else None
                start = time.perf_counter()
                try:
                    for index in range(args.repeats * packet_count):
                        if reader.done():
                            raise RuntimeError(f"Replay receiver stopped before packet {index}") from reader.exception()
                        await asyncio.sleep(max(0, start + index * .032 - time.perf_counter()))
                        offset = index % packet_count * 512
                        if record_timeline:
                            packet_ms.append(round((time.perf_counter() - start) * 1000, 3))
                        await ws.send_bytes(fixture[offset:offset + 512].tobytes())
                    await ws.send_json({'cmd': 'stop'})
                    stopped = await asyncio.wait_for(reader, timeout=60)
                    ollama = await generation if generation is not None else None
                finally:
                    monitor.cancel()
                    await asyncio.gather(monitor, return_exceptions=True)
                    if not reader.done():
                        reader.cancel()
                        await asyncio.gather(reader, return_exceptions=True)
                    if generation is not None:
                        if not generation.done():
                            generation.cancel()
                        await asyncio.gather(generation, return_exceptions=True)
        lines = [(stamp, event) for stamp, event in events if event['type'] == 'line']
        if args.require_cuda and (device != 'cuda' or getattr(worker.backend, 'device', None) != 'cuda'):
            raise RuntimeError(f'Replay did not stay on CUDA: {worker.backend.device_warning}')
        transcript_path = Path(stopped['dir']) / 'transcript.jsonl'
        saved = ([json.loads(line) for line in transcript_path.read_text(encoding='utf-8').splitlines()]
                 if transcript_path.is_file() else [])
        fields = ('id', 'start', 'end', 'text', 'highlight_spans', 'timing_ms')
        def projection(records):
            return [tuple(record.get(key) for key in fields) for record in records]

        if (not saved and not (args.reference or getattr(args, 'bounded_scoring', False))) or projection(event for _, event in lines) != projection(saved):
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
        if args.reference and not getattr(args, 'bounded_scoring', False):
            reference = ' '.join([normalize(args.reference.read_text(encoding='utf-8-sig'))] * args.repeats)
            if not reference:
                raise ValueError('Reference transcript must not be blank')
            caption = ' '.join(line['text'] for line in saved)
            raw_caption = ' '.join(item['text'] for item in raw_segments(saved))
            terms = [normalize(term) for term in config['asr'].get('terms', [])]
            terms = sorted(set(term for term in terms if term))
            raw_score = score_transcript(reference, raw_caption, terms)
            post_score = score_transcript(reference, caption, terms)
            accuracy = {
                'raw_asr': raw_score,
                'post_processing': post_score,
                'wer': post_score['wer'],
                'word_edits': post_score['word_edits'],
                'reference_words': post_score['reference_words'],
                'caption': caption,
                'raw_caption': raw_caption,
                'cer': post_score['cer'],
            }
        backend = worker.backend
        gpu_samples = [gpu for sample in usage_samples for gpu in (sample[4] or [])]
        cloud_stream = session.sasr if session.sasr and args.backend == 'deepgram' else None
        signatures = set()
        duplicate_captions = 0
        for line in saved:
            signature = (round(float(line.get('start', 0) or 0), 2),
                         round(float(line.get('end', 0) or 0), 2),
                         normalize(str(line.get('text', ''))))
            if signature in signatures:
                duplicate_captions += 1
            signatures.add(signature)
        timeline = {}
        translated = Path(stopped['dir']) / 'translation_status.json'
        statuses = json.loads(translated.read_text(encoding='utf-8')) if translated.is_file() else {}
        translations_path = Path(stopped['dir']) / 'translations.json'
        translations = json.loads(translations_path.read_text(encoding='utf-8')) if translations_path.is_file() else {}
        status_counts = Counter(value['status'] for key, value in statuses.items() if key not in translations)
        if translations:
            status_counts['ready'] = len(translations)
        final_delivered = {event['id']: stamp for stamp, event in lines}
        translation_ms = [(stamp - final_delivered[event['id']]) * 1000 for stamp, event in events
                          if event['type'] == 'line_translation' and event['id'] in final_delivered]
        if record_timeline:
            timeline = {
                'annotations_clock': 'pcm_sample_time',
                'packet_samples': 512,
                'sent_packet_ms': packet_ms,
                'translations': translations,
                'translation_statuses': statuses,
                'finals': [{**line, 'delivered_ms': round((stamp - start) * 1000, 3)}
                           for (stamp, _), line in zip(lines, saved)],
                'interim_ms': [round((stamp - start) * 1000, 3) for stamp, event in events
                               if event['type'] == 'partial' and event.get('text', '').strip()],
            }
        return {'requested_backend': args.backend, 'active_provider': session.active_provider,
                'device_at_start': device, 'device_at_end': getattr(backend, 'device', None),
                'compute_type_at_end': getattr(backend, 'compute_type', None),
                'beam_size': args.beam_size,
                'vad_config': {key: config['vad'].get(key) for key in (
                    'threshold', 'exit_threshold', 'min_speech_ms', 'min_silence_ms',
                    'max_utterance_ms', 'pad_ms')},
                'device_warning': getattr(backend, 'device_warning', None),
                'preview_mode': args.preview_mode, 'repeats': args.repeats, 'clip_seconds': len(pcm) / 16000,
                'recognition_language': worker.cfg.get('language'), 'accuracy': accuracy,
                'captions': len(lines), 'saved_captions': len(saved),
                'client_delivered_caption_events': len(lines),
                'caption_pipeline': session.caption_pipeline_snapshot(),
                'duplicate_caption_segments': duplicate_captions,
                'asr_overload_drops': worker.overloaded,
                'capture_overflow_frames': capture.overflow_count,
                'capture_expected_samples': expected_audio_samples,
                'capture_received_samples': getattr(capture, 'input_samples', 0),
                'capture_sample_delta': getattr(capture, 'input_samples', 0) - expected_audio_samples,
                'capture_lost_samples': max(
                    0, expected_audio_samples - getattr(capture, 'input_samples', 0)),
                'capture_extra_samples': max(
                    0, getattr(capture, 'input_samples', 0) - expected_audio_samples),
                'capture_dropped_samples': getattr(capture, 'dropped_samples', 0),
                'vad_audio': ({
                    'input_samples': session.seg.input_samples,
                    'emitted_samples': session.seg.emitted_samples,
                    'rejected_samples': session.seg.rejected_samples,
                    'trimmed_samples': session.seg.trimmed_samples,
                } if session.seg is not None else None),
                'sampled_max_asr_queue_depth': max((sample[0] for sample in usage_samples), default=None),
                'sampled_peak_replay_rss_mib': round(max((sample[1] for sample in usage_samples), default=process.memory_info().rss) / 2**20, 1),
                'sampled_peak_system_used_mib': round(max((sample[2] for sample in usage_samples), default=psutil.virtual_memory().used) / 2**20, 1),
                'sampled_peak_process_cpu_percent': max((sample[3] for sample in usage_samples), default=None),
                'sampled_peak_gpu_utilization_percent': max((sample[0] for sample in gpu_samples), default=None),
                'sampled_peak_gpu_memory_mib': max((sample[1] for sample in gpu_samples), default=None),
                'deepgram_audio_submitted_seconds': (
                    round(cloud_stream.provider_audio_submitted_bytes / 32000, 3) if cloud_stream else None),
                'deepgram_audio_sent_seconds': (
                    round(cloud_stream.provider_audio_sent_bytes / 32000, 3) if cloud_stream else None),
                'deepgram_final_state': cloud_stream.provider_final_state if cloud_stream else None,
                'deepgram_final_error': cloud_stream.provider_final_error if cloud_stream else None,
                'deepgram_diagnostics': cloud_stream.provider_diagnostics if cloud_stream else None,
                'deepgram_provider_speaker_ids': sorted({
                    int(speaker) for line in saved for speaker in line.get('asr_speakers', [])
                    if isinstance(speaker, (int, float))}),
                'ollama_probe': ollama,
                'partial_samples': len(partial_ms), 'onset_to_first_partial_ws_ms': stats(partial_ms),
                'final_samples': len(finalize_ms), 'signal_end_to_last_caption_ws_ms': stats(finalize_ms),
                'timing_ms': timings,
                'lines_with_highlights': sum(bool(line.get('highlight_spans')) for line in saved),
                'resource_sample_count': len(usage_samples),
                'speaker_clustering_enabled': session.spk.enabled,
                'translation': {
                    'target': getattr(args, 'translation_target', None),
                    'final_status_counts': dict(status_counts),
                    'caption_to_translation_ws_ms': stats(translation_ms),
                    'sampled_max_outstanding': max(translation_depths, default=None),
                },
                **({'timeline': timeline} if record_timeline else {})}
    finally:
        service_server.load_config = original_load_config
        for key, value in previous_environment.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        db.reset_db_connection()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wav', type=Path)
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    parser.add_argument('--model', default='small')
    parser.add_argument('--cuda-compute-type', choices=('int8_float16', 'float16'), default='int8_float16')
    parser.add_argument('--require-cuda', action='store_true')
    parser.add_argument('--source', choices=('en', 'hi', 'mr'), default='en')
    parser.add_argument('--recognition-language', choices=('classroom', 'en', 'en-IN', 'hi', 'mr', 'mixed'))
    parser.add_argument('--reference', type=Path, help='Score persisted captions against a matching UTF-8 reference')
    parser.add_argument('--preview-mode', choices=('auto', 'adaptive', 'on', 'off'), default='auto')
    parser.add_argument('--beam-size', type=int, default=2)
    parser.add_argument('--vad-threshold', type=float)
    parser.add_argument('--vad-exit-threshold', type=float)
    parser.add_argument('--vad-min-speech-ms', type=int)
    parser.add_argument('--vad-min-silence-ms', type=int)
    parser.add_argument('--vad-max-utterance-ms', type=int)
    parser.add_argument('--terms', type=Path, help='UTF-8 expected technical terms, one term per line')
    parser.add_argument('--backend', choices=('whisper', 'deepgram'), default='whisper')
    parser.add_argument('--authorize-cloud', action='store_true',
                        help='Required for a Deepgram replay; sends fixture audio to the configured region')
    parser.add_argument('--repeats', type=int, default=3)
    parser.add_argument('--gap', type=float, default=4.0)
    parser.add_argument('--output', type=Path, help='Write raw JSON to a new private artifact')
    parser.add_argument('--expected-sha256', help='Refuse to replay audio whose file hash differs')
    parser.add_argument('--expected-sent-samples', type=int, help='Refuse a cloud replay with a different sample budget')
    parser.add_argument('--timeline', action='store_true', help='Include private timestamped caption and packet traces')
    parser.add_argument('--ollama-probe', action='store_true', help='Overlap local generation from a fixed synthetic prompt')
    args = parser.parse_args()
    digest = None
    if args.expected_sha256 or args.timeline:
        with args.wav.open("rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        if args.expected_sha256 and digest != args.expected_sha256:
            parser.error('The fixture SHA-256 does not match the approved file')
    if args.expected_sent_samples is not None and args.backend != 'deepgram':
        parser.error('--expected-sent-samples is only valid for Deepgram')
    if args.output and (args.output.exists() or not args.output.parent.is_dir()):
        parser.error('Output must be a new file in an existing directory')
    samples, rate = soundfile.read(args.wav, dtype='float32')
    if (rate != 16000 or samples.ndim != 1 or not samples.size or args.repeats < 1
            or args.gap < 1 or not 1 <= args.beam_size <= 10):
        parser.error('Expected mono 16 kHz PCM, positive repeats, and at least 1 second of silence between repeats')
    if (args.vad_threshold is not None and not 0 <= args.vad_threshold <= 1
            or args.vad_exit_threshold is not None and not 0 <= args.vad_exit_threshold <= 1
            or any(value is not None and value < 1 for value in (
                args.vad_min_speech_ms, args.vad_min_silence_ms, args.vad_max_utterance_ms))):
        parser.error('VAD thresholds must be in [0,1] and durations must be positive')
    if not np.isfinite(samples).all():
        parser.error('Audio contains invalid samples')
    if args.backend == 'deepgram':
        if not args.authorize_cloud:
            parser.error('Deepgram replay requires --authorize-cloud')
        if args.repeats != 1:
            parser.error('Deepgram replay is limited to one pass')
        sent_samples = len(samples) + round(args.gap * 16000)
        if args.expected_sent_samples is not None and args.expected_sent_samples != sent_samples:
            parser.error('The replay sample budget does not match the approved duration')
        sent_seconds = sent_samples / 16000
        if sent_seconds > MAX_CLOUD_SECONDS:
            parser.error(f'Deepgram replay audio is capped at {MAX_CLOUD_SECONDS} seconds')
    elif args.authorize_cloud:
        parser.error('--authorize-cloud is only valid with --backend deepgram')
    if args.require_cuda and args.backend == 'deepgram':
        parser.error('CUDA requirements apply only to local Faster-Whisper replays')
    pcm = np.rint(np.clip(samples * 32768, -32768, 32767)).astype('<i2')
    with tempfile.TemporaryDirectory(prefix='classsync-replay-', ignore_cleanup_errors=True) as directory:
        result = asyncio.run(replay(args, pcm, directory))
        if args.timeline:
            result["audio_sha256"] = digest
            result["provider"] = args.backend
        if args.output:
            with args.output.open('x', encoding='utf-8') as handle:
                json.dump(result, handle, indent=2, ensure_ascii=False)
                handle.write('\n')
        else:
            print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
