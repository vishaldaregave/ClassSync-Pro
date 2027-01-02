# Classroom acceptance checklist

**Status: not accepted.** January 1, 2027 checks cover local CPU smoke replay,
two read Hindi clips, and browser mount, not a completed classroom trial. For every run, record app revision,
device and settings, fixture and consent, sample count, results, and defects.

| Gate | Evidence so far | Remaining |
| --- | --- | --- |
| Setup and build | 104 backend tests and both production builds passed; provider transport contract tests use synthetic protocol events | Authenticated browser flows, physical device install and demo rehearsal |
| Caption pipeline | Real Silero and Faster Whisper through local WebSocket; ordered captions and matching saved text/spans | Physical capture, browser paint, real LAN and student/mobile UI |
| CUDA | Actual Small INT8_FLOAT16 and FP16 speech decodes; Medium and Turbo INT8_FLOAT16; CPU fallback retained | Sustained GPU runs and real overload recovery |
| Accuracy and VAD | Four Hindi/Marathi FLEURS clips, two language splices, and synthetic engineering/VAD probes | Natural multilingual, multi-speaker and classroom noise corpus |
| Speaker and highlights | Speaker embedding probe; highlighted replay caption and corrected-span reopen regression | DER/confusion, marker precision, physical clients and export rendering |
| Academic AI | Local short inference and existing contract tests | Grounding and coverage for 15/30/60/90 min lectures, malformed-output and concurrent-load trials |
| Offline and recovery | Cached ASR replay with Hub offline; bounded queue regression and auth tests | End-to-end disconnected rehearsal, dependency failures, restarts and reconnects |
| Stress | Three-repeat GPU replay with one overlapping CPU Ollama generation | Paced 30/60-minute sessions, 5/10/20 clients, sustained simultaneous workloads |
| Deepgram Nova-3 | Request construction, local event parsing, auth gating and bounded usage tested without network/audio egress | Synthetic-audio cloud inference, billing/feature compatibility, local failover, latency, WER/CER, speaker DER and multi-client classroom flow |

## Physical rehearsal

- [ ] On the demo host, check CPU fallback first. If testing CUDA, confirm the
  actual device after decoding speech and after repeated starts and stops.
- [ ] On teacher desktop, deny and grant microphone permission, change audio
  devices, and start, pause, resume and stop. Repeat using a physical phone.
- [ ] Join as authorized students on desktop and phone; verify unrelated accounts
  cannot retrieve the session. Compare live order and timing across clients.
- [ ] Speak from near and far, switch between English, Hindi and Marathi, and
  include rapid exchanges, fan noise, chair movement and several short questions.
- [ ] Check speaker labels and corrections, raw text and correction provenance,
  partial replacement, highlights, saved/reopened lectures and exports. Check
  highlight readability without relying on color alone.
- [ ] Generate summary, flashcards, quiz and Q&A after stopping. Compare the
  output and references against lecture beginning, middle and end.
- [ ] Disconnect a client and recover it; stop Ollama during speech; restart
  the server between runs. Check that transcript and account data remain isolated.
- [ ] For Deepgram only, obtain explicit classroom/cloud consent and approval for
  billable usage first. Use synthetic or appropriately licensed audio; verify
  the configured India endpoint, provider state, finalization, quota/error
  handling and local fallback. Do not enable cloud mode for a classroom until
  failover and privacy acceptance pass.
- [ ] After caching models, disconnect internet access but retain the local LAN
  and confirm teacher/student captions and required local study features.
- [ ] Run 30- and 60-minute rehearsals, including concurrent study requests.
  Record capture/ASR drops, order, latency, CPU, RAM, GPU/VRAM and errors.

Use the 2?3 s final caption target against measured real speech under stated
conditions. Record failures and qualify the demo scope; do not extrapolate from
the synthetic replay.
