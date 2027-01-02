# ClassSync Phase 09 classroom benchmark

## Status and evidence

A consented, timestamped classroom dataset was unavailable. The benchmark
code and recording protocol are ready. Measurements below cover licensed
read speech, authored controls, and mocked transport. Real classroom scores
remain unverified. Phase 07B is deferred.

| Source | Provenance | Use in this phase |
| --- | --- | --- |
| Google FLEURS validation rows 1548 (English) and 1602 (Hindi) | CC BY 4.0. Existing normalized WAVs matched the audio hashes in the local fixture manifest. | Local short read-speech controls |
| Windows SAPI technical excerpt | Authored English voice-synthesis control from the existing offline fixture suite | Local glossary, VAD, and subtitle workload controls |
| 120 timestamped lecture rows | Authored CPU and operating systems material, 24 distinct facts repeated across a nominal 60-minute timeline. The timestamps are simulated. | Local Qwen study workload control |
| PCM frame markers and mocked provider connection | Program-generated frames and injected HTTP/timeout failures | Failover regression |
| Indian English, Hindi–English, Marathi–English, real classroom noise and multi-speaker sessions | No authorized classroom recordings with reviewed labels were available | Awaiting recordings and annotation |

The legacy repository tone WAVs, synthetic code-switch splice and seeded
noise are unsuitable for claims about real language, real noise, or real
speaker identification. Store recordings, annotation manifests, reviewer
notes and detailed outputs in a private directory outside the checkout.
Keep identifying consent records in the approved records store and use
pseudonyms in benchmark files. The replay starts a temporary local ClassSync
instance with an isolated database and records directory. The benchmark
runner uses local model files, and does not contain a live Deepgram command.

## Hardware and software

Windows, Python 3.11.9, Intel Core i5-13450HX, approximately 15.8 GiB RAM,
NVIDIA GeForce RTX 3050 Laptop GPU with 6,144 MiB VRAM and driver 617.71.
The ASR controls used the existing Faster-Whisper Small checkpoint with
CTranslate2 CUDA INT8/FP16, beam 2 and one real-time replay. The local VAD
comparison used the existing Silero ONNX model on CPU. The study control used
the existing Qwen 2.5 3B model served by loopback Ollama 0.40.26.

The running Ollama executable belongs to the project's CPU-only package.
Its bundled library tree contains CPU backend DLLs and no CUDA, cuBLAS,
ROCm or Vulkan backend DLLs. CTranslate2 independently sees one CUDA
device, and Whisper controls ran on it. This explains the Ollama zero VRAM
reading on this installation. No accelerator configuration or model changed.

## Recording and annotation protocol

Use lossless audio, retain the original, and derive mono PCM16 WAV at 16 kHz
using one documented resampler and channel mapping. Record microphone type,
distance, channel layout, room, and any clipping or processing. Keep the
derived WAV identical across providers and compute its SHA-256. Mark any
cropped version as a distinct recording. Task order and glossary conditions
should be fixed before reading results.

| Scenario | Capture plan and labels |
| --- | --- |
| Indian English technical lecture | 5–10 minutes of natural explanation per speaker. Include terms, acronym pronunciations, equations, values and units. |
| Hindi–English and Marathi–English | Separate 5–10 minute bilingual samples. Include natural within-sentence and between-turn switches. Mark both languages around each switch. |
| Multiple speakers, interruptions, overlap | Record a consenting teacher and adult volunteers during genuine questions and answers. Label all audible turns and preserve overlaps and interrupted words. |
| Classroom noise | Include actual room conditions. Label noise-only intervals and speech under noise. If consent allows, collect a room-only control in the same setup. |
| Long pauses | Retain pauses during board work, questions, and transitions. Mark speech onset/offset and retain the silent timeline. |
| Continuous session | Capture a continuous 30–60 minute lecture with natural pauses and a clocked workload log. Make short, separately hashed excerpts for any cloud pilot. |

Obtain permission from every audible participant for the intended local
evaluation before capture or use. Resolve institutional and guardian
requirements where applicable. An enrollment or biometric test requires
separate affirmative voiceprint consent. Third-party processing requires
both documented participant consent for that use and explicit operator
approval for the exact audio upload. Denied or withdrawn authorization
blocks the affected test. Report the number of speakers, reviewed clips,
labeled speech hours, and exclusions before presenting any aggregate.

The version 1 manifest belongs next to its reviewed WAV. The JSON below
illustrates the format with placeholder values.

