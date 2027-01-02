# Engineering checkpoint — January 1, 2027

## Academic quality upgrade — P6/P7 finalized January 2

- Recovered all three model results after T3 restarted. Qwen 2.5 7B completed
  5/5 cards and 1/5 MCQs, much slower than 3B and 4B. Retained Qwen 2.5 3B.
  Recorded sequential cold/warm/host RAM measurements in the evaluation report.
- Final 24-concept rich quiz replay accepted 14 of 15 at 102.85 s. In the
  corresponding card probe, 24 of 24 passed in 84.98 s. The remaining quiz
  omission is surfaced; no validation bypass or invented terms were added.
- Local course API accepted PDF/DOCX/PPTX, syllabus and repaired OCR into a
  two-lecture summary; foreign attachment access returned 403. The scoped
  practice-paper run was partial. Actual course source and model data are
  recorded in `docs/ACADEMIC_EVAL.md`.
- Reopened the saved study set on desktop and mobile; fixed the standalone
  mobile Study route to read cache before generation. Flipped a card and
  scored an MCQ in the mounted mobile browser. The temporary server was
  restarted, then verified against an unreachable model endpoint: cached
  reads succeeded; generation failed with a clear HTTP 503.
- Full regression: 98 backend tests pass, both mounted production builds
  pass, `git diff --check` passes. No ASR/configuration changes, commits or pushes.
- Next: independent real-lecture quality review, broader multilingual and
  OCR correctness evaluation, and end-to-end physical classroom/offline
  acceptance. Long active-batch inference is not immediately preemptible.

## Academic quality upgrade — P0 yield

- Saved a verified working-tree backup at
  `C:\Users\vishal\ClassSync-study-20270101-230743`.
- Re-ran the old short fixture. Qwen 2.5 3B produced parseable JSON, but used
  literal placeholder questions/answers, assigned quotes to the wrong lines,
  and supplied quiz answers absent from its cited evidence. Observed old yield:
  1 card in 30.71 s and zero valid quiz items in two attempts on this rerun.
  The previous separate run produced 4 MCQs. No evidence implicated a timeout
  or clipped response in the instrumented short run.
- `study_generation.py` selects distinct timestamped clauses; source quotes
  and correct answers come from those clauses, not the model. Native Ollama
  schema generation writes questions and distractors in batches of four.
  Bounded retries request only missing concepts, with explicit rejection and
  accepted-count telemetry. Focused academic tests: 14 passed.
- Same short fixture on Qwen 2.5 3B: 5/5 cards (17.72 s) and 5/5 MCQs
  (32.36 s; one repaired item). Logs: `%TEMP%/classsync-study-original.jsonl`
  and `%TEMP%/classsync-study-improved.jsonl`. Independent question-quality
  review and 60-minute rich-content evaluation remain pending.
- Next: stage Qwen 3 4B and Qwen 2.5 7B, run matched sequential benchmarks,
  and wire progress/cancellation to the existing clients.

## Academic quality upgrade — P1–P5 working checkpoint

- The 24-concept, 60-minute timestamped English fixture reached 24/24 cards
  in 84.98 s and 13/15 MCQs in 87.52 s on CPU Qwen 2.5 3B. Providing
  candidate distractors raised quiz acceptance from 4/15 without relaxing
  rejection checks. The final quiz had two rejected duplicate-option items.
- On the matched short comparison, Qwen 2.5 3B accepted 5 cards / 3 MCQs
  (20.86 / 35.05 s); Qwen 3 4B non-thinking accepted 4 / 4 (38.12 / 47.09 s).
  Both emitted multilingual JSON, but fluent Hindi/Marathi quality is not
  established. The 7B pull is still in progress. Keep 3B as normal default.
- Existing clients now show accepted/requested counts and can cancel between
  batches. Progress and cancellation are account-scoped; in-flight Ollama
  requests retain their bounded timeout. Valid study data remains cached by
  edited transcript/model; failed runs do not replace previous cache entries.
