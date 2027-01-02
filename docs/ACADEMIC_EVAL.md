# Academic intelligence evaluation

## January 2, 2027 — study quality and model comparison

```powershell
& .\.venv\Scripts\python.exe eval/study_quality.py --models qwen2.5:3b --rich
& .\.venv\Scripts\python.exe eval/study_quality.py --models qwen2.5:3b qwen3:4b qwen2.5:7b
& .\.venv\Scripts\python.exe eval/study_quality.py --startup-only
& .\.venv\Scripts\python.exe eval/course_quality.py
```

The model runs use authored engineering statements rather than classroom
recordings; native Ollama schema generation, 4096 context, temperature zero,
seed 42, CPU runners, sequential model residency, and Qwen 3 non-thinking
mode. Timings are one trial and not throughput estimates. The comparison
below was captured before adding the causal-question check discovered in the
final browser spot check.

| Local model | Cards (of 5) / wall time | MCQs (of 5) / wall time | Peak host used RAM | Cold / warm citation probe |
| --- | ---: | ---: | ---: | ---: |
| Qwen 2.5 3B | 5 / 20.86 s | 3 / 35.05 s | 13,305 MiB | 3.77 / 1.11 s |
| Qwen 3 4B | 4 / 38.12 s | 4 / 47.09 s | 13,894 MiB | 7.68 / 1.60 s |
| Qwen 2.5 7B | 5 / 82.83 s | 1 / 93.00 s | 15,164 MiB | 12.71 / 2.69 s |

RAM is whole-host sampled usage, not exclusive model allocation. Ollama
reported zero model VRAM for all three. GPU Ollama was not benchmarked: this
installation uses the CPU runner; the RTX 3050 stays available for Whisper.
The 7B comparison hit one card and two quiz request timeouts. Qwen 3 lost
items whose questions exposed the answer; 3B quiz losses included duplicate
choices. Each model answered the tiny exact-citation startup probe. 7B also
passed the covered and uncovered native Q&A probes. All three returned the
English/Hindi/Marathi JSON shape; spot review found awkward wording and
semantic errors in Indic text, so fluency and factual quality are unverified.
Keep Qwen 2.5 3B as default.

### Yield and failure modes

- Original short rerun: four generated cards yielded one accepted card;
  two quiz responses yielded none. Both returned parseable JSON. Observed
  problems were copied placeholders, wrong reference IDs and unsupported
  answer options. A separate historical run accepted four MCQs.
- With source-bound generation, an early matched short run accepted 5/5
  cards and 5/5 MCQs; a later 3B run accepted 5/5 and 3/5, respectively.
  These are separate iterations, not a guarantee of fixed yield.
- The 24-concept timestamped 60-minute English fixture accepted **24/24
  cards** in 84.98 s (24 generated, no rejections or duplicates).
  With the final quiz validator it accepted **14/15 MCQs** in 102.85 s:
  16 generated, two rejected duplicate-option items, one repaired item, no
  deduplicated items. The response reports one omission and a partial status.
  Earlier, before distractor suggestions and targeted repair, only 4/15
  MCQs passed. This test does not measure educational usefulness or the
  semantic uniqueness of every possible answer.
- Timestamp coverage is tracked by selected/accepted concept IDs. Transcript
  text supplies the exact correct answer and explanation evidence, but the
  model can still write a weak question or misleading distractor. An observed
  unsupported “why” question prompted a deterministic validation rule. Full
  factual correctness, hallucination rate, semantic duplicate rate and
  difficulty balance require human annotation.

### Course, client and recovery checks

- Real loopback API: two authored 60-minute lectures contributed distinct
  timestamped references. Final summary returned HTTP 200 in 24.81 s and
  listed locally extracted PDF, DOCX, PPTX, syllabus, and whiteboard OCR
  sources. The other account saw no lectures and got 403 on attached files.
- Practice-paper smoke on the two-lecture fixture (before adding the final
  OCR repair and causal-question check) returned three MCQs and two short
  answers in 54.17 s, explicitly partial. It is not an official prediction.
- On the mounted production clients, desktop loaded cached cards and quiz
  items; mobile reloaded persisted cards after app restart, flipped one,
  and showed the correct answer and evidence when scored. Against an
  unreachable Ollama endpoint, cached reads returned five cards (HTTP 200)
  and forced regeneration returned HTTP 503. Account-scoped cancellation and
  progress were verified in the API test, not a long live browser load test.