```json
{
  "schema_version": 1,
  "recording_id": "lecture-a",
  "source_kind": "classroom",
  "wav": "lecture-a.wav",
  "audio_sha256": "<sha256 of derived WAV>",
  "recognition_language": "mixed",
  "scenarios": ["hindi_english", "multiple_speakers", "classroom_noise"],
  "provenance": {
    "basis": "Private consent register entry identifier",
    "local_use_documented": false,
    "all_audible_participants_consented": false,
    "reference_reviewed": false,
    "third_party_consent_documented": false,
    "voiceprint_consent_documented": false
  },
  "speech_intervals": [{"start_s": 0.42, "end_s": 3.1}],
  "speaker_turns": [{"speaker": "speaker-a", "start_s": 0.42, "end_s": 3.1}],
  "sentence_boundaries_s": [3.1],
  "segments": [{
    "id": 1,
    "start_s": 0.42,
    "end_s": 3.1,
    "language": "mixed",
    "text": "<verbatim text in source scripts>",
    "terms": [],
    "critical_spans": [],
    "language_spans": []
  }]
}
```

Use zero-based elapsed seconds on the derived WAV. The primary transcript
has nonoverlapping intervals in reading order. Independently label and
retain simultaneous speakers in `speaker_turns`. Predeclare the primary
transcript policy for overlap and report overlap-specific speaker results.
Make `speech_intervals` the union of all speech, allowing silence to be
computed as its complement. A second annotator should verify the transcript,
timestamps, and switch boundaries. Preserve what was spoken, including
false starts and language/script choice.

Each optional `language_spans` item has `start_s`, `end_s`, `language`
(`en`, `hi` or `mr`), and verbatim `text` within its parent segment.
Use `terms` for technical term occurrences, `critical_spans` for exact
equations/code/numbers/units, and `highlights` for exact reviewer-selected
phrases. Repeated expected occurrences are repeated list entries. An
explicit empty highlight list expresses a reviewed negative case. Omit the
key when unreviewed. Optional `voiceprint_trials` use nonoverlapping timed
`speaker` labels equal to the expected enrolled pseudonym or `unknown`.
Keep enrollment examples separate from scoring clips. Optional tutor
questions go in a separate private JSON array with a separate human answer
key and evidence annotations.

## Reproduction

