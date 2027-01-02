# Subtitle translation evaluation — Phase 07

## Scope and safety

The live caption translator uses only the configured loopback Ollama endpoint;
it does not send captions to Deepgram, Alibaba, or another cloud provider.
Deepgram Nova-3 and Faster-Whisper ASR code paths were not changed in this
phase. No model was downloaded and no dependency was installed.

The canonical catalog is `shared/translation_languages.json`. English (`en`),
Hindi (`hi`), and Marathi (`mr`) are the only implemented source/target
languages; `auto` is a mixed English/Hindi/Marathi source hint. The catalog's
`validated` flag means the language is wired through the current API and UI,
not that translation quality has been validated. All other legacy language
choices remain visible as unavailable and are disabled in the recording
controls. Old unsupported desktop preferences migrate to the catalog defaults
instead of silently selecting Chinese or another unrelated language.

## Deterministic local model benchmark

Ran the production `TranslationAdapter.translate_text` contract serially once
per fixture and model against the ten inputs in
`eval/translation_fixtures.json`. All three Q4_K_M models were already
installed; no model registry pull was performed. Before and after each model,
the other loaded Ollama models were unloaded. Each model ran alone, with a
90-second per-call timeout and no retry. The ClassSync backend was not running
(port 5901 was closed), so contention with other ClassSync services was not
measured.

Fixture coverage: English→Hindi and English→Marathi engineering terms;
Hindi→English and Marathi→English; Hindi/English and Marathi/English
code-switches; an equation; CPU/RISC-V terminology; negation and numeric
values; and Hindi text already in the target language. References are
hand-authored fixture strings but have **not** been independently
human-reviewed. No WER, CER, or aggregate semantic-accuracy percentage is
claimed.

| Local model | Fixture outcomes | First-call latency | Ten-call total | Host available RAM, start → minimum (drop) | GPU / VRAM |
| --- | --- | ---: | ---: | ---: | --- |
| Qwen 2.5 3B | 9 distinct outputs; 1 correctly marked already-target | 10.282 s | 43.694 s | 7.57 → 5.48 GiB (2.09 GiB drop) | GPU use peaked at 1,078 MiB; Ollama reported 0 MiB model VRAM |
| Qwen3 4B | 0 accepted; all 10 rejected by the required response contract | 24.271 s to first rejected response | 178.819 s | 7.59 → 4.15 GiB (3.44 GiB drop) | GPU use peaked at 1,104 MiB; 0 MiB model VRAM |
| Qwen 2.5 7B | 8 distinct outputs; Hinglish and already-target cases failed | 20.854 s | 91.378 s | 7.45 → 2.49 GiB (4.96 GiB drop) | GPU use peaked at 1,136 MiB; 0 MiB model VRAM |

The service ran the models on CPU; the Qwen3 4B and Qwen 2.5 7B runs were
slower and their exact output sizes do not imply GPU acceleration. RAM figures
are host-wide sampled availability deltas, not process-attributed allocations;
VRAM is GPU-wide peak usage while Ollama reported zero model VRAM. The Qwen 2.5
7B run left only 2.49 GiB available, which is an unsafe margin for concurrent
ClassSync services on this machine. All benchmark models were unloaded after
testing.

### Manual quality observations

These are observations of this tiny, unreviewed fixture set, not scores:

- Qwen 2.5 3B often produced fluent-looking but materially wrong translations.
  For example, its English→Hindi output mangled “gradient of the loss
  function”; its equation output changed `2x` into a Hindi word meaning
  multiplication followed by `3`; and its acronym case kept `CPU`/`RISC-V`
  while corrupting the instruction meaning. Its negation output was awkward
  and unreliable. It translated the two Indic→English examples more
  faithfully.
- Qwen 2.5 7B improved the two Indic→English and Marathi-English mixed
  examples, and preserved the equation in its formula case. It still changed
  “loss function” to a term meaning “commitment function,” returned corrupted
  Marathi engineering text, distorted the CPU/RISC-V sentence, and did not
  reliably recognize already-target Hindi.
- Qwen3 4B did not satisfy the adapter's strict JSON/status contract for any
  fixture. Its outputs were rejected and never presented as successful
  translations. This is a model/adapter compatibility failure, not a
  measurement of its underlying translation quality.

The existing 3B model is therefore **not adequate for dependable technical
subtitles**. The larger local model did not remove technical-term risks and
substantially reduced host-memory headroom. The shipped UI now explicitly
labels local translation experimental and asks users to verify terms,
equations, numbers, and negation. Users should preserve and consult the
original caption; no translation is allowed to replace it.

## Implemented lifecycle and client behavior

- A single-worker per-recording queue translates finalized captions only.
  Original captions are emitted immediately. Pending work is bounded; queue
  saturation, local-model unavailability, timeouts, and persistence failures
  are surfaced with status/error events.
- Translations are persisted separately from the original transcript before
  delivery. A bounded stop-time drain marks unfinished items `cancelled`;
  saved translation statuses and translations are restored on reopen.
- Desktop and mobile provide original, translated, and bilingual display
  modes. Failed, unavailable, or cancelled saved captions can be retried
  without retranscribing audio. Duplicate retries for one caption are rejected
  while in flight; retry concurrency is capped.
- The standalone Meeting Translator now requires an authenticated account,
  explicit per-session Alibaba Gummy authorization, and active account-level
  third-party cloud consent. The server rechecks consent before forwarding
  every audio frame and closes the translator on withdrawal. No Gummy request
  was made.
- Study-material inputs remain the saved original/corrected transcript, not
  the separate translation store. Existing study grounding behavior is
  unchanged.

## Verification

Added deterministic backend coverage for shared catalog use, unsupported
language rejection, local-only translation, strict responses and no retries,
queue ordering/deduplication/backpressure, bounded stop handling, persistence
failure, saved-session restoration, retry idempotence and status persistence,
session isolation, and Meeting Translator authentication/consent/revocation.
The actual full-suite count and client build/type-check results are recorded in
`ENGINEERING_CHECKPOINT.md` after final verification.

## Remaining evaluation work

Before treating any language pair as quality-validated, obtain
independently-reviewed, consented English/Hindi/Marathi technical captions and
references. Score human-reviewed semantic completeness, terminology,
negation, equations, names and numbers separately; include code-switching and
longer live captions. Repeat latency and peak RAM/VRAM measurements with the
backend and other intended ClassSync services active, while preserving
headroom. Do not promote Qwen 2.5 7B as the default on the current 6 GiB GPU
without a concurrency/resource acceptance test. Qwen3 4B requires a separate
adapter-compatibility investigation before any quality comparison.
