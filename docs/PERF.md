# Local caption performance register

## Academic quality and local model comparison

The CPU 3B rich synthetic run completed 24 cards in 84.98 s and 14 of 15 MCQs
in 102.85 s. All three local candidate models ran sequentially; 7B peaked at
15,164 MiB whole-host RAM and encountered request timeouts. The local one-job
policy still defers expensive work while captions are active. Progress is
batch-level and cancellation takes effect between bounded requests. No live
ASR latency or throughput inference follows from these isolated academic runs.
See [ACADEMIC_EVAL.md](ACADEMIC_EVAL.md) for exact conditions.

## Academic intelligence regression

A 6.94 s synthetic speech replay on Small CUDA INT8_FLOAT16 produced three
matching live/saved lines, two carrying highlights. First preview arrived at
1.111 s and the last final at 0.623 s after the energy-based speech end. There
were no capture/ASR drops. This was one loopback run with the academic
benchmark in progress, not a latency percentile or load qualification.
Local study and 15–90 minute summary results are in [ACADEMIC_EVAL.md](ACADEMIC_EVAL.md).

## CUDA recovery — RTX 3050 Laptop, 6144 MiB

Windows driver 617.71 reports CUDA 13.4 support. The app's actual working
stack was Python 3.11, Faster Whisper 1.2.1, CTranslate2 4.9.5, CUDA runtime
12.9, cuBLAS 12 and cuDNN 9.10.2 from the project-local DLL directories.
CTranslate2 counted one device and reported `bfloat16`, `float16`, `float32`,
`int8`, `int8_bfloat16`, `int8_float16` and `int8_float32`. Strict
speech probes stayed on CUDA. No driver or toolkit changes were needed.

### Decoder comparison

Three decodes per row, same 6.16 s SAPI English WAV and reference, beam 2,
four CPU threads, a separate process per model/compute setting. All matched
the reference and had zero term misses. VRAM is whole-device `nvidia-smi`
usage after decode, not exclusive process allocation or an instantaneous peak.

| Model and device | Median decode | RTF | Max sampled process RSS | Whole-device VRAM before → high post-decode |
| --- | ---: | ---: | ---: | ---: |
| Small CPU INT8 | 1.727 s | 0.280 | 394 MiB | 873 → 873 MiB |
| Small CUDA INT8_FLOAT16 | 0.213 s | 0.035 | 732 MiB | 831 → 1221 MiB |
| Small CUDA FP16 | 0.231 s | 0.038 | 737 MiB | 873 → 1539 MiB |
| Small CUDA INT8_FLOAT16, final cap removed | 0.207 s | 0.034 | 733 MiB | 828 → 1206 MiB |
| Medium CUDA INT8_FLOAT16 | 0.438 s | 0.071 | 722 MiB | 827 → 1748 MiB |
| Large V3 Turbo CUDA INT8_FLOAT16 | 0.401 s | 0.065 | 723 MiB | 830 → 1774 MiB |

The first three rows are a matched pre-change baseline; the previous
checkpoint's CPU median was 2.006 s (RTF 0.326) on the same clip.
Medium is `Systran/faster-whisper-medium` revision
`08e178d48790749d25932bbc082711ddcfdfbc4f`; Turbo is
`mobiuslabsgmbh/faster-whisper-large-v3-turbo` revision
`0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf`. Only one was loaded per trial.

### Paced caption and contention comparison

Each row is one loopback WebSocket run with three plays of the same 6.16 s
clip, 4 s gaps, Silero active, speaker ID and live LLM features off. All
CUDA replays had six matching live/saved lines and zero capture or ASR
overflows. P95 equals max at this sample size. The two overlap rows directly
started one local Ollama generation while replaying audio; they bypass the
application's admission guard. Ollama ran on CPU with `size_vram=0`.

| Mode | First preview P50 / P95 | Last final P50 / P95 | Whole-GPU sampled peak |
| --- | ---: | ---: | ---: |
| Earlier CPU Small auto | None | 2.338 / 2.373 s | Not measured |
| CUDA Small auto | 1.281 / 1.308 s | 0.555 / 0.561 s | Not sampled |
| CUDA Small adaptive | 3.519 / 3.521 s | 0.717 / 0.720 s | Not sampled |
| CUDA Small previews off | None | 0.878 / 0.884 s | Not sampled |
| CUDA Turbo auto | 1.433 / 1.447 s | 0.783 / 0.798 s | 1946 MiB |
| CUDA Small auto + CPU Ollama | 1.302 / 1.318 s | 0.585 / 0.620 s | 1296 MiB |
| CUDA Turbo auto + CPU Ollama | 3.203 / 3.221 s | 0.780 / 0.786 s | 1936 MiB |

Whole-GPU samples in the overlap runs were scheduled every 250 ms. Qwen 2.5
3B generated 180 tokens in 15.73 s with Small and 12.33 s with Turbo.
Sampled host used RAM peaked at 12261.9 / 12448.5 MiB and replay-process RSS
at 836.9 / 843.5 MiB, respectively. Brief memory spikes can be missed and
cold/warm LLM conditions were not controlled. No dual-GPU residency,
long-session capacity, browser paint latency or classroom readiness claim.

