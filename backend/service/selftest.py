# -*- coding: utf-8 -*-
"""Offline self-test: take an audio file as the \"microphone input\" and run the whole pipeline once.

Verifies that VAD segmentation, speaker clustering, recognition, key-point marking, and paragraph logic all work,
without needing a mic or Word. Run this first after installation to save a lot of troubleshooting time.

Usage:
    python selftest.py <audio-file> [--seconds 120]
"""
import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vad import Segmenter, FRAME
from speaker import SpeakerID
from highlight import Highlighter
from asr import ASRWorker

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--model", default=None)
    ap.add_argument("--backend", default=None,
                    help="whisper | sensevoice | funasr | zipformer (defaults to config.json setting)")
    args = ap.parse_args()

    with open(os.path.join(HERE, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    if args.model:
        cfg["asr"]["model"] = args.model
    if args.backend:
        cfg["asr"]["backend"] = args.backend

    print("=" * 60)
    print("1) Decode audio")
    from faster_whisper.audio import decode_audio
    audio = decode_audio(args.audio, sampling_rate=16000)
    audio = audio[:int(args.seconds * 16000)]
    print(f"   {len(audio)/16000:.0f} seconds")

    print("2) Initialize components")
    seg = Segmenter(cfg)
    print("   VAD OK")
    spk = SpeakerID(cfg)
    print(f"   Speaker diarization: {'OK' if spk.enabled else 'Disabled: ' + str(spk.err)}")
    hl = Highlighter(cfg)
    print("   Highlighter: OK")

    results = []
    state = {"chars": 0, "start": None, "sid": None}

    def on_text(utt, meta, text, proc_s, translation=""):
        kind, score, reasons = hl.judge(text, utt.start)
        p = cfg["paragraph"]
        sid = meta["speaker_id"]
        too_long = (state["chars"] >= p["max_para_chars"]
                    or (state["start"] is not None
                        and utt.end - state["start"] >= p["max_para_seconds"]))
        new_para = (state["sid"] is None
                    or utt.gap_before >= p["new_para_gap_ms"] / 1000.0
                    or (p["break_on_speaker_change"] and sid != state["sid"])
                    or too_long)
        if new_para:
            state["chars"], state["start"] = len(text), utt.start
        else:
            state["chars"] += len(text)
        state["sid"] = sid

        results.append({
            "start": utt.start, "gap": utt.gap_before, "text": text,
            "sid": sid, "conf": meta["speaker_conf"], "forced": utt.forced,
            "kind": kind, "score": score, "reasons": reasons,
            "new_para": new_para, "proc_s": proc_s,
        })

    asr = ASRWorker(cfg, on_text)
    bk = cfg["asr"].get("backend", "whisper")
    print(f"3) Load recognition backend {bk}" + (f" ({cfg['asr']['model']})" if bk == "whisper" else "") + " ...")
    t0 = time.time()
    asr.load()
    print(f"   {time.time()-t0:.1f}s")
    asr.start()

    print("4) Stream frames (simulating real-time capture)")
    t0 = time.time()
    n_utt = 0
    for i in range(0, len(audio) - FRAME, FRAME):
        u = seg.push(audio[i:i + FRAME])
        if u is not None:
            n_utt += 1
            sid, conf = spk.identify(u.audio)
            asr.submit(u, {"speaker_id": sid, "speaker_conf": round(conf, 3)})
    tail = seg.flush()
    if tail is not None:
        n_utt += 1
        sid, conf = spk.identify(tail.audio)
        asr.submit(tail, {"speaker_id": sid, "speaker_conf": round(conf, 3)})
    print(f"   VAD produced {n_utt} utterances in {time.time()-t0:.1f}s")

    print("5) Wait for recognition queue to flush")
    while asr.backlog > 0 or asr.busy:
        time.sleep(0.2)
    time.sleep(0.5)
    asr.stop()

    print("=" * 60)
    print(f"Backend: {asr.backend_name}   Recognized: {len(results)} utterances   RTF={asr.rtf:.2f}   "
          f"(<0.6 required for real-time; benchmark reference)")
    print(f"Speakers ({len(spk.stats())}): " +
          ", ".join(f"#{s['id']} {s['seconds']}s/{s['utterances']} utterances" for s in spk.stats()))
    print("-" * 60)

    for r in results:
        mark = {"key": "[Key] ", "define": "[Define] "}.get(r["kind"], "")
        newp = "\n¶ " if r["new_para"] else "  "
        cut = "" if not r["forced"] else " (soft cut)"
        why = ("  ← " + " ".join(r["reasons"])) if r["reasons"] else ""
        print(f"{newp}[{int(r['start'])//60:02d}:{int(r['start'])%60:02d} "
              f"Speaker {r['sid']} {r['conf']:.2f}{cut}] {mark}{r['text']}{why}")

    print("\n" + "-" * 60)
    keys = [r for r in results if r["kind"]]
    print(f"Key points identified: {len(keys)} / {len(results)} utterances")
    print(f"Segmented into {sum(1 for r in results if r['new_para'])} paragraphs"
          f" ({sum(1 for r in results if r['forced'])} soft cuts)")
    gaps = [r["gap"] for r in results if r["gap"] > 0]
    if gaps:
        print(f"Pauses: median {np.median(gaps):.2f}s, max {max(gaps):.2f}s, paragraph gap {cfg['paragraph']['new_para_gap_ms']/1000}s")
    lat = [r["proc_s"] for r in results]
    if lat:
        print(f"Latency per utterance: median {np.median(lat):.1f}s, max {max(lat):.1f}s")

    if asr.retries:
        print(f"Recovered {asr.retries} utterances via prompt-free retry")
    if asr.drops:
        lost = sum(d["dur"] for d in asr.drops)
        print(f"\nDropped {len(asr.drops)} utterances, totaling {lost:.1f}s:")
        for d in asr.drops:
            print(f"  {int(d['start'])//60:02d}:{int(d['start'])%60:02d} "
                  f"({d['dur']:.1f}s) {d['reason']}"
                  + (f"   Raw output: '{d['raw']}'" if d["raw"] else ""))
    print("Self-test completed.")


if __name__ == "__main__":
    main()
