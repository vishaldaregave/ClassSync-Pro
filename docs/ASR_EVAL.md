# ASR evaluation: Indian classrooms

## Live multilingual caption replay

In the recording controls, choose **Spoken language → Hindi** or **Marathi**
for a primarily single-language class. For switching between English, Hindi,
and Marathi, choose **Mixed English / Hindi / Marathi**. This selects a
language independently for each speech chunk and does not change subtitle
translation settings. Keep translation source and target equal if you only
want transcription. On desktop, choose the local Whisper recognizer to see
this control. Existing sessions that follow the translation source retain
their previous behavior, except that the Hinglish source now uses mixed mode.

For benchmark reproduction, use the local Turbo checkpoint and the exact
same FLEURS or spliced fixtures described below. Omit `--recognition-language`
for the previous default English control, or specify `hi`, `mr`, or
`classroom` while keeping the same source, model, and audio. This scores the
final transcript written by the actual capture, VAD, ASR and persistence path:

```powershell
& .\.venv\Scripts\python.exe eval/replay_captions.py $wav --reference $reference --device cuda --require-cuda --model $localTurboDir --repeats 1 --gap 2 --recognition-language classroom
```

The mixed profile is limited to the three named languages; it does not
identify multiple languages inside one VAD chunk. The test splices use a
half-second pause and separate speakers. They are not a natural code-switching
corpus. Do not tune global VAD thresholds from this set.

### Live results

One paced run per clip and setting, RTX 3050 with Faster Whisper Large V3
Turbo INT8_FLOAT16, default VAD, no speaker recognition or live LLM rewriting.
The comparison uses the same model and audio with the prior forced-English
default versus an explicitly chosen spoken-language mode. Word error rate
uses total substitutions, deletions, and insertions over reference words.

| Fixture | Prior English default | Selected language mode |
| --- | ---: | ---: |
| Hindi, two clips | 57/57 edits (100.0%) | 31/57 (54.4%), Hindi |
| Marathi, two clips | 69/34 edits (202.9%) | 41/34 (120.6%), Marathi |
| English→Hindi splice | 32/42 edits (76.2%) | 16/42 (38.1%), mixed |
| English→Marathi splice | 248/33 edits (751.5%) | 27/33 (81.8%), mixed |

The high English-default Marathi scores reflect insertion loops, not a WER
scale capped at 100%. Hindi and Marathi chunks now discard Latin-only
recognizer prompts/hotwords; Devanagari-bearing hints and English behavior
are unchanged. Detected repetitive Indic finals get at most one retry with
a token repeat guard; previews are not retried. The shorter Marathi clip
went from 40 to 14 edits in that retry comparison. All scored final-mode
runs stayed on CUDA and matched live/saved text. One final arrived before the
energy-derived signal boundary, so its end-to-final measurement is unavailable.
No P95 or classroom quality conclusion follows from these single runs.

Raw reports, including CER and edit breakdowns:
`%TEMP%/classsync-live-multilingual` (use `mr1-retry.txt` for the final short
Marathi result). Mandarin or other multilingual lectures should not use this
three-language selector. Within-chunk switching and real classroom recognition
remain unverified; Marathi in particular still needs a stronger model or a
larger evaluation before any rollout.

## CUDA follow-up — multilingual smoke matrix

All decodes used the app backend, CUDA INT8_FLOAT16 and beam 2. Hindi and
Marathi used their own explicit language hints; the splice probes used auto.
The English fixture was a single 6.16 s SAPI sentence, decoded three times.
Each other cell is one decode per fixture. Hindi and Marathi columns pool
word edits over the references and average the two clip CERs.

| Model | English WER | Hindi WER / CER (2 clips) | Marathi WER / CER (2 clips) | EN→HI splice WER | EN→MR splice WER |
| --- | ---: | ---: | ---: | ---: | ---: |
| Small | 0% | 54.39% / 21.94% | 132.35% / 46.76% | 73.81% | 63.64% |
| Medium | 0% | 45.61% / 19.26% | 97.06% / 41.02% | 71.43% | 63.64% |
| Large V3 Turbo | 0% | 38.60% / 14.11% | 91.18% / 32.26% | 71.43% | 63.64% |

