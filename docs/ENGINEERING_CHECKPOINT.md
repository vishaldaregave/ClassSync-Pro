# Engineering checkpoint — January 2, 2027

## ASR reliability sprint — January 2, 2027

- The earlier 24.032-second live failure yielded one interim and no saved
  final; its short drain is a plausible, unconfirmed cause. One subsequently
  approved 13.28-second Hindi request produced 11 interim and four final
  events, one finalization acknowledgement and metadata, but zero saved
  captions. It ended with close code 1006 while the old status incorrectly
  reported `closed` without error. That report did not retain final transcript
  lengths or queue counters, so its four final texts remain unknown. A later
  protocol-faithful offline replay reproduced a confirmed application defect
  capable of causing the missing captions: both `ProviderStreamingASR.push()`
  and `.flush()` constructed `StreamUtterance` without required `gap_before`,
  raising `TypeError` before shared caption delivery. Both paths now set
  `gap_before=0.0`; the exact historical request cannot be conclusively
  attributed without its final text. No retry or additional cloud request was
  made.
- Finalization sends `Finalize` then `CloseStream`, drains for up to 10 seconds
  (12-second caller bound), and records sanitized audio/event/finalization/
  close diagnostics. Connection setup makes one attempt; failed requests are
  not automatically retried.
- Verified the configured `wss://api.in.deepgram.com/v1/listen` India endpoint
  against Deepgram's regional endpoint reference. The protocol configuration
  uses Nova-3 multilingual language hints. Account compatibility and whether
  the historic finals were non-empty still need a controlled live pass.
- Added audio accounting for browser/native capture, resampling, queue drops,
  frame tails and VAD retention; browser channel downmixing and actual capture
  metadata are preserved through the shared path. Deterministic audio tests
  cover 44.1 kHz conversion, PCM chunk/tail handling and malformed PCM16.
- Added a Windows fixture generator and verified six checksum-backed 16 kHz
  fixtures: FLEURS English/Hindi, an English-Hindi splice, seeded 10 dB noise,
  synthetic technical speech and two sequential synthetic speakers. The
  network-interruption scenario is a no-retry mock plan. Indian-accented
  lecture speech still requires an authorized TIE sample; neither synthetic
  noise nor spliced languages represent a real classroom.
- On the RTX 3050 6 GB Laptop GPU, one synthetic 14-word English technical
  fixture replayed through Small / CUDA INT8_FLOAT16: raw and corrected WER
  7.14%, CER 3.23%, 2/3 expected terms recognized, zero duplicate captions,
  and zero capture sample loss. A single first partial was 1,155 ms after
  onset; the final caption was 695 ms after signal end. The sole word error
  was `cache` → `cash`; this is not an Indian-English accuracy result.
- Earlier matched Hindi read-speech trials remain the only suitable local
  model comparison: pooled WER was 54.39% Small, 45.61% Medium and 38.60%
  Large-v3-Turbo (57 reference words, two clips). Turbo could not be re-run in
  this environment because its local model snapshot is absent; no model was
  downloaded. These small read-speech results do not justify a model/VAD
  default change.
- Validation after abnormal-close instrumentation: `compileall` passed; full
  backend suite 121 passed; fixture generator/hash checks passed; desktop and
  mobile type-checks and production builds passed; `git diff --check` passed.
  Vite emitted existing config, stale browser-data and large-chunk warnings.
- Next: complete local regression and do not send more cloud audio without
  fresh explicit approval. No commits or pushes.

## Deepgram caption delivery P0 follow-up — offline only

- The actual `App`/caption-WebSocket replay with protocol-shaped mock results
  reproduced the zero-caption failure at shutdown:
  `StreamUtterance.__init__() missing 1 required positional argument:
  'gap_before'`. Fixes cover both immediate `push()` finals and `flush()`
  finals. A known non-empty final now reaches normalization, transcript
  persistence and the client `line` event once. Replayed interims are not
  persisted. An injected abnormal `1006` closure marks provider failure but
  retains and delivers accepted finals.
- Automatic failover drains pending provider finals before closing Deepgram,
  then replays the remaining bounded recovery audio at absolute sample offsets.
  Recovery trimming preserves 512-sample VAD frame boundaries; the tested
  case replays a 256-sample (16 ms) overlap rather than dropping tail audio.
  Diagnostics distinguish empty provider finals, normalized-empty drops,
  persistence failures, queue drops, duplicates, and client-delivery failures.