- Course summary and practice endpoints now use owned sources, retain lecturer
  timestamps and distinguish supplementary material and practice-only output.
  Real two-lecture synthetic API probe: summary 22.03 s, both lectures;
  mock 54.17 s, 3 MCQs and 2 short answers (partial). Another account received
  no transcript. The run exposed a stale OCR accessor; replaced it with the
  existing local RapidOCR adapter. PDF/DOCX/PPTX extraction contracts pass.
- Next: rerun the real course OCR probe, finish matched model/resource checks,
  and verify mounted browser flows and complete builds.

## Academic intelligence — P2–P7 resumed after restart

- Restarted the existing CPU-only loopback Ollama with the cached Qwen 2.5 3B
  model and cloud features disabled. The interrupted pass logged timeouts for
  30/60/90-minute synthetic inputs. Timestamped local extraction, deduplicated
  synthesis input and output-token bounds replaced repeated model extraction.
  The bounded run completed the 15/30/60/90-minute summaries in
  46.54/26.84/31.70/27.99 s, one synthetic transcript each. All three checked
  phrases appeared in both the source excerpt panel and generated overview.
- Study responses require exact source quotes and validated structures. Saved
  lecture study outputs now persist in an owner-scoped cache tied to the edited
  transcript. The tutor indexes only authorized lecture text in memory, returns
  exact excerpts, and does not contact a remote inference endpoint.
- API regression verifies cache reopen with Ollama unavailable, transcript edit
  invalidation, and rejection of a different account. Course-wide generation
  now shares local academic admission control; course quality is unverified.
- Local probes generated one valid flashcard, four MCQs, one verbatim TLB
  answer, and correctly abstained on an unrelated question. Fixture term
  precision/recall and highlight recall improved; full counts and baseline
  are in `docs/ACADEMIC_EVAL.md`. A final CUDA replay kept all three captions,
  two with highlights. Desktop shared view rendered four semantic marks;
  mounted mobile sign-in loaded. No physical client rehearsal.
- Full regression: 94 backend tests passed; both mounted web builds passed.
- Next: improve flashcard yield and collect consented engineering transcripts
  for independent term, highlight, correctness and end-to-end load scoring.
  Run real course-summary/mock-exam and fully offline acceptance separately.

## Academic intelligence — P0 highlighting

- Before edits, saved and verified a binary working-tree patch plus untracked
  files in `C:\Users\vishal\ClassSync-academic-20270101-191052`.
- `highlight.py` adds scored category spans, context rules, bounded repetition
  history and at most four non-overlapping spans. Mark remapping retains the
  metadata. Desktop transcript and shared read-only views use a common renderer;
  mobile preserves its span renderer. No Ollama call was added to live captions.
- `pytest backend/tests/test_ai_contracts.py -q`: 9 passed, including persisted
  offsets and contextual action/formula cases. Physical student devices and
  student live synchronization have not been verified.
- Next: add auditable local terminology corrections and evaluate against guarded
  positive and negative examples.

## Academic intelligence — P1 terminology

- `term_fix.py` now limits contextual aliases to local clause context and
  configured vocabulary; ambiguous aliases no longer fall through to phonetic
  matching. Added Round Robin and spelled CPU examples. Corrections have raw
  offsets, method, and heuristic confidence (not probabilities).
- `server.py` preserves source timestamps, raw text and corrections through
  direct and smart-segmentation finalization. Public caption events and the
  existing read-only share omit internal correction provenance.
- Next: finish fixture-based evaluation and upgrade long summaries, study
  items and the lecture tutor using authorized transcript evidence.

## Live multilingual follow-up

- Added a spoken-language selector to the desktop Whisper settings and
  mobile recording settings. Explicit Hindi/Marathi hints are separate from
  translation. Mixed English/Hindi/Marathi mode redetects each VAD chunk and
  selects the highest-scoring of those three languages. The legacy Hinglish
  source selection now routes to the same mixed profile; other defaults remain.
