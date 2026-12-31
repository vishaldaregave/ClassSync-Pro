# Local AI stabilization progress

## Setup and startup (Windows)

From the repository root, run `.\scripts\setup-local-ai.ps1 -SkipOllama`.
It creates a Python 3.11 `.venv`, installs the backend plus local AI dependencies,
reuses cached Whisper Small weights, provisions the speaker ONNX asset, and runs
preflight. The old `backend/scripts/install.ps1` is the legacy Word add-in installer,
not the local AI installer. Manage the Ollama and Tesseract executables separately;
preflight discovers Tesseract on PATH or in `backend/service/models/tools/tesseract`.

On this machine, the Ollama executable and CPU libraries are under
`backend/service/models/tools/ollama`. If the loopback server is not running,
start it from the repo root in another PowerShell terminal:

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
$env:OLLAMA_MODELS = Join-Path $PWD 'backend/service/models/tools/ollama-models'
& .\backend\service\models\tools\ollama\ollama.exe serve
```

Then run `.\scripts\setup-local-ai.ps1` for the full preflight. It checks the
Ollama model list and only pulls the selected model if missing. On a fresh
machine, install and start Ollama locally before running this full setup.

Run `.\.venv\Scripts\python.exe -u -m backend.service.server --port 5901` to
start the backend in the verified environment. Run `npm ci` and `npm run dev` in
`frontend`, and `npm ci` and `npm run dev -- --port 3001` in `mobile` for the
companion client. Keep `ASR_BACKEND=whisper`, `LLM_PROVIDER=ollama`, and
`LLM_MODEL=qwen2.5:3b` in the private root `.env`.
Whisper does not download weights during live inference. Rerun the setup script if
the weights are missing. No new cloud provider was enabled.

## Inventory and verification

Machine: Windows, Lenovo model 83DV, Intel Core i5-13450HX (10 cores / 16 logical
processors), about 15.7 GiB physical RAM. Initially C: had about 3.9 GiB free and D:
about 171.6 GiB free. The NVIDIA RTX 3050 6 GB device was enumerated as `Unknown`;
`nvidia-smi` failed with insufficient permissions. CUDA and available VRAM were
not verified; no GPU-only Python dependency was installed.
Whisper auto mode checks the NVIDIA driver and tries a CUDA decode before using
CUDA. Set `ASR_DEVICE=cpu` to explicitly skip GPU probing.

| Component | Result |
| --- | --- |
| Python packages | Installed in `.venv`; `pip check` passed. Selected AI versions in `backend/requirements-local.txt`. |
| Faster Whisper Small multilingual | Reused cache; CPU INT8 decode verified. |
| Silero ONNX | Reused asset; model executed a 512-sample probe. |
| Sherpa-ONNX ERes2NetV2 | Downloaded; produced a finite 192-dimensional embedding; no diarization-quality claim. |
| RapidOCR | Bundled assets; recognized generated English text. |
| Tesseract | Installed locally with `eng`, `hin`, `mar`, `osd`; recognized the English probe. Hindi/Marathi recognition quality is not measured. |
| Ollama / Qwen | Ollama 0.40.26 CPU runner, loopback only with cloud disabled. Qwen 2.5 3B (1.93 GB) passed inference and app-adapter study calls. 7B not installed. |
| IndicConformer | Kept selectable at provider level but disabled for recognition until a real decoder exists. |

Run `.\.venv\Scripts\python.exe backend/scripts/preflight.py` for current results.
Preflight is a point-in-time probe; authenticated administrators can also call
`GET /api/ai/health` for current model availability and live ASR worker mode,
queue length and measured real-time factor. Model preflight
uses generated fixtures and does not establish accessibility or lecture accuracy.

## Benchmark checkpoint

Single Windows SAPI synthesized English sentence, 6.15 s mono, resampled to 16 kHz;
CPU INT8, four threads, beam size two. Reference: ?Good morning class. Today we will
derive Maxwell equations for electric flux.? Raw hypothesis equaled the reference
in all three trials (WER/CER zero **on this one synthetic sentence**).

| Decoder | Load | Decode | Real-time factor | Digital silence (2 s) |
| --- | ---: | ---: | ---: | --- |
| Before, Base | 1.510 s | 0.625 s | 0.102 | Empty |
| Before, Small | 1.396 s | 1.820 s | 0.296 | `you` |
| After, Small | 1.361 s | 1.634 s | 0.265 | Empty |

One trial per cell; timing differences are not a performance improvement claim.
After-Small process RSS was 454 MiB; Before-Small was run after Base in the same
process and its RSS (594 MiB) included both loaded models, so it is not comparable.
These are decode timings, not microphone-to-screen timings. The repository WAVs
are generated tones, not the speech described by `eval/manifest.json`; scoring
them against the manifest text would not produce a meaningful WER/CER measure.

An isolated PCM WebSocket replay produced two finalized captions, saved both in
order, and persisted one keyword span. A direct VAD-to-ASR replay measured
224 ms from the padded utterance boundary to the natural split, then 1.57 s and
1.60 s for the two decodes. Neither replay measures physical-mic-to-screen latency.
Use `eval/bench_local.py` with a matching UTF-8 reference and mono 16 kHz WAV
to repeat decode measurements for labeled human speech. Keep classroom fixtures
in approved local storage, not in Git.

Ollama CPU adapter smoke timings on a two-line synthetic cache-memory lesson:
summary 22.77 s, cards 6.89 s, quiz 23.17 s, Q&A 2.88 s. These are single requests,
not warmed averages or simultaneous ASR/LLM resource benchmarks. A model listing
only proves availability; preflight executes generation separately.

## Changes and outstanding work

- Setup: `scripts/setup-local-ai.ps1`, `backend/requirements-local.txt`,
  `backend/scripts/provision_local_ai.py`, `backend/scripts/preflight.py`.
- Speech: `backend/asr/providers/`, `backend/service/asr_backends.py`,
  `backend/service/asr_worker.py`, `backend/service/server.py`, `.env.example`, and
  `backend/service/config.example.json`. Faster Whisper Small is the configured
  default; this is pseudo-streaming over VAD chunks, not native streaming. Failed
  initialization and inference no longer fabricate lines. Browser requests no
  longer mistake the provider name for a Whisper checkpoint name.
- VAD: `backend/service/vad.py` counts speech-confidence frames rather than
  counting padding toward minimum speech. Threshold calibration needs labeled data.
- Speaker extraction rejects invalid embeddings and low-confidence assignments no
  longer update a full cluster set. No claim of measured diarization improvement.
- Highlight spans are emitted and persisted with matched text, offsets and reasons.
  Desktop and mobile live views render marked phrases, with a legacy line-mark
  fallback; both production builds passed. Reconnects validate account ownership,
  and WebSocket greetings no longer include unrestricted configuration.
- Technical matching uses course-scoped terms and guarded aliases; direct
  finalization keeps the raw segment and the automatic term changes on disk.
- Academic adapter restores summary, study, Q&A and meeting argument contracts.
  Study items validate structure and derive timestamps from actual lecture lines.
  The compatibility adapter also supplies correction, segmentation, highlighting,
  and translation methods; not all of these were individually benchmarked.
- Translation reports an error when the target output is missing or unchanged.
  Tesseract can use the local installation with EXIF orientation correction and
  a bounded inference timeout. No cloud provider was newly enabled.
- Tests: backend baseline 55 passed; current suite 65 passed, including route
  authorization, caption connection ownership, absence of placeholders, silence,
  highlight span serialization, course term rules and study response validation.

Data path: browser/native capture ? 16 kHz frames ? Silero segmenter ? speaker
assignment and ASR worker ? correction/highlighting ? transcript writer and
WebSocket `line`. Interim previews are separate from final lines. Optional
separation is a distinct pipeline, not diarization. Remaining: physical mic and
browser/mobile visual acceptance; labeled classroom WER/CER, VAD accuracy, DER,
and terminology false-positive rates; verified CUDA (the probe failed here);
word-level timestamps and cross-chunk overlap/deduplication; caption backlog
resilience; LLM hierarchical long-input processing, scheduling and caching;
multilingual OCR/translation evaluation; and full offline acceptance for all
academic and meeting endpoints. Legacy dialect-specific integrations were not
reactivated. The synthetic tests do not substitute for real classroom fixtures.