Marathi WER can exceed 100% when insertions add enough errors. Marathi
fixtures are the first two rows (IDs 1558 and 1537) of
[FLEURS Marathi validation](https://huggingface.co/datasets/google/fleurs/blob/main/parquet-data/mr_in/validation-00000-of-00001.parquet),
CC BY 4.0, read speech; their SHA-256 fingerprints are
`2460d07facafc94fc51685d5c31e64e6f221416246c9ec822139713a9b7c920b` and
`cc563084b138373d4e44e2171dc606cfcc94107ec939a5d14e919fd6cc07f527`.
Extract the `audio.bytes` column as WAV and write `raw_transcription` as UTF-8.
The two splice fixtures concatenate the SAPI sentence, 0.5 s digital silence
and the first read clip of that language; references are joined in the same
order. These are language-switch stress probes, not natural bilingual speech.
All three models omitted the Marathi section in the English→Marathi splice;
Medium and Turbo also omitted the Hindi section in English→Hindi. Small
produced Devanagari on the Hindi splice, but with 25 substitutions and six
deletions. This is a whole-clip auto-detection result, not a measurement of
the live VAD pipeline's language switching.

A separate Windows SAPI fixture covered 12 phrases from computer architecture,
OS, networking, databases and ML: cache hit, temporal locality, page table,
virtual addresses, physical frames, network switch, Ethernet frames, database
transaction, atomicity, isolation, gradient descent, and model parameters.
Each of the three models matched the full reference and all 12 phrases in its
single trial. This is phrase recall on clean synthesized English only, not a
full technical term error rate or hallucination test.

### Why Hindi scored 75.44% WER

The scripts and references were valid UTF-8 in the original published score.
Keeping CUDA Small, beam 2, fixed Hindi and temperature zero, the previous
duration-derived token limit reproduced **43 edits / 57 words (75.44%)**.
Without the cap it yielded **31 / 57 (54.39%)**. The two outputs grew from
21/20 words to 31/28 words against references of 30/27. Doubling the cap gave
the same WER as removing it; increasing beam width alone did not resolve the
omissions in the matched configuration. This isolates a decoding-budget effect,
not a claim that the generator emitted exactly the configured number of tokens.
The finals now use the Whisper model's own limit; previews stay capped. Model
quality and script/word differences still account for substantial residual
errors. Turbo improved Hindi most here, but none of the models demonstrated
acceptable Marathi or natural classroom code-switch accuracy.

Reproduce each case with `eval/bench_local.py --device cuda --require-cuda
--model <local-model> --language <en|hi|mr|auto>` and the matching reference,
as described below. Per-clip JSON: `%TEMP%/classsync-gpu-20270101/matrix-*.json`.
Indian-accented English, spontaneous classroom speech, and genuine same-speaker
code-switching remain unverified.

## January 1, 2027 — FLEURS Hindi smoke subset

Source: [Google FLEURS](https://huggingface.co/datasets/google/fleurs), CC BY
4.0, `hi_in` validation rows 0 and 1 (IDs 1602 and 1601). Two distinct read
sentences, 22.50 seconds total; not classroom or engineering speech. No asset
was added to Git. `eval/fetch_fleurs_smoke.py` fetches the exact rows and checks
the WAV fingerprints. Read the JSON response as UTF-8; the initial PowerShell
import corrupted Devanagari, and those scores were discarded.

| Language setting | WER (weighted) | CER (weighted) | S / D / I | RTF range |
| --- | --- | --- | --- | --- |
| Fixed Hindi | 75.44% | 48.87% | 21 / 20 / 2 | 0.213–0.241 |
| Auto | 75.44% | 48.87% | 21 / 20 / 2 | 0.326–0.391 |

One decode per clip per setting, cached Small INT8, four CPU threads; both
settings emitted identical Hindi text on each clip. Detected language metadata
was not collected. There was no output on the digital-silence probe. No tuned
decoding setting is justified by these two examples. Marathi validation/test
and Hindi test row requests exceeded the dataset server's scan limit. Indian
English, Marathi, code-switching and technical-term accuracy are not evaluated.

```powershell
$corpus = Join-Path $env:TEMP 'classsync-fleurs-smoke-new'
& .\.venv\Scripts\python.exe eval/fetch_fleurs_smoke.py $corpus
foreach ($language in @('hi', 'auto')) {
  foreach ($row in @(0, 1)) {
    & .\.venv\Scripts\python.exe eval/bench_local.py "$corpus\$row.wav" "$corpus\$row.txt" --fixture-kind human-speech --language $language --trials 1
  }
}
```

## Earlier evidence

The repository's legacy `eval/manifest.json` describes speech, but the associated
WAVs are generated tones. Prior error rates calculated against the sentence
references are not meaningful and are not classroom benchmark results.

The January 1, 2027 replay uses actual synthesized English speech. CPU Whisper
Small matched the reference on three decodes of the same 6.16 s SAPI sentence:
WER and CER were 0%, with no deletions, substitutions, insertions or missed
expected terms; there was no output on one separate two-second digital silence
probe. This verifies only the smoke fixture. Indian-accented English, Hindi,
Marathi, both mixed-language conditions, and classroom noise are not evaluated.

## Corpus and scoring protocol

- Keep consented or suitably licensed speech and UTF-8 references outside Git.
  Record clip ID/hash, license/consent, speaker pseudonym, capture conditions,
  spoken language/script, subject, and reference source. Keep calibration clips
  and acceptance clips distinct; do not use transcripts as model prompts.
- Include single-language and mixed-language speech, technical terms, rapid and
  quiet speech, and near/far microphones. Keep separate noise-only clips and
  annotate speech intervals, speakers and overlaps for VAD/diarization scoring.
- Keep reference scripts and acceptable transliteration rules explicit. Compare
  fixed hints and auto language on the same clips; report per-language and
  code-switch subsets rather than forcing all samples to use English.
- Report weighted corpus WER/CER as total edit distance divided by total reference
  units, plus counts and sample sizes. The per-clip tool uses NFC, casefolding,
  punctuation-to-space and whitespace folding, and excludes spaces in CER.
- The tool's optional expected-term miss rate is recall-oriented, not a full
  technical term error rate. Track spurious technical terms and valid phrases
  incorrectly changed as separate audit counts. Compare raw and corrected text.
- For silence/noise, count false captions per non-speech minute; do not compute
  WER on an empty reference. Report VAD precision/recall and boundary clipping
  against labeled intervals. Report DER only with a documented overlap policy.

```powershell
& .\.venv\Scripts\python.exe eval/bench_local.py $wav $reference --fixture-kind human-speech --language auto --terms $expectedTerms --trials 3
```

Start with Faster Whisper Small and approved local assets. Score alternatives
on the same clips only after collecting reference data. See [PERF.md](PERF.md)
for the smoke timings and [CLASSROOM_ACCEPTANCE.md](CLASSROOM_ACCEPTANCE.md) for
manual test gates.

## Deepgram Nova-3 hybrid implementation status

Automatic is the default mode. It selects Deepgram Nova-3 only after the user
authorizes cloud processing for that recording, any required account
third-party consent is present, and the administrator has enabled a valid key
and residency-compliant endpoint. Otherwise, audio stays local on
Faster-Whisper. Cloud mode enforces the same gates; Offline always uses
Faster-Whisper. The sample configuration keeps Deepgram disabled until an
administrator explicitly enables it.

Nova-3 uses the configured India Listen endpoint, 16 kHz mono PCM16, `multi`
with English, Hindi and Marathi language hints for mixed classes, configurable
endpointing (450 ms in the sample), and course keyterms. Existing interim/final
handling, duplicate-final suppression, diarization metadata and local
voiceprint-based speaker identification remain in place. These settings follow
the [official regional endpoint reference](https://developers.deepgram.com/reference/regional-endpoints)
and [Nova-3 multilingual language prompting documentation](https://developers.deepgram.com/docs/nova-3-language-prompting).
The India hostname is `api.in.deepgram.com`; actual account/service
compatibility still needs a live account check.

In Automatic mode, Faster-Whisper loads in the background. When Deepgram fails,
the session replays a bounded buffer (12 seconds by default, clamp 1–30) into
the common local VAD/transcript pipeline with absolute sample offsets. Cloud
finals are cleared from that replay buffer; duplicate finals are suppressed;
an overflow notice identifies potentially missing audio. The app does not
restart recording. One recovery probe is attempted after a 15-second cooldown;
it must establish a healthy stream, and the local ASR queue must drain at a
silence boundary before audio returns to Deepgram. Otherwise the session
remains local to avoid provider flapping. Desktop and mobile display mode,
active engine, connection health, fallback and recovery status.

### Reliability sprint — local evidence (January 2, 2027)

The earlier five-minute-authorized run sent 24.032 seconds, yielded one
interim and no saved final caption. Its old logs do not identify the failure's
cause. The prior three-second receive drain and four-second caller timeout
could have ended a slow final drain, but that remains unconfirmed.

After fresh approval, one bounded Hindi FLEURS request sent exactly 13.28
seconds (424,960 bytes / 415 chunks) to the India endpoint. It yielded 11
interim events, four `is_final` events, two `speech_final` markers, one
`from_finalize` acknowledgement and one `Metadata` event. The result report
recorded zero saved captions, zero duplicate captions, zero capture overflow
or sample loss, one first partial at 715.2 ms, and no final-caption latency.
The empty saved output scores 100% WER/CER (30 deletions / 30 reference words);
that is missing output, not an ASR quality score. No account invoice was
available to verify the estimated $0.0013 list-price cost.

That run reported `closed` with no error despite WebSocket close code `1006`,
which is abnormal, not a clean WebSocket close. The previous status therefore
misclassified the transport closure. The code now treats every non-1000 close
as a failed stream and reports content-free counts for final transcript
characters, non-empty finals, queued/dropped events and duplicate suppression.
Those counters were added after the run, so we cannot determine whether the
four final events contained non-empty text. A later offline-only regression
reproduced a confirmed application defect capable of causing this exact
symptom; because the historical event text was not retained, it cannot be
proven that this defect caused that specific request. No second request was
made.

The stream now sends `Finalize` followed by `CloseStream` and waits up to
10 seconds for provider events (12 seconds at the caller). It logs audio byte
counts/duration, sanitized event flags, final-result counts, finalization,
metadata and close status without transcript text or API keys. A failed
WebSocket connection is attempted once, with no automatic retry. Final
transcript accumulation is keyed to `is_final`; `speech_final` is recorded as
an utterance boundary and is not required to retain a final segment. The
behavior matches Deepgram's [Finalize](https://developers.deepgram.com/docs/finalize),
[CloseStream](https://developers.deepgram.com/docs/close-stream) and
[interim/endpointing](https://developers.deepgram.com/docs/understand-endpointing-interim-results)
protocol documentation. The offline-only follow-up below establishes a
sufficient caption-delivery failure in the application path. The old run's
exact final payload remains unknown, so a controlled live pass is still
needed to verify the fix against the account and provider.

`eval/build_fixture_suite.py` creates a fresh output directory outside the
repository and verifies source FLEURS WAV hashes before building six mono
16 kHz fixtures. The current smoke run produced clean English and Hindi,
an explicitly artificial English/Hindi splice, seeded white noise at 10 dB
SNR, synthetic English technical speech, and two sequential synthetic voices.
It also writes `network_interruption.json` with a midpoint disconnect and
`retry_cloud: false`; the interruption is exercised by mocked failover tests,
not by an actual provider interruption. Reproduce on Windows:

```powershell
$suite = Join-Path $env:TEMP 'classsync-asr-fixture-suite'
& .\.venv\Scripts\python.exe eval\build_fixture_suite.py $suite
```

The generated FLEURS sources are CC BY 4.0; generated suite hashes, UTF-8
references, sample rates, the technical-term list and the no-retry fault plan
were verified. The synthetic noise is not classroom noise, the language splice
is not natural code-switching, and the two synthetic voices do not test
overlapping-speaker diarization. An Indian-accented technical lecture remains
unavailable without an authorized TIE sample.

On the RTX 3050 6 GB Laptop GPU, one 6.025-second, 14-word SAPI technical
fixture was decoded three times by Faster-Whisper Small, CUDA INT8_FLOAT16,
beam 2. WER was 7.14%, CER 3.23%, and 2/3 expected technical terms were
recognized each time (`cache` was heard as `cash`). RTF was 0.0326–0.0380;
process RSS was about 733 MiB and whole-GPU memory was 1,407 MiB. In one
separate replay through capture, VAD, ASR, correction, highlighting and
persistence, raw and post-processed WER/CER were unchanged, two captions were
saved with no duplicates, and capture loss/overflow were zero. VAD emitted
82,944 of 113,152 received samples. First partial latency was 1,155 ms and
signal-end-to-final-caption latency 695 ms (one observation each). These are
synthetic English smoke measurements, not classroom acceptance results.

The matched two-clip Hindi model comparison remains 54.39% pooled WER for
Small, 45.61% for Medium and 38.60% for Large-v3-Turbo over 57 words. Turbo
was not re-run in this environment because its local snapshot is absent; no
model download was attempted. On two Hindi read clips, beam sizes 1, 2 and 5
produced the same Turbo text, with beam 1 marginally faster. Fixed Hindi
outperformed auto language detection on one clip (40.00% vs. 106.67% WER).
These small results do not justify a global model or VAD change. Full local
compile/tests, fixture verification and both desktop/mobile production builds
are recorded in the engineering checkpoint.

### Evaluation status and approval gate

Mocked tests validate mode/consent resolution, bounded ordered replay, buffer
overflow offsets, timeline continuity, duplicate suppression, and healthy
recovery at a safe boundary. They use fabricated protocol events.

After explicit approval, one live smoke pass used the same combined 23.00-second
Google FLEURS Hindi fixture for both engines. The fixture is CC BY 4.0 and was
played once through the caption WebSocket with a one-second tail; Deepgram's
server audio cap was 300 seconds. The provider accepted and sent 24.032 seconds
of audio. No evaluation retry or second cloud pass was run.

| Measure | Faster-Whisper Small, CPU | Deepgram Nova-3, Hindi |
| --- | ---: | ---: |
| WER / CER | 82.46% / 58.82% | 100% / 100% (empty transcript; not a recognition-quality score) |
| Word edits | 22 substitutions, 24 deletions, 1 insertion / 57 words | 57 deletions / 57 words |
| First partial | None | 697.9 ms, one sample |
| Signal-end to last caption | 20,470.5 ms, one sample | No final caption |
| Saved captions / capture overflow | 4 / 0 frames | 0 / 0 frames |
| Provider result | Local final captions persisted | One interim partial; no final; sanitized connection-interrupted error |

The Deepgram connection ended in `failed` after all 24.032 seconds were sent,
so WER/CER reflect missing output and cannot compare recognition quality.
Capture overflow was zero, but no final transcript was recovered. There were no
final word records or provider speaker IDs, so technical-term accuracy,
diarization, and live failover loss/duplicate rates are unmeasured. The
single-language Hindi fixture contains no annotated course-specific keyterms
and does not test Indian English or code-switching.

The short resource sample is not a stable provider comparison: local peak
process CPU was 343.9%, sampled machine-wide GPU utilization peaked at 32%
(1,219 MiB GPU memory), while the failed cloud run sampled 1,943.2% process CPU,
0% GPU utilization (1,193 MiB GPU memory). These peaks are noisy, system-level
snapshots and should not be used to infer expected lecture resource use.

For a rough public-list cost reference, the [Deepgram pricing page](https://deepgram.com/pricing)
lists streaming Nova-3 at $0.29/hour monolingual and $0.35/hour multilingual
on Pay as you go. At 24.032 seconds this is about $0.00194 or $0.00234,
respectively; actual billing depends on the account plan and was not available
for verification. No lecture-hour cost is established by this smoke sample.

The one request above was the only use of the fresh approval. It had a
30-second server-side audio ceiling and zero retries. The indicative
multilingual streaming list estimate is $0.35/hour: about $0.0013 for the
13.28-second stream or $0.0029 at the full cap. Deepgram's pricing page was
rate-limited during recheck, and the actual account rate/billing is unknown.
Any further live test requires fresh explicit approval. If approved, use one
request only, require a non-empty persisted final, zero duplicate captions,
zero capture/sample loss and a normal close; report WER/CER without claiming
an accuracy pass threshold from a single clip. Stop on any auth, connection,
timeout, quota or finalization failure and do not retry. Further evaluation
should compare the same licensed fixtures and report:

| Measure | Planned method |
| --- | --- |
| WER/CER and technical terms | Normalize with the protocol above; report edit counts, expected-term recall and spurious-term changes. |
| First partial and final latency | Capture fixture speech onset/end and the first partial/final WebSocket event. |
| Speaker diarization | Compare labeled speaker turns with a documented overlap policy; separately record local voiceprint identities. |
| Failover loss and duplicates | Inject bounded connection/auth/rate-limit/timeout failures; compare ordered saved text and audio offsets with the fixture. |
| CPU/GPU utilization | Sample process CPU/RSS and GPU utilization/memory during the identical paced replay. |
| Cloud cost | Record actual billed audio duration and apply the account's current rate; report the account-specific estimate and actual charge. |

Do not claim the application is classroom-ready from these local mocks or the
failed cloud samples. No additional live usage has been initiated after the
single approved request.

## Caption delivery P0 follow-up — offline only

The retained approved-run report confirms 11 interims, four final events,
13.28 seconds / 424,960 bytes / 415 chunks, one finalization acknowledgement,
metadata, and close code `1006`. It has no final transcript lengths or
per-stage queue counters, and the available provider error logs are empty.
Therefore the four finals' text cannot be recovered from the evidence.

The protocol-faithful mock exposed a concrete defect in both
`ProviderStreamingASR.push()` and `.flush()`: each constructed a
`StreamUtterance` without the required `gap_before` field. Injecting non-empty
finals immediately before stream closure through the real `App`, caption
WebSocket, transcript recorder, and client event consumer reproduced
`TypeError: StreamUtterance.__init__() missing 1 required positional
argument: 'gap_before'`; no caption reached persistence. Both construction
paths now provide `gap_before=0.0`. The same end-to-end replay now persists
and delivers the known final once. An abnormal close (`1006`) still correctly
marks the provider failed while preserving that accepted final.

Automatic fallback now drains queued cloud finals through the shared caption
path before closing the provider. The bounded recovery buffer discards audio
covered by accepted finals but preserves the unrecognized tail; it aligns
replay to 512-sample VAD frames, and reports any resulting boundary overlap
(256 samples / 16 ms in the deterministic test). Empty provider finals are
counted separately from normalization drops. Sanitized diagnostics now expose
provider finals/non-empty finals, queued/consumed/dropped events and queue-full
reasons; parsed/interim/final stream events; created utterances; normalization
inputs and empty-drop reasons; persistence attempts/success/failure; client
send attempts/success/failure reasons; plus the replay harness's independently
observed WebSocket line count. They contain no transcript text or API key.

Mocked coverage includes repeated interims, multiple and overlapping finals,
an exact duplicate, empty finals, Finalize/CloseStream, metadata, pending
events at shutdown, normal and abnormal closure, and automatic failover with a
pending final and remaining audio. The actual shared pipeline test confirms
one persisted caption equals one received `line` event. Current offline
verification: 128 backend tests pass; `compileall` passes; desktop and mobile
type-checks and production builds pass. No audio-bearing Deepgram evaluation
request was made for this follow-up. The initial test setup patched a duplicate
module instead of the runtime provider class, causing two WebSocket handshake
attempts with the dummy test key. Both were rejected with HTTP 401 before any
audio was sent. The test now patches the runtime provider and passes without
network access. These tests establish the application fix, not live account
compatibility, provider reliability, classroom accuracy, or readiness.

### Controlled live verification — approved one-pass result (2027-01-02)

Before execution, verified without displaying the credential that the server
key was configured, the endpoint was `wss://api.in.deepgram.com/v1/listen`
(India), and the fixture hash/reference matched. Exactly one audio-bearing
ClassSync caption replay was made; no retry or additional provider request
was made.

Fixture: checksum-verified clean English FLEURS, mono 16 kHz PCM16, 6.54 s,
SHA-256 `c4120b0b7d6729f4e66e63c96f1c847d425762ca4f69807febe8477e62e68fbd`.
The 1.024 s tail was retained as an exact partial final capture frame instead
of padding it to another 512-sample frame. The shared browser-capture/session
pipeline submitted and sent exactly 121,024 samples = 242,048 bytes = 7.564 s
in 237 chunks, within the authorized maximum. Capture expected/received
samples matched; no overflow or sample loss occurred.

| Stage / measure | Observed |
| --- | ---: |
| Interim / final provider results | 7 / 4 |
| Non-empty / empty final results | 2 / 2 |
| Final transcript characters | 79 |
| Parsed transcript / queued / consumed events | 11 / 11 / 11 |
| Provider dropped events / queue-full reasons | 0 / none |
| Stream utterances / empty-final candidates | 2 / 1 |
| Normalized captions / normalization drops | 2 / 0 |
| Persisted captions / persistence failures | 2 / 0 |
| Client-delivered captions / replay-observed `line` events | 2 / 2 |
| Duplicate finals suppressed / duplicate saved captions | 0 / 0 |
| First interim latency from speech onset | 994.1 ms |
| Signal end to last client caption | 990.4 ms |
| Finalize requests / acknowledgements | 1 / 1 |
| CloseStream requests / metadata events | 1 / 1 |
| Final provider state / WebSocket close code | `closed` / 1000 |

The replay compared saved transcript records with the client WebSocket
`line` events (IDs, timestamps, text, highlights and timing) and found an exact
match. Both non-empty finals produced one stream utterance each, and the two
resulting captions were each normalized, persisted and delivered once. Empty
provider finals remained separate from application normalization drops.

**Reference (15 words):** “When you call someone who is thousands of miles
away, you are using a satellite.”

**Persisted transcript:** “When you call someone who is thousands of miles
away, you are using a satellite.”

WER and CER were both 0.0% for raw ASR and post-processing (0 substitutions,
0 deletions, 0 insertions). This score is valid for this checksum-verified
read-speech fixture only; it is not an Indian-English, technical-term,
classroom-noise, diarization or classroom-readiness result.

At the previously cited multilingual list rate of $0.35/hour, 7.564 seconds
is an estimated $0.000735, rounded to **$0.00074**. The account rate and actual
invoice were not available.

Reproduce the fixture generation and hash verification as above. Any further
cloud evaluation requires fresh explicit approval, remains capped at one
request per approval, and must not automatically retry. A single successful
read-speech delivery pass does not establish classroom quality or production
readiness.

## Classroom intelligence sprint — evaluation readiness (2027-01-02)

### Fixture inventory and consent requirements

| Target condition | Available evidence | What is still needed |
| --- | --- | --- |
| Indian-English technical lecture | No verified human fixture. The checked-in legacy `eval/manifest.json` describes tone WAVs; its text scores are invalid. | A consented, 5–10 minute adult-speaker lecture with verified verbatim reference and technical-term list. |
| Natural Hindi-English code-switching | FLEURS splices and legacy Hinglish tone prompts are not spontaneous bilingual speech. | A bilingual speaker naturally switching within phrases; transcript preserves the spoken language/script. |
| Classroom background noise | Seeded white-noise mixtures are controlled stress tests, not classroom ambience. | A separately consented real-room ambience recording, or an explicitly synthetic mixture that is never called classroom evidence. |
| Teacher/student interaction | No verified interaction fixture. | Consenting adult teacher/volunteer speakers with turn and overlap labels. Do not record students or minors without the applicable guardian and institutional approvals. |
| Multiple speakers | Synthetic SAPI voices are sequential, not a diarization benchmark. | Several consented speakers, varied distances, turn changes and labeled overlap. |
| Long continuous lecture | No verified 5–10 minute lecture. | A complete, annotated lecture; retain long pauses and do not edit out difficult speech. |
| CS/engineering terms and acronyms | Clean SAPI technical speech and course-term unit cases only. | Human-spoken glossary terms, acronyms and expansions, plus an independent verified reference. |

The FLEURS speech fixtures are licensed read speech and remain useful for
language smoke tests. The Windows SAPI fixtures, seeded noise and language
splices are synthetic probes. Neither type represents Indian-accented
spontaneous classroom speech. The existing `eval/audio/clip_*.wav` files have
no source/license/consent provenance and are excluded from accuracy claims.
No real classroom fixture was created or assumed in this sprint.

### Recording and annotation protocol

Record a 5–10 minute technical lecture from adults who have agreed to the
specific recording purpose. A suggested six-minute script outline is:

| Time | Prompt |
| --- | --- |
| 0:00–1:00 | Introduce a CS/engineering topic and state its learning objective at a natural pace. |
| 1:00–2:00 | Explain two definitions and pronounce their technical terms and acronyms naturally. |
| 2:00–3:00 | Explain a formula or code fragment and work one example aloud. |
| 3:00–4:00 | Explain a common misconception and a related glossary term without reading a term list. |
| 4:00–5:00 | If the speaker is bilingual, explain a concept with natural Hindi-English code-switching; do not force an accent or translate a prepared English sentence. |
| 5:00–6:00 | With another consenting adult, take a short question and answer, including one natural turn interruption if comfortable. |

For longer clips, continue the technical explanation to 10 minutes and retain
natural short/long pauses. Do not stage room noise and label it real classroom
noise. Record clean speech and any ambience/noise-only probe separately when
possible. Capture lossless PCM WAV; preserve the original and record channel
count, sample rate, bit depth, microphone distance, room condition, clipping
and any resampling/downmix procedure. Store audio and references outside Git.

Get recording consent from every audible participant. Voiceprint enrollment
requires separate opt-in; cloud transcription requires separate third-party
consent plus per-recording cloud authorization. Use speaker pseudonyms, not
names, in labels. Keep consent records private and out of the fixture
repository. For each clip, manually verify the verbatim transcript against
the audio, including Devanagari/Latin script choice, acronyms, code switches
and technical terms. Annotate speech intervals, speaker turns, overlap, and
term spans separately; keep corrected text separate from raw reference text.

The VAD harness accepts a private JSON annotation such as this schema example
(the values below are placeholders, not captured evidence):

```json
{
  "sample_rate_hz": 16000,
  "speech_intervals": [
    {"start_s": 0.42, "end_s": 2.76},
    {"start_s": 3.10, "end_s": 4.25}
  ]
}
```

### VAD and speaker evaluation

`backend/service/vad.py` currently uses stateful Silero VAD with configurable
on/off thresholds, minimum speech, minimum silence, maximum utterance and one
shared `pad_ms` for pre-roll and post-roll. The current values are
0.35/0.22, 180 ms, 360 ms, 5,500 ms and 160 ms. These defaults were **not**
changed: there is no verified speech-interval corpus covering quiet speakers,
real noise, pauses or clipping on which to justify a tuning.

`eval/bench_vad.py` runs the same WAV and annotated speech intervals through
the `current`, `quiet`, `noise_rejection`, `short_pauses`, `long_pauses`,
`short_padding` and `long_padding` candidate profiles. It reports 10 ms
speech precision/recall, false-positive speech seconds per non-speech minute,
uncovered speech, boundary clipping, onset latency, rejected audio, forced
splits and real-time factor. Example:

```powershell
& .\.venv\Scripts\python.exe eval\bench_vad.py $wav $annotations --profiles current quiet noise_rejection short_pauses long_pauses short_padding long_padding
```

The profiles are controlled candidates, not recommended settings. No
real-audio profile comparison is reported until an annotated, consented WAV is
available. In particular, a synthetic noise mix cannot establish false
activation performance in a classroom.

Local speaker identification uses ERes2NetV2 embeddings and is disabled by
default; recording startup requires voiceprint consent before enabling it.
Deepgram `diarize_model=latest` is enabled, and its word metadata is retained
in the ASR provenance. Caption speaker IDs still come from local
voiceprint-based clustering, however; a final caption that spans a speaker
change is not currently split by Deepgram's word-level speaker labels.
Default “Instructor”/“Student” labels are role heuristics, not verified roles
or real identities. Short or unembeddable segments can inherit the previous
local speaker with confidence 0.0; live captions now display “Unknown speaker”
for disabled identification or zero-confidence attribution unless the speaker
has a manual name. Identified/enrolled labels and manual names remain intact.
Neither DER nor voiceprint identification accuracy was measured on a
consented, annotated multi-speaker corpus.

Manual voiceprint enrollment through the admin API now also requires active
voiceprint consent; a regression test verifies that no embedding is written
without it and that enrollment works after opt-in. Identity continuity remains
limited to an explicitly labeled, consented account library. The current
cross-session registry implementation is not redesigned here and needs a
privacy review before any broader multi-account voiceprint deployment.

### Terminology, captions and downstream checks

Course hotwords, subject vocabulary, configured terms and learned corrections
feed Deepgram keyterms and the local correction path. Final captions retain
raw text and correction provenance; term accuracy must be reported separately
on raw and corrected transcripts, including both expected-term misses and
spurious/meaning-changing corrections. Existing synthetic terminology scores
do not establish human Indian-English or code-switch recognition.

The existing `Highlighter` runs when final text is emitted; unstable interim
partials update the transient partial caption and do not create saved
highlights. Desktop and mobile consume the same `highlight_spans`; their
TypeScript records now agree on optional category and score fields. Sentence
segmentation and topic boundaries remain unscored on real lecture turns.

Nova-3 multilingual mode is configured as `language=multi` with `en`, `hi` and
`mr` language hints. Deepgram's current
[Nova-3 multilingual documentation](https://developers.deepgram.com/docs/nova-3-language-prompting)
describes 55 supported languages, Hindi/Marathi and native within-conversation
language switching; hints bias detection and are not subtitle translation.
The current provider query and test confirm these hints and course keyterms.
The prior successful live request was a single clean English read-speech
fixture, so it says nothing about code-switch accuracy, timestamp language
consistency or diarization.

Ollama remains the default local LLM provider; study generation explicitly
requires local Ollama, and existing study-contract tests cover transcript
evidence, saved source records, summaries, flashcards, quizzes and course
references. No study-generation implementation changed in this sprint.

### Technical intelligence sprint — 2027-01-02

- Course glossary input now accepts comma/newline-separated phrases while
  legacy space-separated single words still work. Explicit course terms are
  sent first in Deepgram keyterms; stored uploaded-file indexes are used only
  when the filename/topic matches the active course or selected subject.
  Stored syllabi are searched by the active course/title/subject. Vocabulary
  extraction is deterministic and local. These extracted-document terms bias
  recognition and highlighting but are deliberately excluded from local
  transcript replacement. Local correction remains limited to configured
  vocabulary, conservative unique one-edit phrase matches, contextual aliases,
  and exact spoken acronym-letter sequences.
- Every persisted caption retains the original ASR segment separately from
  the corrected `text`; existing correction provenance and raw/corrected
  benchmark separation remain in place. A deterministic four-case text
  fixture measured expected-term presence at **0/4 before correction and 4/4
  after correction**. This measures only those curated correction examples,
  not ASR accuracy, real lecture term accuracy, or correction precision on
  natural speech.
- Final captions alone are highlighted; interim text remains transient. The
  rule engine already covers course terms, definition cues, emphasis,
  deadlines and a limited formula pattern, caps spans at four per line, and
  persists offsets with each transcript record. Desktop live/history views
  render spans; mobile live views already did, and saved mobile transcript
  history now renders the same persisted spans. No measured relevance rate is
  available for real lecture audio.
- Caption sentence splitting now recognizes spaced English periods while
  preserving decimals and common abbreviations. VAD pauses and speaker changes
  still define boundaries; optional smart segmentation can merge whole-sentence
  fragments, but topic transition quality is not measured and streaming mode
  still uses provider/VAD segmentation rather than semantic topic detection.
- Nova-3 `language=multi` with `en`, `hi`, and `mr` hints is multilingual
  recognition, including possible code-switching; it does not translate.
  Subtitle translation is a separate source/target-language operation in the
  translation pipeline. No new multilingual/code-switch accuracy result was
  produced. Study-material generation remains unchanged and consumes saved
  corrected transcript text; existing study-contract tests continue to check
  source evidence and references.
  Documents with generic or unrelated filenames/topics are not automatically
  associated with a course.
- Verification: backend suite **144 passed**; `compileall backend eval`,
  desktop/mobile type-checks, desktop/mobile production builds, and
  `git diff --check` passed. Builds emitted existing Vite configuration,
  stale Browserslist and chunk-size warnings. No Deepgram request was made.

### Approval-gated live benchmark — not run

No live request was made for this sprint. After receiving a consented,
annotated lecture excerpt and **fresh explicit approval**, the proposed
benchmark is one ClassSync pipeline replay with a hard maximum of **300
seconds total audio in one request**, including its ending silence. At the
previously cited multilingual list rate of $0.35/hour, the maximum estimated
usage is **$0.0292**. No retries, second clip or automatic re-connection with
audio are allowed. The same local audio is then scored offline with
Faster-Whisper; raw/corrected WER/CER, term accuracy, caption delivery,
latency, VAD, speaker turns and resource usage are reported independently.
The live request requires every audible participant's recording/cloud
permission and may verify caption delivery, but one five-minute sample still
cannot establish classroom readiness.

### Phase 06 - Multilingual ASR implementation (offline/mock only)

The backend and both clients now consume `shared/asr_languages.json`. The
canonical table is:

| Selection | Deepgram Nova-3 | Faster-Whisper |
| --- | --- | --- |
| Follow translation source | Resolves to an allowed profile | Resolves to the same profile |
| English (India), `en-IN` | `en-IN` | `en` |
| Hindi, `hi` | `hi` | `hi` |
| Marathi, `mr` | `mr` | `mr` |
| Mixed, `mixed` | `multi`, hints `en`, `hi`, `mr` | One allowed detected language per VAD chunk |

Deepgram documentation identifies Hindi and Marathi in Nova-3's multilingual
language list and supports repeated Nova-3 `keyterm` parameters with
`language=multi`. Language hints bias recognition but do not restrict the
model from transcribing another supported language it hears. Its
code-switching guide recommends `endpointing=100`; the monolingual default
stays at 450 ms. See
[Nova-3 multilingual code-switching](https://developers.deepgram.com/docs/multilingual-code-switching),
[models and languages](https://developers.deepgram.com/docs/models-languages-overview),
and [keyterm prompting](https://developers.deepgram.com/docs/keyterm).

The installed Faster-Whisper 1.2.1 signature was checked locally: it accepts
`hotwords: Optional[str]`, which is used as a prompt. Course-matched terms now
reach that prompt with a 32-phrase/768-character bound; this is recognition
bias, not a guarantee or measured accuracy improvement. Indic term extraction
preserves source spelling and combining marks. Automatically extracted
material terms remain excluded from automatic transcript correction.

Offline mixed recognition detects a language per VAD chunk, not at every
within-chunk language switch. The UI exposes this limitation. If the model
does not expose multilingual detection or no allowed candidate is returned,
the current decoder may use its normal per-chunk auto-detection. No multilingual
WER, CER, latency, or accuracy result is claimed. Subtitle translation was not
changed, and no live audio was sent during Phase 06.

**Verification:** 168 backend tests passed, including canonical/provider
mapping, invalid-language rejection, provider failover/recovery language
retention, Deepgram query parameters, Faster-Whisper hotwords, and Indic
vocabulary fixtures. Backend/evaluation compilation, both client type-checks,
both production builds, and `git diff --check` passed.

**Next live evaluation, approval required:** use one consented, reference-
transcribed technical lecture excerpt containing Indian English, Hindi,
Marathi, and code-switch sections. Cap the single Nova-3 multilingual request
at 300 seconds total, with no retries; score language-section WER/CER,
technical-term accuracy, caption delivery, finalization, and latency, then
run Faster-Whisper locally on the same file. At the previously documented
$0.35/hour rate the cap is approximately $0.0292; reconfirm current account
pricing before approval. One excerpt is diagnostic, not classroom-readiness
evidence.

### Phase 07 - Subtitle translation status

Subtitle translation remains separate from Nova-3/Faster-Whisper speech
recognition. Phase 07 uses the shared `shared/translation_languages.json`
catalog and a local-only Ollama adapter; no audio was sent to Deepgram or
Alibaba Gummy. English, Hindi, and Marathi are wired in the clients and
backend, but "available" does not imply that translation quality has been
validated. The installed Qwen 2.5 3B evaluation found serious technical-term,
formula, and negation errors; Qwen 2.5 7B retained similar risks, and Qwen3
4B failed the strict response contract. See
[`TRANSLATION_EVAL.md`](TRANSLATION_EVAL.md) for fixture outcomes, latency,
resource measurements, and limitations. No translation WER/CER or semantic
accuracy score is claimed because fixture references have not been
independently reviewed. The original caption remains the saved source of
truth.