- Unrestricted language detection on the VAD chunks sometimes chose Urdu
  for Hindi and Indonesian, Gujarati or Bengali for Marathi. Testing a longer
  forced-split interval and wider beam produced inconsistent results, so
  neither is changed. The constrained mode does not classify within a chunk.
- Removed Latin-only decoding hints for chunks routed to Hindi or Marathi,
  retaining Devanagari-bearing hints and ordinary English decoding. A direct
  VAD ablation showed English hotwords worsened the Hindi probes, but had
  mixed impact on Marathi. Exact replay PCM conversion now supports float
  WAVs without rounding speech amplitudes to zero.
- The final paced WebSocket matrix uses Turbo INT8_FLOAT16, reads the four
  FLEURS fixtures and two splice fixtures, and scores persisted text. Raw
  results are written to `%TEMP%/classsync-live-multilingual`.
- Verified live WER versus the previous English default: Hindi 100.0→54.4%,
  Marathi 202.9→120.6%, English→Hindi splice 76.2→38.1%, and English→Marathi
  splice 751.5→81.8%. The Marathi control had extensive insertions.
  Retrying one substantially repeated Indic final removed 26 word edits
  on the shorter Marathi clip; the repeat guard is not applied to previews.
- Both mounted builds passed. No default ASR model, global VAD threshold,
  GPU fallback or translation policy changed. Next: collect genuine bilingual
  same-speaker recordings with within-chunk switches and calibrated Marathi
  references; use them to compare stronger candidate models. Classroom quality
  remains unverified.

## CUDA recovery — verified speech inference

- Windows now enumerates the RTX 3050 Laptop GPU (6144 MiB, driver 617.71).
  The driver's CUDA 13.4 capability is separate from the usable CUDA 12.9
  runtime. Project-local cuBLAS 12 and cuDNN 9.10.2 loaded successfully.
- The existing Python 3.11 environment (Faster Whisper 1.2.1, CTranslate2 4.9.5)
  reports one CUDA device and supports both requested compute types. No driver
  or runtime reinstall was needed.
- Three strict Small speech decodes per mode on the same 6.16 s SAPI fixture:
  CUDA INT8_FLOAT16 median 0.213 s (RTF 0.035), CUDA FP16 0.231 s (0.038),
  CPU INT8 1.727 s (0.280). All matched the reference. Approximate whole-GPU
  usage above the starting baseline was 386–390 MiB and 666 MiB, respectively.
  Raw reports: `%TEMP%/classsync-gpu-20270101/small-*.json`.
- Next: benchmark larger models separately, then measure multilingual accuracy
  and paced GPU captions. Larger model downloads go to the ignored D: model directory.

### First caption and accuracy results

- CUDA Small auto replay (three 6.16 s SAPI plays) stayed on CUDA,
  produced six matching live/saved lines, and had zero capture or ASR
  overflows. Preview P95 was 1.308 s and final P95 0.561 s. Adaptive was
  slower at 3.521 s and 0.720 s; raw reports are in the same temp directory.
- The two Hindi fixtures were decoded with identical model, compute mode,
  language and beam settings, with only the time-based token cap changed.
  WER dropped from 43/57 to 31/57 when the cap was removed. Doubling the cap
  produced the same result as removing it on these fixtures. The cap
  therefore stays on speculative previews only; finals use the model limit.
  Focused ASR suite: 16 passed.
- Staged Medium and Large V3 Turbo locally; also extracted two FLEURS Marathi
  clips from the validation Parquet and made English–Hindi and English–Marathi
  splice probes. Sequential model comparison is running. Next: run contention
  using CUDA Whisper with the existing CPU Ollama distribution.

### Sequential comparison (complete)

- Strict CUDA INT8_FLOAT16 benchmark passed for each model separately.
  Small / Medium / Turbo median English decode: 0.207 / 0.438 / 0.401 s.
  Whole-GPU post-decode samples: about 1206 / 1748 / 1774 MiB.