- Mocked protocol/lifecycle/failover selectors: 27 passed. Full backend suite:
  128 passed. `compileall` passed. Desktop and mobile type-checks and fresh
  production builds passed; Vite emitted existing config, stale Browserslist
  data and large-chunk warnings. The clean English live fixture plan, one
  request maximum and estimated $0.00074 usage are in `docs/ASR_EVAL.md`.
- The old live payload remains unavailable, so this is a confirmed sufficient
  code defect, not proof it was the only cause in that particular request.
  At that checkpoint no audio-bearing evaluation had been made; an initial
  test setup mistakenly patched a duplicate module and made two WebSocket
  handshakes using the dummy test key. Both received HTTP 401 before audio was
  sent. The test now patches the runtime provider and passes offline. The key
  was not configured then; a later turn verified it was available without
  displaying its value and supplied explicit authorization. No commits or pushes.

## Controlled live Deepgram verification — 2027-01-02 13:55 IST

- Verified the server credential was configured without printing it, the
  configured India endpoint, and the clean English FLEURS fixture/reference
  SHA-256. Exactly one live request ran through the complete ClassSync replay,
  caption WebSocket, persistence and client-delivery path; no retries or
  additional cloud requests.
- Submitted and sent 121,024 samples of mono 16 kHz PCM16: 242,048 bytes,
  7.564 seconds, 237 chunks. The 6.54-second fixture plus 1.024-second tail
  stayed within the authorized maximum by preserving a final partial capture
  frame rather than padding to 7.584 seconds. Capture sample loss/overflow:
  zero.
- Deepgram emitted 7 interims and 4 finals; 2 finals were non-empty and 2
  empty. The 11 parsed transcript events were all queued and consumed; no
  event drops or queue-full reasons. Two stream utterances were normalized,
  persisted and client-delivered exactly once each. Replay-observed client
  lines matched the persisted records exactly. Duplicate suppression: zero.
- Persisted transcript and verified 15-word reference both read: “When you
  call someone who is thousands of miles away, you are using a satellite.”
  Raw and post-processed WER/CER were 0.0% (zero edits) on this clean read
  fixture only. First interim latency was 994.1 ms; signal-end-to-last-caption
  latency was 990.4 ms.
- Finalize 1/1 acknowledged, CloseStream 1/1, metadata 1, final state
  `closed`, close code 1000. Estimated usage at the cited $0.35/hour
  multilingual list rate: $0.000735, rounded to $0.00074; actual account
  billing was unavailable.
- The exact partial tail required a narrowly gated `BrowserCapture` stop path
  for active Deepgram streams; other capture paths retain 512-sample padding.
  The updated full backend suite passes: 129 tests; `compileall` and
  `git diff --check` pass. The earlier desktop/mobile type-checks and builds
  remain valid (no frontend files changed in this verification). This single
  clean read fixture does not establish classroom accuracy/readiness. No
  commits or pushes.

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
- Recording startup supports Automatic, Cloud and Offline modes. Automatic prefers Deepgram Nova-3 only when the per-recording authorization, account third-party consent, server enablement, key and regional policy all permit it; otherwise it selects Faster-Whisper locally with a visible reason. Cloud mode refuses to start without the same consent gates.
- Automatic mode preloads Faster-Whisper while Deepgram streams. On provider failure, a 12-second default (configurable 1–30 seconds) audio-frame buffer is replayed into the local VAD with an absolute sample offset; buffer overrun is reported, and finalized cloud audio is excluded from replay. The local transcript pipeline remains shared. Recovery makes one delayed Deepgram connection probe and switches back only while the local segmenter is at silence and the local ASR queue is drained; a failed probe leaves the session local.
- Desktop/mobile show the active engine, mode, connection health and fallback/recovery notices. `ASR_MODE=auto` is the default; `ASR_BACKEND=whisper` identifies the local fallback. The sample config keeps Deepgram disabled until the administrator enables and configures it.
- Mocked failover tests cover consent/mode resolution, bounded ordered replay, overflow offsets, absolute transcript/word timing, and recovery only after a healthy connection at a safe boundary. After explicit approval, one single-pass FLEURS Hindi replay sent 24.032 seconds to Deepgram under the 300-second cap; it returned one interim partial, no final captions, and ended with a sanitized connection-interrupted error. This is an incomplete/failed live smoke run, not evidence of Deepgram recognition accuracy.
- Verification: `python -m pytest backend/tests -q` — 113 passed; desktop type-check and desktop/mobile production builds pass. The mobile TypeScript project check reports pre-existing invalid literal `\n` characters in the untouched `mobile/src/pages/home/components/GlossaryModal.tsx` (lines 69 and 72); it does not block the Vite production build.
- Cloud speaker IDs and word timings remain provenance and are not mapped to the editable speaker identities or rendered as word-level captions. Technical-term accuracy, diarization, live failover loss/duplicate rates, stable utilization and account-specific billing remain unmeasured; any additional cloud run needs fresh approval because the authorized one-pass smoke run produced no final result.