Raw logs in `%TEMP%`: `classsync-study-original.jsonl`,
`classsync-study-models.jsonl`, `classsync-study-qwen3.jsonl`,
`classsync-study-qwen7.jsonl`, `classsync-study-startup.jsonl`,
`classsync-study-rich-v2.jsonl`, `classsync-study-rich-quiz-final.jsonl`,
`classsync-course-all-sources.jsonl`, and `classsync-study-offline-cache.jsonl`.

## Reproduce

Run from the repository root. The first command needs no model, network, or
classroom data. The second uses the already installed local Qwen 2.5 3B.

```powershell
& .\.venv\Scripts\python.exe eval/academic_quality.py
& .\.venv\Scripts\python.exe eval/academic_quality.py --ollama
& .\.venv\Scripts\python.exe -m pytest backend/tests -q
```

The fixtures are authored engineering examples, not a sample of real
classroom recordings. Do not interpret these scores as classroom accuracy.
The baseline used `de150a1` highlighting and correction code against exactly
the same fixtures and curriculum vocabulary.

| Rule metric | Before | After |
| --- | ---: | ---: |
| Term correction precision | 5/7 (71.4%) | 6/6 (100%) |
| Term correction recall | 5/6 (83.3%) | 6/6 (100%) |
| Valid phrase false-positive rate | 2/6 (33.3%) | 0/6 |
| Intended target-term errors | 1/6 | 0/6 |
| Exact highlight span precision | 2/2 (100%) | 7/7 (100%) |
| Exact highlight span recall | 2/7 (28.6%) | 7/7 (100%) |

Target-term errors exclude false substitutions on the separate negative set,
which are reported as false positives. This is a regression fixture, not a
real-ASR technical term error-rate estimate. It covers guarded context and
lookalike phrases, not all supported subjects or languages.

## Local model results after recovery

One run per duration, CPU-only Qwen 2.5 3B (Q4_K_M, 4096-token runner), on
the i5-13450HX host. The timed transcripts repeat three distinct engineering
facts at the start, middle and end; duration is represented by timestamps,
not real audio. The first implementation timed out at 30/60/90 minutes.
The bounded local extraction and one synthesis call produced:

| Synthetic lecture | Lines | Evidence sections | Overview / source phrase hits | Wall time |
| --- | ---: | ---: | ---: | ---: |
| 15 minutes | 30 | 1 | 3/3 and 3/3 | 46.54 s |
| 30 minutes | 60 | 2 | 3/3 and 3/3 | 26.84 s |
| 60 minutes | 120 | 3 | 3/3 and 3/3 | 31.70 s |
| 90 minutes | 180 | 5 | 3/3 and 3/3 | 27.99 s |

The prior stabilization 60-minute probe missed one checked phrase, but used a
different prompt and is not a matched latency comparison. Excerpts verify
source membership; they do not certify every AI overview claim. The runner
context is read when available, with configurable fallback and conservative
byte and output-token budgets. Supporting notes are explicitly supplementary.

- Three-minute, six-line synthetic lesson: 1 valid flashcard in 22.44 s and
  4 valid MCQs in 38.75 s. Sparse card yield is a remaining defect; this is
  validation yield, not a measured accuracy or distractor-plausibility score.
- Tutor returned one deduplicated verbatim citation for the TLB question in
  5.68 s. An unrelated photosynthesis question abstained without model inference.
- API contract tests cover malformed output repair, invalid and duplicate
  MCQ options, foreign citation IDs, authorization, source change detection,
  and persistence with the model unavailable after the app is re-created.

## Human acceptance checklist (pending unless noted)

- [ ] Audit summary claims, definitions, formula operators, examples, and
  deadlines against full real 15/30/60/90-minute transcript references.
- [ ] Review cards for useful difficulty balance, coverage and answer quality;
  review quizzes for distractor plausibility and exactly one correct option.
- [ ] Ask timestamp, comparative, and unsupported questions across lectures.
  Evaluate missed evidence, factual precision and incorrect abstentions.
- [ ] Reopen edited lectures, confirm excerpt timestamps, verify user-accepted
  terminology and measure real correction and highlighting precision.
- [ ] Verify recording and share updates on physical devices and reconnects.
  A browser-rendered shared fixture currently passes; physical clients do not.
- [ ] Rehearse disconnected operation, course summaries and practice exams,
  resource contention for long jobs, and cancellation with no live overruns.

Raw local logs: `%TEMP%/classsync-academic-baseline.json`,
`classsync-academic-eval.jsonl`, `classsync-academic-final.jsonl`, and
`classsync-academic-live.jsonl`.