### Recommended demo configuration

Keep Small, `ASR_DEVICE=auto`, `ASR_CUDA_COMPUTE_TYPE=int8_float16` and
`ASR_PREVIEW_MODE=auto`; leave `ASR_MODEL` unset for the default. Keep
Ollama on CPU for bounded GPU use. CUDA auto on Small provided the lowest
observed latency and memory cost; no default changed based on three samples.
For a controlled Hindi trial, Turbo scored best on the small public subset.
Set `ASR_MODEL` to its preloaded local directory to try it; unset it to return
to Small. Turbo is not a remedy for the observed Marathi and code-switch errors.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py eval/replay_captions.py $wav --device cuda --require-cuda --preview-mode auto
& $py eval/replay_captions.py $wav --device cuda --require-cuda --preview-mode auto --model $localTurboDir
& $py eval/replay_captions.py $wav --device cuda --require-cuda --preview-mode auto --ollama-probe
```

Use a local CPU-only Ollama server for the overlap command. Raw measurements
are in `%TEMP%/classsync-gpu-20270101`. See [ASR_EVAL.md](ASR_EVAL.md) for
the language and technical-term comparison.

## January 1, 2027 — CUDA recovery and matched replay

The RTX 3050 is a non-present Windows PnP entry. CUDA 12 runtime, cuBLAS and
cuDNN 9 loaded, but `cuInit(0)` returned 100 and CTranslate2 saw zero CUDA
devices. Neither GPU compute mode, active driver pairing, nor VRAM could be
measured. See [ENGINEERING_CHECKPOINT.md](ENGINEERING_CHECKPOINT.md) for the
host recovery steps. CPU INT8 remains the verified execution mode.

Three paced repeats per mode, same 6.16 s SAPI English clip and 4 s gap, Whisper
Small CPU INT8, four threads, Silero, and a single loopback WebSocket. P95 and
max coincide at this sample size. The generation probe used Qwen 2.5 3B with a
fixed synthetic prompt, not lecture data. All three runs delivered six matching
live/saved lines; no capture or ASR overflow; maximum sampled ASR queue depth 0.

| Mode | Onset → first preview P50 / P95 | Signal end → final P50 / P95 | Replay RSS / host used RAM peak |
| --- | --- | --- | --- |
| Auto | None | 2.338 / 2.373 s | 645.5 / 13183.4 MiB |
| Adaptive (opt-in) | 4.976 / 5.151 s (3/3) | 2.123 / 2.178 s | 647.0 / 13206.5 MiB |
| Auto + Ollama | None | 3.562 / 3.794 s | 646.7 / 14750.8 MiB |

Ollama generated 180 tokens in 21.936 s; ASR decode P95 increased from 1.976 s
to 3.402 s. An earlier repeat batch on the same host yielded final P95 of 22.448
s (`auto`) and 27.173 s (`adaptive`), with no previews. The transient slowdown's
cause is unverified. Do not infer a dependable improvement from the matched
batch or enable `adaptive` by default. Neither batch measures browser paint.

```powershell
& .\.venv\Scripts\python.exe eval/replay_captions.py $wav --repeats 3 --preview-mode adaptive
& .\.venv\Scripts\python.exe eval/replay_captions.py $wav --repeats 3 --preview-mode auto --ollama-probe
```

Hindi fixed/automatic RTF and WER/CER are in [ASR_EVAL.md](ASR_EVAL.md). Full
classroom VAD/DER, resource profiles at sustained load, 30/60-minute live
recording, simultaneous clients and whole-app offline operation remain unverified.

The local JSON-mode summary probe used one synthetic transcript at each of 15,
30 and 60 minutes (30, 60 and 120 timestamped lines, repeated facts). It returned
a summary in 28.66, 44.28 and 44.88 s respectively. Two shorter outputs matched
three of three topic phrases; the longest matched two of three. This is text
processing, not a sustained live recording or a factual grounding evaluation.

## January 1, 2027 — CPU checkpoint

Windows / Intel Core i5-13450HX, cached Faster Whisper Small, CTranslate2 4.9.5,
CPU INT8, four decode threads, English, single loopback WebSocket client, real
Silero VAD, no speaker model or live LLM processing. Each mode used three paced
plays of the same 6.16 s Windows SAPI clip with a 4 s gap. Nearest-rank P95 equals
max with three samples; these are not population estimates.

| Replay mode | First partial, P50 / P95 / max | Signal end to last final, P50 / P95 / max | Ordered live/saved lines | ASR overload drops |
| --- | --- | --- | --- | --- |
| Forced preview `on` | 5.512 / 5.514 / 5.514 s (3) | 3.375 / 3.526 / 3.526 s (3) | 6 / 6 | 0 |
| Default `auto` (preview off on CPU) | Not emitted | 2.033 / 2.158 / 2.158 s (3) | 6 / 6 | 0 |

This is a mode comparison on the same instrumented implementation, not a
before/after speed claim for the instrumentation. A pre-instrumentation `auto`
replay gave 2.390 / 2.634 / 2.634 s with the same fixture and three repeats.
Process conditions were not controlled between runs. Retain `auto` for this CPU
smoke configuration; do not extrapolate the speed or accuracy to a classroom.

| Stage, ms | `on` P50 / P95 | `auto` P50 / P95 |
| --- | --- | --- |
| VAD buffered audio beyond padded boundary | 224 / 224 | 224 / 224 |
| Speaker processing (disabled) | 0 / 0 | 0 / 0 |
| ASR queue and decode-gate wait | 975.3 / 1469.8 | 0.1 / 0.1 |
| ASR decode and cleanup | 1533.3 / 1688.7 | 1633.7 / 1756.1 |
| Text correction | 0.1 / 0.4 | 0.2 / 0.5 |
| Highlighting | 0.1 / 0.3 | 0.1 / 0.3 |

Stage samples are per emitted line (six per mode; more than one line can share
an ASR segment). Signal boundaries are PCM threshold estimates on the scheduled
send timeline. CPU `on` can make finals wait behind an already running preview.
No browser paint time, physical microphone time or isolated WebSocket transport
time was measured. A separate 6.94 s synthetic English replay (`auto`, one play)
saved the same three lines it emitted, including one with highlight spans; last
final arrived after 1.912 s. Highlight precision was not evaluated.

## Decoder and resource comparison

| Configuration | Result | Decode and RTF | Quality and resources |
| --- | --- | --- | --- |
| Prior Small CPU INT8 checkpoint | 1 trial, same synthetic sentence | 1.634 s; RTF 0.265 | WER/CER 0%; RSS 454 MiB |
| Current Small CPU INT8 | 3 trials, same synthetic sentence | 1.803–2.144 s; RTF 0.293–0.348 | WER/CER 0%; 0 expected term misses; RSS 391–393 MiB; approximately 3.95–4.00 CPU cores during decode |
| CUDA `int8_float16` | Strict probe fell back to CPU | Not evaluated | Not evaluated |
| CUDA `float16` | Strict probe fell back to CPU | Not evaluated | Not evaluated |

The historical measurement was not a matched resource run. Current CPU figures
include a separate two-second digital-silence decode with no output. No GPU RAM,
CUDA throughput, classroom VAD precision/recall, DER, multilingual accuracy or
concurrent-client latency was measured. Qwen 2.5 3B completed the preflight probe
in 6.037 s (one local probe; not a long-lecture or concurrent benchmark).

The local cache contains CUDA 12 runtime and cuBLAS DLLs and cuDNN 9.10.2.21.
With these DLL paths registered, the driver probe returned false and
CTranslate2 reported zero CUDA devices. Windows displayed only Intel UHD;
`nvidia-smi` returned a permissions error. This does not establish whether an
NVIDIA GPU is physically absent, or verify the cached DLLs against a live GPU.

## Reproduce

```powershell
$py = '.\.venv\Scripts\python.exe'
$env:HF_HUB_OFFLINE = '1'
& $py eval/bench_local.py $wav $reference --fixture-kind synthetic-speech --device cpu --trials 3
& $py eval/bench_local.py $wav $reference --fixture-kind synthetic-speech --device cuda --cuda-compute-type int8_float16 --require-cuda
& $py eval/bench_local.py $wav $reference --fixture-kind synthetic-speech --device cuda --cuda-compute-type float16 --require-cuda
& $py eval/replay_captions.py $wav --repeats 3 --preview-mode auto
& $py eval/replay_captions.py $wav --repeats 3 --preview-mode on
```

Use a real, matching mono 16 kHz PCM recording and reference. For a Windows SAPI
smoke fixture, speak “Good morning class. Today we will derive Maxwell equations
for electric flux.” in the installed English voice and export mono 16 kHz PCM.
Use a matching UTF-8 reference without quote marks. Different voices and speech
rates will yield different durations. Use a fresh process per mode. The replay
uses a temporary transcript directory and DB and does not test concurrent LLMs.

For a CPU demo fallback, use `ASR_DEVICE=cpu`, `ASR_CPU_THREADS=4` and
`ASR_PREVIEW_MODE=auto` in the untracked `.env`. On an operational GPU host,
confirm both strict GPU decode runs before choosing a compute type and retest
latency with the actual device and model. Do not enable forced CPU previews based
only on partial captions appearing in a smoke test.

## Deepgram Nova-3 — no performance measurements yet

The implementation sends 16 kHz mono PCM16 over the native India-region
WebSocket, caps configured audio at 90 minutes, bounds queued audio/results,
and uses three-second KeepAlive messages. These are implementation settings,
not measured throughput, latency, resource use, or cost. No cloud request or
audio transfer was made in this checkpoint. Capture onset/finalization timing,
WER/CER, CPU/RAM/GPU, network failures, and estimated price only in an approved
synthetic-audio run; never infer a performance win over the local baseline from
the protocol tests.