## Classroom intelligence and ASR optimization — 2027-01-02 14:02 IST

- Audited fixture provenance. FLEURS remains licensed read-speech; the builder's
  code-switch splice, SAPI lecture/speaker clips and seeded white noise are
  synthetic controls. Legacy `eval/audio/clip_*.wav` are generated tones with
  no verified provenance and remain excluded. No consented Indian-English
  technical lecture, natural bilingual conversation, classroom ambience,
  teacher/student interaction, labeled diarization, or 5–10 minute lecture is
  available. `docs/ASR_EVAL.md` now includes fixture requirements, a recording
  outline, annotation schema, consent boundaries, and a one-request live plan.
- Added `eval/bench_vad.py` for reproducible, offline comparison of seven
  supported VAD profiles against manually labeled 16 kHz speech intervals.
  It reports 10 ms precision/recall, false activations, uncovered speech,
  onset/end clipping, onset latency, rejects, forced splits and RTF. Its
  profile logic and scoring have regression coverage. The evaluator was not
  run on classroom audio because no suitable annotations exist; current VAD
  defaults were deliberately not retuned.
- Runtime audit: final-only captions flow through terminology correction,
  highlighting and persistence; desktop/mobile highlight metadata types now
  match. Course keyterms and `language=multi` hints (`en`, `hi`, `mr`) remain
  configured. Official Nova-3 documentation confirms multilingual Hindi/
  Marathi support and mid-conversation switching; that is not translation.
  No new multilingual or classroom accuracy metrics were produced.
- Local ERes2NetV2 identification remains disabled by default and is gated
  by voiceprint consent at recording start. Closed a manual enrollment gap:
  `/api/voiceprints` now rejects enrollment without active consent, with a
  regression test for both denied and consented enrollment. Important
  limitation: the existing cross-account dedup registry stores shared
  embeddings without per-account contribution records; reliable per-account
  biometric erasure/revocation from that registry and use of Deepgram word
  diarization to split captions remain unresolved. Default role labels and
  low-confidence/short-segment speaker attribution are not validated on real
  multi-speaker audio.
- Ollama remains the default local study-material provider; study generation
  and evidence-grounding code was unchanged.
- Live caption labels now display `Unknown speaker` when local identification
  is disabled or attribution confidence is zero, unless a manual speaker name
  exists. Identified and enrolled labels remain available; focused coverage
  includes disabled, uncertain, manually named and identified cases.
- Verification: full backend suite **136 passed**; backend/eval `compileall`
  passed; desktop and mobile type-checks and production builds passed;
  `git diff --check` passed. Vite reported existing config, stale Browserslist
  and large-chunk warnings. No live Deepgram request was made. A future live
  pass remains approval-gated at one request and at most 300 seconds total
  audio (estimated maximum $0.0292 at the cited $0.35/hour rate). No commits
  or pushes.

## Technical intelligence optimization — 2027-01-02 14:17 IST

- Uploaded class-file indexes now retain deterministic, bounded keyterms.
  At recording start, only the current account's indexed documents whose
  filename/topic matches the selected course or subject are considered;
  stored syllabus text is also extracted by exact course/title/subject name.
  These terms are prioritized in Deepgram keyterms and final-caption
  highlighting, but do not trigger local transcript rewrites. Course glossary
  entries accept comma/newline-delimited phrases; the existing space-separated
  format remains compatible.
- Local correction recognizes configured all-caps acronyms spoken as a
  separated letter sequence and limits generic phrase fuzziness to a unique
  one-edit match. The existing raw ASR segment remains saved separately from
  corrected caption text. A deterministic four-case correction fixture
  measured exact expected-term presence at **0/4 raw and 4/4 corrected**;
  this is not an ASR or natural-speech accuracy result.
- Mobile saved transcript history now renders its persisted highlight spans,
  matching desktop history and the existing live views. Final-only highlight
  generation, bounded non-overlapping spans, and transcript persistence remain
  unchanged. Sentence emission now splits on spaced English periods without
  breaking decimal numbers or common abbreviations. Topic-transition accuracy
  and highlight relevance remain unmeasured on annotated classroom audio.