Use the existing virtual environment and an existing Whisper model
directory. The commands below assume `$manifest` is the private manifest,
`$model` is the installed local Whisper Small directory, and `$out` is a
private root with fresh subdirectories for each run.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py eval/classroom_benchmark.py validate $manifest
& $py eval/classroom_benchmark.py local $manifest "$out/baseline" --device cuda --model $model
& $py eval/classroom_benchmark.py local $manifest "$out/glossary" --device cuda --model $model --glossary $terms
& $py eval/classroom_benchmark.py vad $manifest "$out/vad" --profiles current noise_rejection long_pauses
& $py eval/classroom_benchmark.py local $manifest "$out/subtitles" --device cuda --model $model --translate-to hi
& $py eval/classroom_benchmark.py local $manifest "$out/speakers" --device cuda --model $model --speaker-clustering
& $py eval/classroom_benchmark.py score-corrections $manifest "$out/correction-scores" $reviewedReplay
& $py eval/classroom_benchmark.py score-speakers $manifest "$out/speaker-scores" $speakerPredictions
& $py eval/classroom_study.py "$out/study" --manifest $manifest --tutor-questions $questions --max-items 10
& $py eval/classroom_study.py "$out/authored-control" --authored-control --max-items 10
& $py eval/classroom_failover.py "$out/mock-failover"
```

Run each workload in isolation first. Then repeat a fixed workload with the
intended local services active and record their start times, temperature,
power state, available RAM and GPU memory. The normal app defers study
generation during recording. Record that admission behavior without
bypassing it. Treat the direct study adapter control as an inference
workload rather than a concurrent recording simulation. Speaker clustering
uses an isolated account with documented consent and an empty enrollment
library. For an identity test, supply consented external predicted turns
using the same pseudonyms, plus the exact audio hash, provider, and
`voiceprints_used: true`. The scorer checks consent and never enrolls a voice.

### Deepgram approval gate

Create a plan with a verified rate and the exact consented excerpt. The
planner does not contact Deepgram.

```powershell
& $py eval/classroom_benchmark.py plan-deepgram $manifest "$out/deepgram-plan" --endpoint india --usd-per-minute $rate --price-source $sourceAndDate
```

The plan calculates exact sample count including a one-second tail and
estimated cost at the supplied rate. The existing replay limit is 30
seconds including that tail. A longer lecture must use a separately
reviewed excerpt within the limit. Ask the operator to approve the audio
identifier, SHA-256, exact submitted duration, region, price and estimated
cost. Confirm consent and the configured region before execution. After
approval, the existing `eval/replay_captions.py` supports
`--backend deepgram --repeats 1 --gap 1 --timeline`, with
`--expected-sha256`, `--expected-sent-samples` and `--output` to bind the
approved parameters and write a private trace. Use the same WAV and
recognition profile as in the local run. The exact same scoring command
consumes that trace via `classroom_benchmark.py score-asr`. No live call or
approved upload exists for Phase 09. The dry-run arithmetic on the licensed
English control used the historical illustrative rate and returned 120,640
samples, 7.54 seconds and $0.00073306 before rounding or tax. It was solely a
planner check and carried no third-party consent.

## Scoring

- Report WER/CER for raw ASR and corrected captions. Normalize case,
  punctuation and Unicode composition while preserving script. Character
  scoring excludes spaces. Report time-aligned edit totals per language,
  including separately labeled switch spans. Whole-transcript edit distance
  is bounded for long inputs. Unmatched captions remain a separate count.
- Raw utterances are counted once before caption splitting. Compare glossary
  and baseline on the same audio using a course glossary prepared
  independently of the reference. Count term occurrences and exact critical
  spans. Human-review each edit in the correction queue for location,
  correctness, and whether it changed meaning. Report precision as correct
  edits divided by adjudicated edits and keep unresolved items separate.
  Save a private copy of the replay report, fill in the correction queue with
  `correct`, `incorrect` or `uncertain`, then run `score-corrections`.
  Highlight matching is exact phrase overlap. Human relevance review is
  separate. Score sentence boundary matches within 300 ms when labeled.
- Associate caption intervals by greatest positive overlap. Unassigned
  reference segments and citations with no overlap are counted explicitly.
  Interim times use nonempty events in the approximate annotated speech
  window. Capture every send timestamp on the replay clock. First-final
  and last-final latency use actual packet times at labeled speech onset
  and end, respectively. Negative signed end latency means a caption
  arrived before the labeled end. Report timestamp alignment separately.
- Compare VAD profiles at 10 ms frame resolution. Record speech precision,
  recall, false activations and false speech seconds per silence minute,
  uncovered speech, onset/tail clipping, and forced splits. Repeat matched
  runs and compare split counts and boundary distributions for consistency.
  Isolated short controls do not justify changes to production defaults.
- Score speaker attribution after a global track assignment, including
  overlapping speaker time without a collar. Report misses, false alarms,
  label confusion, unknown time and direct turn switches within 250 ms.
  Caption clustering cannot emit simultaneous speakers by itself. Evaluate
  exact enrolled identity and false identification separately with approved
  identity trials. Never infer personal identity from a cluster label.
- Treat capture loss, intentional VAD rejection and ASR queue loss as
  separate quantities. Record capture sent/received counts and padding,
  overflow, duplicate signatures, timestamp continuity, and sampled CPU,
  process RSS, host memory and whole-GPU usage. GPU polling runs outside the
  pacing loop. Sampled resource use can miss short spikes.
- Verify summaries, cards, MCQs and tutor citations against timed source.
  Review relevance and coverage across a long lecture, usefulness,
  distractor plausibility and whether exactly one option is correct, tutor
  abstention, and accuracy of both the timestamp and quotation. Validation
  yield is a count of accepted items. It does not replace reviewer scores.

## Measured controls

### Local ASR and VAD

| Audio | Duration | Raw / corrected WER | Corrected CER | Saved captions | Capture loss / duplicates |
| --- | ---: | ---: | ---: | ---: | ---: |
| FLEURS English read speech | 6.54 s | 0% / 0% | 0% | 1 | 0 samples / 0 |
| FLEURS Hindi read speech | 12.24 s | 100% / 100% | 100% | 3 | 0 samples / 0 |
| Windows SAPI technical English | 6.025 s | 7.14% / 7.14% | 3.23% | 2 | 0 samples / 0 |

The Hindi hypothesis was emitted in Latin script and included English
insertions while the reference was Devanagari. This is a strict-script
failure on one read clip. It cannot separate transcription errors from
transliteration. There was no Marathi or natural code-switch evaluation.
Coarse energy bounds were used for these fixture timing checks. They do
not replace human speech-edge annotations.

The SAPI control baseline recognized 2/3 expected phrases. Adding the
three glossary phrases kept 2/3 recognized but recovered “cache hit ratio”
and omitted “page faults,” with WER increasing from 7.14% to 14.29%.
Raw and corrected WER were identical in each condition. One clip provides
no evidence for a default vocabulary or correction change.

On the same SAPI control with a single coarse energy interval, the shipped
VAD profile returned two utterances with 94.42% precision and 95.90% recall
against that interval. Both noise-rejection and long-pause profiles emitted
one utterance with 92.92% precision and 100% recall. These are checks against
an energy proxy on synthetic speech, and provide no estimate of
classroom VAD performance.

### Mock transport

Injected 401, 503, and timeout failures surfaced a failed state after one
connection attempt each, with sanitized status messages and zero requests
on a network socket. The simulated established-stream disconnect replayed
the full buffered tail to sample 3,072 without gaps, overlaps or duplicate
mock captions. Recovery resumed at sample 3,072 after the local queue
cleared. The deliberately undersized buffer produced a 1,536-sample
(96 ms) uncovered gap with no duplicate events. The measured in-memory
handoff was 0.135 ms and resumption dispatch was 0.005 ms on this control.
Those values omit real detection, reconnect, audio decode and model warmup.

### Local study and resource controls

| Authored transcript workload | Result | Elapsed | Minimum sampled available host RAM |
| --- | --- | ---: | ---: |
| Summary, 120 rows at nominal 60-minute spacing | 4 exact excerpts | 11.152 s | 1,662.56 MiB |
| Flashcards | 10/10 accepted | 27.221 s | 1,692.95 MiB |
| Quiz | 10/10 accepted with 2 repaired in one retry | 55.371 s | 2,440.68 MiB |
| Tutor | Exact expected TLB quotation, unrelated question abstained | 11.261 s | 3,068.61 MiB |

The quiz trace caught one draft distractor that repeated the correct
round-robin answer. Its repair proposed three closely related TCP
handshake variants and passed the current lexical checks. This exposes
both the literal-answer rejection bottleneck and a remaining distractor
diversity issue that acceptance counts miss. No independent quality
ratings were collected.

Ollama reported zero model VRAM. The 120 rows repeat content and do not
represent continuous recorded speech. Some control requests overlapped
local verification or other controls. Host memory is whole-system, and
the low observed margin warrants a controlled contention run. On the
three local speech clips, replay process peak CPU was 95.2–109.6% on a
one-core basis, replay RSS 827.9–830.6 MiB, and sampled whole-GPU usage
1,657–1,755 MiB. No capture or ASR overload drops were observed on these
short clips. They cannot establish steady-state resource headroom.

A separate warm summary replay took 1.37 s and sampled 1,989.74 MiB in
combined Ollama and child-runner RSS with 3,487.29 MiB host RAM available.
Only one resource sample was collected during this short request, so it did
not yield a CPU delta. The short local English-to-Hindi subtitle workload
persisted one result 3.412 s after its original caption and marked the other
English caption `not_needed` even though Hindi was requested. Outstanding
translation work peaked at one at the sample times. Capture lost zero
samples. This verifies workload instrumentation and reproduces a translation
status defect. It does not validate translation quality.

## Regression verification

The backend suite passed all 190 tests, including five harness regressions.
Backend/evaluation compilation, desktop and mobile type-checks and
production builds, and Git whitespace validation passed. The builds retained
existing Vite, Browserslist and large-chunk warnings. No live cloud request,
model download, dependency install or production setting change was made.

## Priorities and claim boundary

1. Collect the three reviewed language cohorts plus a continuous and
   overlapping session. Report the number of speakers, clips, annotated
   time and per-language/scenario error denominators. Confirm the Hindi
   script issue with more clips before changing any language settings.
2. Run matched local A/Bs for glossary and VAD, and adjudicate term edits,
   highlights and formula/number integrity. Evaluate continuity through
   an actual long recording. Keep real cloud operations approval-gated.
3. Independently review the tutor, summaries and quiz distractors. Record
   semantic duplicate patterns before changing prompts or validators.
4. Measure isolated and concurrent ASR, subtitle, speaker, and study
   resource use under the intended app workflow before proposing GPU
   changes or multimodel concurrency.

For a hackathon demo, report the tagged controls, the tested failover
frame accounting, and which inputs the harness verifies. Leave classroom
WER/CER, language-switch accuracy, real diarization and voiceprint
accuracy, real highlight relevance, live cloud usage/latency, and long
session stability unreported until their reviewed inputs are available.