- Weighted Hindi WER: 54.39 / 45.61 / 38.60%; Marathi: 132.35 / 97.06 /
  91.18%. All models retained 12/12 terms on a clean SAPI engineering fixture.
  Whole-clip automatic language detection dropped the Marathi half of the
  splice for all models. Details and test limits are in `ASR_EVAL.md`.
- Added optional `ASR_MODEL` deployment override, default unset. No private
  deployment config changed. Replays accept explicit model, CUDA compute mode
  and strict CUDA device assertions.

### Contention and final verification

- `eval/replay_captions.py --device cuda --require-cuda --ollama-probe` used
  one CPU-only Ollama Qwen 2.5 3B request during each Small and Turbo replay.
  Small/Turbo final P95 0.620/0.786 s, preview P95 1.318/3.221 s,
  sampled GPU peaks 1296/1936 MiB (6144 MiB total), no overflow, six
  matching live/saved lines each. Ollama reported zero VRAM. Standalone Turbo
  final P95 0.798 s and first preview P95 1.447 s.
- `python -m pytest backend/tests -q`: 79 passed. `npm run build` passed with
  `BASE_PATH=/app/` and `BASE_PATH=/m/`.
- Decision: keep Small INT8_FLOAT16 with GPU auto, automatic previews and
  CPU fallback as the demo default. Keep Turbo optional for Hindi trials.
  Benchmark details and reproduction commands are in `PERF.md` and `ASR_EVAL.md`.
- Next: collect consented real multilingual classroom speech with reference
  transcripts, then test language switching through live VAD, multiple student
  clients, and sustained offline sessions. Do not mark classroom acceptance yet.

## P0 — CUDA diagnosis

- Read the stabilization, performance and acceptance docs. Preserved existing
  work as a verified binary patch against `de150a1` plus copies of untracked
  files in `C:\Users\vishal\ClassSync-cuda-checkpoint-20270101-172712`.
- `Get-CimInstance Win32_ComputerSystem` confirms Lenovo LOQ 15IRX9 (83DV);
  `Win32_Processor` confirms i5-13450HX. `Get-PnpDevice -PresentOnly -Class
  Display` lists only Intel UHD. The NVIDIA RTX 3050 6GB Laptop GPU entry and
  its audio controller are both `Present=False`, `CM_PROB_PHANTOM`.
- `nvidia-smi -L` and its GPU/VRAM/driver query both return insufficient
  permissions in a non-elevated shell. Installed `nvcuda.dll` file version is
  `32.0.16.1771`; an active driver/device pairing and VRAM are unverified.
- Repository `.venv` uses Python 3.11, Faster Whisper 1.2.1 and CTranslate2
  4.9.5. `CUDA_VISIBLE_DEVICES`, `NVIDIA_VISIBLE_DEVICES` and `CUDA_PATH` were
  unset. PATH had NVIDIA utility entries but no CUDA toolkit entries.
- After registering the project's DLL directories, `ctypes.WinDLL` loaded
  `cudart64_12.dll`, `cublas64_12.dll`, `cudnn64_9.dll` and `nvcuda.dll`.
  `cuInit(0)` returned 100 (no CUDA device), CTranslate2 counted zero devices,
  and `get_supported_compute_types('cuda')` failed for lack of a device.
- Blocker: Windows does not presently enumerate the NVIDIA GPU. The exact
  firmware/power/driver reason is unverified. Installing an inference runtime is
  not a fix for this evidence; no driver or dependency was changed.
- Human recovery: on AC power, check Lenovo Vantage GPU mode. If set to iGPU-only,
  select Hybrid (or dGPU mode if appropriate) and restart if prompted. Then
  confirm the NVIDIA adapter is present in Device Manager and run `nvidia-smi`
  from an elevated PowerShell if needed. If still absent, use Lenovo's device
  diagnostics/support to resolve enumeration before installing CUDA libraries.