- Multilingual recognition remains distinct from subtitle translation:
  Nova-3 multilingual hints recognize English/Hindi/Marathi; target-language
  subtitles use the separate translation pipeline. No multilingual accuracy
  claim or live provider request was made. Study generation was unchanged.
- Verification: backend suite, compilation, desktop/mobile type-checks and
  production builds completed: **144 backend tests passed**;
  `compileall backend eval`, both type-checks, both production builds, and
  `git diff --check` passed. Vite emitted existing config, Browserslist and
  large-chunk warnings. No cloud request, commit, or push.

### Phase 06 - Canonical multilingual ASR

- Added `shared/asr_languages.json` as the single selection/provider mapping
  consumed by backend, desktop, and mobile. Canonical profiles are English
  (India) (`en-IN`), Hindi (`hi`), Marathi (`mr`), and mixed (`mixed`).
  "Follow translation source" resolves explicitly to one of those profiles;
  unsupported speech or source-language choices now return a clear start
  error. Legacy `en` and `classroom` selections remain accepted as aliases.
- Deepgram mappings are `en-IN`, `hi`, `mr`, and Nova-3 `language=multi` with
  `en`, `hi`, and `mr` hints for mixed mode. Hints bias language detection but
  do not restrict Nova-3 from transcribing another supported language it hears.
  Multilingual endpointing defaults to 100 ms while monolingual endpointing
  remains 450 ms; both are separately configurable. Nova-3 multilingual
  keyterms remain repeated query parameters.
- Faster-Whisper maps English India to `en`, accepts the Hindi/Marathi codes,
  and detects one supported language per VAD chunk for mixed mode. This is not
  equivalent to Nova-3 mid-utterance code-switch recognition. An English-only
  model or a chunk with no supported detected candidate can still rely on
  Whisper's per-chunk auto-detection behavior; no comparative accuracy claim
  was made.
- The installed Faster-Whisper 1.2.1 API was inspected and supports the
  `hotwords` string argument. Course-matched glossary/material phrases now
  join local Whisper hints (deduplicated, at most 32 phrases/768 characters).
  Material-derived terms still do not become automatic correction rules.
  Vocabulary extraction and course matching now retain Indic letters and
  combining marks alongside Latin/Han text without normalization.
- Automatic selection, cloud-to-local fallback, and Deepgram recovery reuse
  the same canonical language. Existing caption timestamps/order, consent
  gates, speaker handling, transcript correction, and study-material pipeline
  remain on their existing paths.
- Verification: **168 backend tests passed**; backend/evaluation compilation,
  desktop/mobile type-checks and production builds passed. The builds retain
  existing Vite, Browserslist, and chunk-size warnings. No live Deepgram
  request, dependency install, model download, commit, or push occurred.

## Phase 07 - Subtitle translation — January 2, 2027

- Added `shared/translation_languages.json`, consumed by desktop, mobile, and
  backend translation validation. English (`en`), Hindi (`hi`), and Marathi
  (`mr`) are the only implemented translation languages; mixed `auto` is a
  source hint only. Legacy unsupported desktop preferences migrate to the
  shared defaults, and unavailable choices are disabled. The catalog's
  `validated` flag denotes API/UI support, not measured translation quality.
- Captions use a loopback-only Ollama adapter with strict translated versus
  already-target handling, zero retries, and a bounded timeout. Finalized
  original captions are emitted immediately; local translation runs in a
  bounded per-recording queue and is persisted separately before delivery.
  Stop drains for a configured bound and marks unfinished work cancelled.
  Saved translation/status restore and owner-scoped retry are implemented;
  retry requests are deduplicated and globally concurrency-capped.
- Desktop and mobile now provide original, translation, and bilingual views,
  saved translation restoration, retry status, and an experimental-quality
  notice. The standalone Meeting Translator UI now requires sign-in and an
  unchecked per-session authorization; backend Gummy transmission additionally
  requires account third-party consent and rechecks it before every frame.
- Ran the actual strict adapter once per each of ten deterministic fixtures
  against each installed model, isolated one model at a time. Qwen 2.5 3B
  produced nine distinct outputs and correctly marked one already-target
  caption, but manually observed serious technical-term, equation, and
  negation errors (10.282 s first call, 43.694 s for the suite). Qwen 2.5 7B
  produced eight distinct outputs and failed two cases, with remaining
  technical-term errors (20.854 s first call, 91.378 s total). Qwen3 4B had
  zero accepted responses across ten fixtures (24.271 s to first rejected
  response, 178.819 s total). These fixtures are not independently
  human-reviewed; no WER/CER or aggregate semantic score is claimed.
