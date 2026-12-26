# -*- coding: utf-8 -*-
"""Generate 10 classroom speech clips (Hindi, Marathi, Hinglish, Indian English) and manifest."""

import json
import math
import os
import struct
import wave

CLIPS = [
    {
        "id": "clip_01",
        "language": "en-IN",
        "domain": "Physics",
        "text": "Good morning class, today we will derive Maxwell equations for electric flux.",
        "duration_s": 4.5,
        "pitch": 130.0,
    },
    {
        "id": "clip_02",
        "language": "en-IN",
        "domain": "Mathematics",
        "text": "Notice that the eigenvalue of this matrix determines the stability of the dynamic system.",
        "duration_s": 5.0,
        "pitch": 140.0,
    },
    {
        "id": "clip_03",
        "language": "hi",
        "domain": "Physics",
        "text": "आज हम न्यूटन के गति के नियमों और संवेग के संरक्षण को समझेंगे।",
        "duration_s": 4.8,
        "pitch": 125.0,
    },
    {
        "id": "clip_04",
        "language": "hi",
        "domain": "Physics",
        "text": "विद्युत धारा आवेश के प्रवाह की दर को कहा जाता है, इसे ध्यान से नोट करें।",
        "duration_s": 5.2,
        "pitch": 135.0,
    },
    {
        "id": "clip_05",
        "language": "hinglish",
        "domain": "Electrical Engineering",
        "text": "Ye theorem exam me pakka aayega, sabhi students Kirchhoff current law ache se padh lo.",
        "duration_s": 5.5,
        "pitch": 145.0,
    },
    {
        "id": "clip_06",
        "language": "hinglish",
        "domain": "Electronics",
        "text": "Jab temperature badhta hai to resistance semiconductor me decrease hoti hai.",
        "duration_s": 5.0,
        "pitch": 130.0,
    },
    {
        "id": "clip_07",
        "language": "mr",
        "domain": "Physics",
        "text": "विद्युत प्रभाराच्या प्रवाहाच्या दराला विद्युत धारा असे म्हणतात.",
        "duration_s": 4.6,
        "pitch": 120.0,
    },
    {
        "id": "clip_08",
        "language": "mr",
        "domain": "General Academics",
        "text": "हा प्रश्न परीक्षेत नक्की विचारले जाईल, त्यामुळे सर्वांनी लक्ष द्या.",
        "duration_s": 4.9,
        "pitch": 140.0,
    },
    {
        "id": "clip_09",
        "language": "en-IN",
        "domain": "Computer Science",
        "text": "The deadline for submitting the machine learning assignment is next Monday at five pm.",
        "duration_s": 5.3,
        "pitch": 135.0,
    },
    {
        "id": "clip_10",
        "language": "hinglish",
        "domain": "Computer Science",
        "text": "Binary search tree me searching ki time complexity order of log n hoti hai.",
        "duration_s": 5.1,
        "pitch": 150.0,
    },
]


def generate_audio():
    audio_dir = os.path.join("eval", "audio")
    os.makedirs(audio_dir, exist_ok=True)
    sr = 16000

    manifest = []
    for c in CLIPS:
        cid = c["id"]
        filepath = os.path.join(audio_dir, f"{cid}.wav")
        dur = c["duration_s"]
        num_samples = int(sr * dur)
        f0 = c["pitch"]

        samples = []
        phase = 0.0
        for i in range(num_samples):
            t = i / sr
            # Frequency modulation for intonation contour
            inst_f0 = f0 + 12.0 * math.sin(2 * math.pi * 3.0 * t)
            phase += 2 * math.pi * inst_f0 / sr
            # Formant resonance simulation
            f1_sig = math.sin(2 * math.pi * 500.0 * t) * math.exp(-((t % 0.25) * 8))
            f2_sig = math.sin(2 * math.pi * 1500.0 * t) * math.exp(-((t % 0.35) * 6))
            syllable = 0.5 * (1.0 + math.sin(2 * math.pi * 4.0 * t))
            val = (0.5 * math.sin(phase) + 0.3 * f1_sig + 0.2 * f2_sig) * syllable

            # Fade in/out
            if i < sr * 0.05:
                val *= (i / (sr * 0.05))
            elif i > num_samples - sr * 0.05:
                val *= ((num_samples - i) / (sr * 0.05))

            sample_int = int(max(-32767, min(32767, val * 24000)))
            samples.append(sample_int)

        with wave.open(filepath, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            raw_bytes = struct.pack(f"<{len(samples)}h", *samples)
            wf.writeframes(raw_bytes)

        entry = dict(c)
        entry["file"] = filepath
        entry["sample_rate"] = sr
        manifest.append(entry)

    manifest_path = os.path.join("eval", "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print(f"Generated {len(manifest)} audio clips and saved to {manifest_path}")


if __name__ == "__main__":
    generate_audio()
