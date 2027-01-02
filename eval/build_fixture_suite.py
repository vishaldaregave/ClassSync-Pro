"""Build small, deterministic, non-sensitive ASR fixtures outside the repository."""

import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import subprocess
import urllib.parse
from urllib.request import urlopen

import numpy as np
import soundfile
from scipy.signal import resample_poly


SAMPLE_RATE = 16000
HINDI_ROWS = {
    0: (1602, "eaf505bbf7f4ce5543af9242678b0a992f11d933a4878685b7bbfd817c4e422d"),
    1: (1601, "f9910565cad24bb9a7a3129d1e6a171393fd041d339f961c8233ba0bd1276fef"),
}
ENGLISH_ROW = (1548, "048169439c0328b758349af74aeb54a82a7a476e309709eb791dced06db25d48")
ROWS_ENDPOINT = "https://datasets-server.huggingface.co/rows"


def fetch_fleurs(config, index, expected):
    identifier, expected_hash = expected
    query = urllib.parse.urlencode({
        "dataset": "google/fleurs",
        "config": config,
        "split": "validation",
        "offset": index,
        "length": 1,
    })
    with urlopen(f"{ROWS_ENDPOINT}?{query}", timeout=30) as response:
        rows = json.load(response)["rows"]
    if len(rows) != 1 or rows[0]["row"]["id"] != identifier:
        raise ValueError(f"Unexpected FLEURS {config} row {index}")
    row = rows[0]["row"]
    if not row.get("raw_transcription", "").strip():
        raise ValueError(f"FLEURS {config} row {index} has no reference transcript")
    with urlopen(row["audio"][0]["src"], timeout=30) as response:
        payload = response.read(2 * 1024 * 1024)
    digest = hashlib.sha256(payload).hexdigest()
    if digest != expected_hash:
        raise ValueError(f"FLEURS {config} row {index} WAV checksum mismatch")
    audio, rate = soundfile.read(io.BytesIO(payload), dtype="float32")
    if rate != SAMPLE_RATE or audio.ndim != 1 or not audio.size:
        raise ValueError(f"FLEURS {config} row {index} is not mono 16 kHz speech")
    return audio, row["raw_transcription"].strip(), {
        "dataset": "google/fleurs",
        "config": config,
        "split": "validation",
        "row_index": index,
        "row_id": identifier,
        "sha256": digest,
        "license": "CC BY 4.0",
    }