- Next action once present: run both strict CUDA speech probes in `docs/PERF.md`
  and compare to CPU. Until then, keep CPU fallback and proceed with P1 on CPU.

## P1 ? bounded preview implementation

- Added opt-in `ASR_PREVIEW_MODE=adaptive`: one 48-frame (1.536 s) snapshot
  per VAD segment, skip silence/backlog, and defer new previews after slow ones.
  Epoch checks reject obsolete work before decode and before publication.
  Preview clearing does not remove finalized lines. CPU `auto` is unchanged.
- `python -m pytest backend/tests/test_local_asr.py -q`: 15 passed. Tests cover
  the window, cooldown, backlog, stale request and clearing a rejected preview.
- Paced replay (`classsync-smoke-sapi.wav`, 6.16 s, 3 repeats each, 4 CPU
  threads, Small INT8): `auto` final P50/P95/max = 20.742/22.448/22.448 s;
  `adaptive` = 21.685/27.173/27.173 s. Neither emitted a preview. `auto`
  produced 5 live/saved lines, `adaptive` 6; both reported zero ASR queue
  drops. ASR decode P50 was 8.699/8.392 s; queue P50 was 7.480/8.223 s.
  This did not reproduce the earlier 2.16 s P95 checkpoint even in `auto`.
  Do not change the default or attribute the across-session slowdown to the
  preview policy without a matched rerun. A running decode is not interruptible.
- Raw replay logs: `%TEMP%\classsync-cuda-auto.txt` and
  `%TEMP%\classsync-cuda-adaptive.txt`. Next P1 action: retest on a quiet host
  and add paced long-utterance cases after confirming normal decode speed.

## P2 ? multilingual smoke evaluation

- FLEURS dataset card identifies CC BY 4.0; the row API returned two Hindi
  validation clips (row 0/id 1602, row 1/id 1601). Hindi test and Marathi
  validation/test requests exceeded the dataset server's row scan allowance.
- Downloaded audio and references to `%TEMP%\classsync-fleurs-hi-validation`.
  Discarded first scores after detecting a PowerShell reference import encoding
  error. Re-imported via Python JSON and reran four CPU Small decode trials.
  Both settings: 43 edits over 57 words (75.44% WER), 48.87% CER, and no
  output on the digital silence probe. Added a checksummed fixture fetcher.
- Next action: expand to labeled multi-speaker classroom audio before changing
  VAD thresholds, speaker clustering, prompts, or language routing.

## P3 / P4 — VAD and highlight checks

- Direct Silero probes with example config: 10 s digital silence and 10 s
  synthetic 60 Hz tone each produced zero segments; the 6.16 s SAPI clip and
  a −20 dB copy each produced two segments with 224 ms beyond the padded end.
  These are smoke cases, not classroom VAD rates. No thresholds were changed;
  labeled speech boundaries, speaker identities and DER are pending.
- Fixed stale span offsets after AI corrections and when reopening edited
  transcripts. Desktop/mobile handlers consume updated spans. Re-anchoring
  preserves surviving cues and discards removed ones; it does not infer new
  cues for edits. Direct raw text and correction history are unchanged.
- `python -m pytest backend/tests/test_ai_contracts.py -q`: 6 passed, including
  a live-correction event and transcript reload regression. Actual desktop /
  mobile rendering and smart-segmentation provenance remain unverified.
- Next action: run the replay's new fixed-prompt Ollama probe and record CPU
  contention; no user transcript is sent in this probe.

## P5 ? local contention and long inputs

- Matched three-repeat replays after decode speed recovered: `auto` final
  P50/P95 2.338/2.373 s; `adaptive` preview 4.976/5.151 s (3/3) and final
  2.123/2.178 s; `auto` plus one Ollama generation final 3.562/3.794 s.
- Each mode emitted and saved 6 lines, with zero capture or ASR overflow and
  sampled queue depth 0. Replay RSS peaked at 645.5/647.0/646.7 MiB; host used
  RAM at 13183.4/13206.5/14750.8 MiB. The overlapping request produced 180
  tokens in 21.936 s. VRAM unavailable. Raw logs: `%TEMP%\classsync-batch-*.txt`.
