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

## Deepgram Nova-3 integration status — January 2, 2027

The backend now constructs a Nova-3 Listen WebSocket request for the configured
India endpoint, sends native 16 kHz mono PCM16, and handles interim/final
`Results`, `UtteranceEnd`, KeepAlive and graceful `CloseStream`. Mixed mode
requests English, Hindi and Marathi language hints. Final word timestamps,
confidence, language and provider speaker IDs are carried into transcript
provenance. Course vocabulary is sent through the Nova-3 `keyterm` parameter.

This is a transport/contract implementation checkpoint, **not an ASR evaluation**.
Automated tests use fabricated protocol events and a test-only key; no audio was
sent to Deepgram. Therefore there are no Deepgram WER/CER, technical-term,
diarization, quality, latency, resource or cost measurements to compare with the
local Faster Whisper baseline above. Cloud account access and combined regional
feature compatibility remain unverified. The feature stays opt-in and disabled
by default; do not treat this section as classroom acceptance.