def read_local_speech(wav_path, text_path):
    audio, rate = soundfile.read(wav_path, dtype="float32")
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    if rate != SAMPLE_RATE:
        divisor = math.gcd(rate, SAMPLE_RATE)
        audio = resample_poly(audio, SAMPLE_RATE // divisor, rate // divisor).astype(np.float32)
    text = text_path.read_text(encoding="utf-8-sig").strip()
    if not audio.size or not text:
        raise ValueError(f"Empty synthetic fixture source: {wav_path}")
    return audio, text


def save_fixture(output, manifest, name, audio, reference, source, condition, **metadata):
    audio = np.asarray(audio, dtype=np.float32)
    if audio.ndim != 1 or not audio.size or not np.isfinite(audio).all():
        raise ValueError(f"Fixture {name} must be finite, non-empty mono audio")
    audio = np.clip(audio, -1.0, 1.0)
    wav_path = output / f"{name}.wav"
    text_path = output / f"{name}.txt"
    soundfile.write(wav_path, audio, SAMPLE_RATE, subtype="PCM_16")
    text_path.write_text(reference.rstrip() + "\n", encoding="utf-8")
    manifest.append({
        "name": name,
        "wav": wav_path.name,
        "reference": text_path.name,
        "sha256": hashlib.sha256(wav_path.read_bytes()).hexdigest(),
        "duration_seconds": round(len(audio) / SAMPLE_RATE, 4),
        "peak": round(float(np.abs(audio).max()), 6),
        "condition": condition,
        "source": source,
        **metadata,
    })
    return audio


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New output directory, preferably under the system temp folder")
    parser.add_argument("--tie-audio", type=Path, help="Authorized Technical Indian English WAV sample")
    parser.add_argument("--tie-reference", type=Path, help="Verified UTF-8 transcript for --tie-audio")
    parser.add_argument("--tie-license", help="License or dataset access authorization for --tie-audio")
    args = parser.parse_args()
    if any((args.tie_audio, args.tie_reference, args.tie_license)) and not all(
        (args.tie_audio, args.tie_reference, args.tie_license)
    ):
        parser.error("--tie-audio, --tie-reference, and --tie-license must be provided together")
    if args.output.exists():
        parser.error("Output directory must not already exist")
    if args.tie_license and not args.tie_license.strip():
        parser.error("--tie-license must identify the authorization or license")

    args.output.mkdir(parents=True)
    sources = args.output / "sources"
    sources.mkdir()
    sapi_sources = sources / "sapi"
    if os.name != "nt":
        parser.error("SAPI source generation currently requires Windows")
    script = Path(__file__).with_name("generate_sapi_fixture_sources.ps1")
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
         "-OutputDirectory", str(sapi_sources)],
        check=True, capture_output=True, text=True,
    )

    english, english_ref, english_source = fetch_fleurs("en_us", 0, ENGLISH_ROW)
    hindi = [fetch_fleurs("hi_in", index, expected) for index, expected in HINDI_ROWS.items()]
    fixture_dir = args.output / "fixtures"
    fixture_dir.mkdir()
    manifest = []

    save_fixture(fixture_dir, manifest, "clean_english_fleurs", english, english_ref,
                 english_source, "clean English read speech")
    hindi_audio, hindi_ref, hindi_source = hindi[0]
    save_fixture(fixture_dir, manifest, "clean_hindi_fleurs", hindi_audio, hindi_ref,
                 hindi_source, "clean Hindi read speech")

    silence = np.zeros(round(0.5 * SAMPLE_RATE), dtype=np.float32)
    switched = np.concatenate([english, silence, hindi_audio])
    save_fixture(fixture_dir, manifest, "en_hi_spliced_code_switch", switched,
                 f"{english_ref} {hindi_ref}", [english_source, hindi_source],
                 "synthetic cross-language splice; not natural code-switching speech")

    rng = np.random.default_rng(20270102)
    noise = rng.standard_normal(len(english)).astype(np.float32)
    signal_rms = float(np.sqrt(np.mean(english ** 2)))
    noise_rms = float(np.sqrt(np.mean(noise ** 2)))
    noisy = english + noise * (signal_rms / (noise_rms * 10 ** (10 / 20)))
    save_fixture(fixture_dir, manifest, "english_plus_seeded_noise_10db", noisy, english_ref,
                 english_source, "seeded white-noise mixture at nominal 10 dB SNR",
                 random_seed=20270102, signal_to_noise_db=10)

    tech_audio, tech_ref = read_local_speech(
        sapi_sources / "technical-lecture.wav", sapi_sources / "technical-lecture.txt")
    save_fixture(fixture_dir, manifest, "synthetic_technical_lecture_en_us", tech_audio, tech_ref,
                 {"engine": "Windows SAPI", "voice": "Microsoft David Desktop"},
                 "synthetic English technical speech; not Indian-accented or classroom speech")

    speaker_a, text_a = read_local_speech(sapi_sources / "speaker-a.wav", sapi_sources / "speaker-a.txt")
    speaker_b, text_b = read_local_speech(sapi_sources / "speaker-b.wav", sapi_sources / "speaker-b.txt")
    speaker_gap = np.zeros(round(0.35 * SAMPLE_RATE), dtype=np.float32)
    speaker_mix = np.concatenate([speaker_a, speaker_gap, speaker_b])
    save_fixture(
        fixture_dir, manifest, "synthetic_two_speaker_sequence", speaker_mix,
        f"{text_a} {text_b}",
        {"engine": "Windows SAPI", "voices": ["Microsoft David Desktop", "Microsoft Zira Desktop"]},
        "synthetic sequential speakers; no overlap; not a classroom diarization benchmark",
        speaker_turns=[
            {"speaker": "A", "start": 0.0, "end": round(len(speaker_a) / SAMPLE_RATE, 4)},
            {"speaker": "B", "start": round((len(speaker_a) + len(speaker_gap)) / SAMPLE_RATE, 4),
             "end": round(len(speaker_mix) / SAMPLE_RATE, 4)},
        ],
    )

    network_scenario = {
        "fixture": "clean_hindi_fleurs",
        "audio_sha256": manifest[1]["sha256"],
        "inject_disconnect_after_sample": len(hindi_audio) // 2,
        "retry_cloud": False,
        "expected_behavior": "replay the bounded unsent tail once into Faster-Whisper",
    }
    (args.output / "network_interruption.json").write_text(
        json.dumps(network_scenario, indent=2) + "\n", encoding="utf-8")

    if args.tie_audio:
        tie_audio, tie_rate = soundfile.read(args.tie_audio, dtype="float32")
        if tie_audio.ndim == 2:
            tie_audio = tie_audio.mean(axis=1)
        if tie_rate != SAMPLE_RATE:
            divisor = math.gcd(tie_rate, SAMPLE_RATE)
            tie_audio = resample_poly(tie_audio, SAMPLE_RATE // divisor, tie_rate // divisor)
        save_fixture(
            fixture_dir, manifest, "indian_english_technical_authorized",
            tie_audio, args.tie_reference.read_text(encoding="utf-8-sig").strip(),
            {"source": str(args.tie_audio), "license_or_authorization": args.tie_license},
            "authorized human Indian-English technical speech",
        )

    (args.output / "technical_terms.txt").write_text(
        "cache hit ratio\npage faults\nresident set size\n", encoding="utf-8")
    missing = [] if args.tie_audio else ["Indian-accented technical lecture (requires an authorized TIE subset)"]
    (args.output / "manifest.json").write_text(json.dumps({
        "sample_rate_hz": SAMPLE_RATE,
        "channels": 1,
        "corpus_license": "Google FLEURS source clips: CC BY 4.0",
        "fixtures": manifest,
        "unavailable_categories": missing,
        "notes": [
            "All audio is generated locally from public FLEURS speech and local SAPI voices.",
            "FLEURS references are copied from checksum-verified dataset rows.",
            "Code-switch, noise and speaker fixtures are controlled stress probes, not natural classroom recordings.",
            "No generated fixture contains student or teacher recordings.",
        ],
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(args.output), "fixtures": len(manifest),
                      "unavailable_categories": missing}, ensure_ascii=False))


if __name__ == "__main__":
    main()
