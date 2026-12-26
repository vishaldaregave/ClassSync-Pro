# Real-Time Classroom Captions (Word Add-in)

Click once when class starts, and it automatically turns on the mic and writes what the teacher says into a Word document in real time — separating speakers, breaking into paragraphs on pauses, and automatically highlighting key points. It all runs locally: no internet, no uploads, no cost.

---

## What it looks like

A **console** page pops up in your browser: enter the course name, pick a microphone, and click "Start Listening." Then, in the Word document you have open, text starts appearing:

```
Calculus Lecture 12 · 2026/7/27 14:05          ← Title (Heading 2)

[00:12:35 Instructor] Notice that Green's theorem requires a closed positively-oriented boundary. The curve must be piecewise smooth.

[00:12:48 Instructor] This will definitely be on the semester exam, expect a 10-mark question. ← Whole sentence highlighted yellow

[00:13:02 Student A] Professor, what if the curve is not closed?                          ← New speaker starts a new paragraph
```

- **Yellow highlight** = key point (the teacher explicitly says "will be on the exam / important / write this down," or repeats it twice for emphasis)
- **Light green highlight** = definition ("… is called / is termed / is defined as / is denoted")
- A new paragraph starts only after a pause longer than 1.5 seconds; short pauses continue the same paragraph — it reads like notes, not like line-by-line subtitles

---

## Installation (one time only)

```powershell
cd C:\workspace\word-live-caption\scripts
.\install.ps1
```

Partway through, a Windows certificate trust dialog pops up once (to install a local development certificate for `https://localhost`) — click "Yes."

## Every class

Double-click **Classroom Captions** on the desktop (or run `.\scripts\start.ps1`) — **don't close that black window; closing it stops everything.**

The console opens automatically in your browser. **First open the Word document you want to take notes in**, then click "Start Listening" in the console — the captions will be written into that document. (It's fine if you don't have Word open; it will create a new document automatically.)

> The browser console is the **official operating interface**, not a temporary stand-in. Even if the Word add-in becomes usable someday, the console stays; running both interfaces at once won't write captions twice — when the sidebar detects that the server is writing via COM, it automatically yields write access and only displays.

---

## Why this architecture

Originally it was built as a Word add-in (a button on the ribbon plus a sidebar). On Windows, COM automation operates Word directly to write the document with high reliability.

The web console provides convenient operation (it does not occupy Word screen real estate, can sit on a separate monitor, and remains active if Word restarts).

Recording and recognition run inside the local Python service; the control interface communicates over `wss://localhost:5901`:

```
Mic / system audio ──▶ capture (16k mono)
                      │
                 silero VAD segmentation
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
   ERes2NetV2 voiceprint  faster-whisper  keyword rules
   (speaker)          (speech→text)   (highlighting)
        └─────────────┼─────────────┘
                      ▼
              ┌───────┴────────┐
        COM ──▶ Word document   WebSocket ──▶ browser console (view & control only)
              └───────▶ records\ on disk
```

---

## Recognition backend (selectable in the console; `asr.backend` in config.json)

| Backend | RTF | Worst single sentence | Punctuation | Notes |
|---|---|---|---|---|
| **sensevoice** | **0.05** | **0.4s** | Built-in | **Default**. SenseVoice-Small, via sherpa-onnx |
| funasr | 0.10 | 0.9s | Built-in | Same model, via official FunASR runtime |
| zipformer | 0.17 | 1.6s | Added on | Whole sentence recognition |
| **zipformer (streaming)** | 0.09 | — | Added at sentence break | **Text appears as you speak, first character in 0.6 seconds** |
| whisper small | 0.44 | 3.1s | Built-in | Legacy approach, kept for comparison |

---

## Speaker recognition

The **ERes2NetV2** voiceprint model (68MB ONNX) + online clustering + automatic merging. Each sentence extracts one voiceprint vector, compares cosine similarity against known speaker centroids, and updates centroids dynamically.

- The first speaker is labeled "Instructor" by default; subsequent speakers are labeled "Student A/B/C" in order.
- The console lets you rename them; renaming updates throughout the document automatically.

---

## Highlighting key points

Pure rules, zero latency, zero cost. Weighted scoring; highlight when total score is ≥ 2:

| Signal | Example | Score |
|---|---|---|
| Strong verbal cue | will come in exam, semester exam, note this down, definitely asked | +2 |
| Definition phrasing | is defined as, is called, is denoted by, refers to | +2 (marked green) |
| Medium verbal cue | note that, crucial, core concept, in other words | +1 |
| Theorem / formula | formula, theorem, corollary, derivation | +1 |
| Math symbol density | Presence of ∫ ∑ ≤ partial derivatives, etc. | +1 |
| Repeated emphasis | Said something highly similar twice within 90 seconds | +1 |

---

## Where it's stored

```
records\2026-07-27_1405_Calculus\
    transcript.jsonl     structured per-sentence record
    transcript.md        human-readable version, key sentences in **bold**
    audio.wav            raw audio, 16k mono, ~110MB per hour
    meta.json            device, model, per-speaker stats, RTF
```

---

## Code structure

```
service\
    server.py        main service: HTTPS + WebSocket + orchestration
    audio.py         WASAPI capture (mic / system-audio loopback)
    vad.py           streaming silero VAD, natural sentence cuts + soft cuts
    asr.py           recognition worker threads: queue, cleanup, hallucination filter, stats
    asr_backends.py  pluggable backends: whisper / sensevoice / funasr / zipformer
    stream_asr.py    streaming recognition (words appear as you speak)
    speaker.py       voiceprint + online clustering
    highlight.py     rule-based highlighting
    recorder.py      write jsonl / md / wav to disk
    word_com.py      write to Word via COM
    retranscribe.py  high-accuracy re-transcription after class
    selftest.py      offline self-check
    gen_icons.py     generate ribbon icons
addin\
    panel.html/js    browser console
    taskpane.css     shared styling
    manifest.xml     Word add-in manifest
    taskpane.html/js Word task pane
scripts\
    install.ps1  start.ps1
```