- Models ran CPU-only (`size_vram=0`); sampled available RAM fell 7.57→5.48
  GiB for 3B, 7.59→4.15 GiB for Qwen3 4B, and 7.45→2.49 GiB for 7B. The
  backend was not active during the benchmark, so concurrent ClassSync
  contention was not measured. The 7B memory margin is unsuitable without a
  separate contention test. All loaded models were unloaded after evaluation.
- Added 11 focused backend tests for catalog parity/validation, local-only
  behavior and timeout, queue order/deduplication/backpressure/drain,
  persistence failure, saved restoration, retry idempotence/status, session
  isolation, and Meeting Translator authentication/consent/revocation.
- Verification: **179 backend tests passed**; `compileall backend eval`,
  desktop/mobile type-checks, desktop/mobile production builds, and
  `git diff --check` passed. Builds emitted existing Vite config,
  Browserslist, and large-chunk warnings. No live Deepgram or Gummy requests,
  model downloads, dependency installs, commits, or pushes occurred.

### Phase 07 acceptance limitations

Subtitle translation remains experimental, not quality-validated. English to
Hindi engineering output and acronyms/equations/negation require an
independently reviewed, consented fixture set before general use. Qwen3 4B
needs adapter compatibility work; Qwen 2.5 7B needs a concurrent-service
resource test and did not resolve all terminology errors. Study-material
generation was not changed; original saved captions remain its grounded
source. No live cloud request was made.

## Phase 08 - Multilingual study intelligence

- Study input uses original lecture captions. Indic-aware sentence boundaries
  preserve danda and double danda, combining marks, decimal points, and
  inline code. Multilingual stopwords and search-only technical aliases
  improve evidence retrieval while keeping citation text and timestamps
  exact.
- Local Qwen 2.5 3B selects numbered summary excerpts. The server constructs
  the summary from exact quotations and validates the English, Hindi, or
  Marathi heading language. Study cards and quizzes use source-based cloze
  questions, extractive answers, and cited explanations. Quiz validation
  rejects duplicate options and supports deterministic numeric distractors.
- The course tutor searches owned lectures, selected PDF/DOCX/PPTX files and
  the stored syllabus. Document and syllabus excerpts carry source labels
  and paragraph references. Supplemental topics guide summary selection
  without becoming attributed lecture statements.
- Four local fixtures produced 12/12 accepted cards, 7/12 accepted quiz
  items, eight exact summary citations, and four exact tutor answers.
  Quiz latency ranged from 18.915 to 31.884 seconds. Results, resource
  measurements and limits are in [STUDY_MULTILINGUAL_EVAL.md](STUDY_MULTILINGUAL_EVAL.md).
- Verification passed with 185 backend tests, backend and evaluation
  compilation, desktop and mobile type-checks, both mounted production
  builds, and Git whitespace validation. Browser smoke tests exercised
  saved materials and regeneration on both builds. Existing Vite, browser
  data and chunk-size warnings remain.
- Deepgram Nova-3 and Faster-Whisper remain the ASR providers. Qwen 2.5 3B
  remains the study baseline. Phase 07B remains deferred with its isolated
  environment preserved.

## Phase 09 - Classroom benchmark preparation

- Added a private manifest and replay harness for consented classroom audio,
  timed transcripts, speech intervals, language spans, speaker turns,
  terminology, correction reviews and provider traces. Local runs use an
  isolated ClassSync data directory. The Deepgram planner computes the
  precise upload budget and cost estimate without contacting the provider.
- No consented, annotated classroom corpus was available. Existing FLEURS
  read speech and authored controls verified the local pipeline. The Hindi
  read control failed strict-script comparison. A single synthetic glossary
  run recovered one technical phrase and lost another. Neither result is a
  classroom or cohort estimate.
- Mocked 401, 503, timeout, disconnect and recovery cases were evaluated
  locally. The in-buffer replay had zero gaps and duplicates. Intentional
  buffer overflow left a 1,536-sample gap. The local Qwen workload retained
  the existing model. Inspection confirmed the active Ollama package has
  CPU backends only.
- Verification passed with 190 backend tests, backend/evaluation
  compilation, desktop/mobile type-checks and production builds, and Git
  whitespace validation. See [CLASSROOM_BENCHMARK.md](CLASSROOM_BENCHMARK.md)
  for methodology, actual control results and remaining inputs.
- Production settings stayed unchanged. Phase 07B remains deferred.
  Real classroom benchmarking awaits reviewed recordings and references.
  Any Deepgram run awaits separate approval for the exact authorized excerpt.