- Added timestamped summary chunks and bounded reduction for oversized lecture
  inputs. The first real Ollama loop returned a summary for 30 min (45.16 s)
  but failed JSON at 15 and 60 min. Requested JSON response format in the adapter;
  reran the probes with results saved in `%TEMP%\classsync-lecture-lengths-json.jsonl`.
- JSON-mode rerun passed structural checks at 15, 30 and 60 minutes of
  synthetic timestamped text, in 28.66 / 44.28 / 44.88 s respectively
  (one run each, 30 / 60 / 120 lines). The two shorter outputs mentioned all
  three checked phrases; the 60-minute output mentioned two and missed the
  exact phrase `temporal locality`. Phrase presence is not a grounding score.
- Added single-job local web summary/study admission; returns a retryable 503
  if a recording or another academic generation is active. Running inference
  is not preempted. Q&A, translation and other routes are not covered by the cap.

## P6 / P7 — browser smoke and final verification

- Started an isolated loopback server with temporary records and database.
  `/app/course` and `/m/` returned HTTP 200. T3 preview snapshot timed out
  twice; headless Edge loaded both actual apps after building with
  `BASE_PATH=/app/` and `BASE_PATH=/m/`, respectively. The unprefixed build
  assets could not mount on those routes. No authenticated browser flows or
  physical input were exercised. Cached replay is not a full offline test.
- `python -m pytest backend/tests -q`: 78 passed. Mounted `npm run build`:
  desktop/mobile passed. See the acceptance checklist for remaining full-device,
  sustained recording and offline work. No commit or push.

## Deepgram P0 — Provider audit

- The existing Nova-2 provider produced placeholder text and had no network transport. Backend credentials are present. No audio or credentials were sent during the audit.
- Official Listen, Nova-3 language prompting, diarization, Audio KeepAlive, Your Data and Regional Endpoints references confirm repeatable hints for English, Hindi and Marathi, streaming `diarize_model=latest`, text KeepAlive every three seconds and `mip_opt_out=true`. India DNS resolved. Account access and combined feature compatibility still require an authenticated inference run.
- Pre-edit copies of the affected files are in `%TEMP%/classsync-deepgram-20270102-115301`. The working tree already contained uncommitted academic and ASR work.
- Implemented Nova-3 WebSocket audio transport with mono PCM16/16 kHz settings, multilingual hints, endpointing, KeepAlive, `CloseStream` drain, bounded audio/result queues, regional redirect rejection, usage cap, server-only environment credentials, and sanitized errors. Relevant course/topic terms now feed `keyterm`; final word timing, confidence, detected language and provider speaker IDs are retained in transcript provenance.
- Recording startup now preserves the selected Deepgram backend, requires per-recording cloud authorization plus account third-party consent when applicable, and exposes the online choice and authorization control on desktop/mobile. Local Whisper remains the default and Deepgram remains administrator-disabled in the sample config.
- Verification on January 2: `python -m pytest backend/tests -q` — 105 passed; desktop and mobile production builds passed. Seven focused provider tests cover authorization/configuration, Nova-3 multilingual parameters, event classes/metadata, duplicate final suppression, and audio limits. No network inference was attempted; the API account's billing and integrated feature compatibility are unverified.
- This is not full Deepgram acceptance: automatic mode and live cloud-to-local failover/recovery are not implemented; current online disconnects surface an error and can leave an audio gap. Cloud speaker IDs and word timings are stored as provenance but are not yet mapped to the UI's editable speaker identities or rendered as word-level captions. No natural code-switch, WER, latency, cost or physical-device comparison exists.
- Next action: implement bounded automatic-mode local recovery without resending audio, then—only with explicit approval for billable usage—run synthetic-audio cloud smoke tests and document measured provider acceptance. Keep cloud disabled until that acceptance is complete.
