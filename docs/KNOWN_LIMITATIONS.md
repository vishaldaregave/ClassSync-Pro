# Known limitations

- **Study quality:** Good synthetic yield does not prove real educational
  correctness. Distractors, question meaning, semantic deduplication, and
  difficulty require independently scored lectures. The validated paper
  can be partial and its practice marks are not an institutional rubric.
- **Model resources:** Qwen 3 4B and Qwen 2.5 7B are local alternatives, not
  defaults. The CPU-only comparison observed 7B timeouts and high memory;
  GPU Ollama, sustained dual workload, and fluent Hindi/Marathi academic
  generation remain unverified.
- **Study jobs:** Cancellation is cooperative between Ollama calls; it does not
  preempt an in-flight decode. Course evidence is representative and selected
  PDF/DOCX/PPTX, OCR and syllabus snippets are not full-document coverage.

- **GPU status:** CUDA speech decoding is verified on the recovered RTX 3050
  with the local CUDA 12 libraries. CPU INT8 fallback is retained; actual
  GPU OOM recovery is not stress-tested. Sustained GPU workload remains open.
- **Latency:** CPU auto mode favors finals over speculative previews; it does not
  provide live Whisper partials. Timing ends at a loopback WebSocket client, not
  browser paint. Opt-in adaptive previews are bounded but late or absent under
  load; an in-flight decoder cannot be preempted. Stages do not cover native
  streaming or optional separation.
- **Backpressure:** A bounded ASR queue can reject segments under overload with
  a notice. Overload can create caption gaps. Capture-layer drops, sustained
  workloads and end-to-end overload recovery have not been measured.
- **Recognition:** Two Hindi and two Marathi FLEURS clips plus synthetic
  language splices have smoke WER/CER, including the live caption path, not
  classroom evidence. Mixed mode selects only one candidate language per chunk
  and currently limits candidates to English, Hindi and Marathi. No classroom
  WER/CER, natural code-switching comparison, VAD
  calibration, noise false activation rate or reference diarization score yet.
  Word-level alignment and overlap-aware ASR deduplication remain unverified.
- **Speakers:** The normal VAD dispatch still runs speaker assignment before ASR
  admission. The latency replay used speaker recognition off. Embedding success
  does not establish clustering or overlapping-speaker separation accuracy.
- **Corrections and marks:** Direct finalization preserves raw ASR text and
  correction metadata. Smart segmentation and other paths need a provenance
  audit. Precision, UI rendering after reload and exported mark fidelity remain
  unverified in this phase.
- **Lecture AI:** Admission defers new local summary, study, Q&A and course
  jobs during recording; already running requests are not preempted.
  Translation and meeting features do not all share this gate. Long summary
  excerpts prove coverage of retained source anchors, not factual accuracy of
  every synthesized claim. Strict study grounding can yield very few cards.
  Tutor retrieval is lexical and transcript-only, without course documents,
  paraphrased answers or independent semantic assessment.
- **Offline and devices:** Build and component checks do not prove physical mic,
  mobile behavior, multiple student clients or whole-app offline operation.
  Cloud providers must remain opt-in; never use consented audio with a remote
  provider without separate authorization.
- **Deepgram Nova-3:** The native WebSocket transport and local protocol tests
  are present, but no authenticated cloud inference was run. Automatic mode,
  bounded cloud-to-local audio recovery/deduplication, reconnect acceptance,
  cost estimates, real-time provider comparison, and classroom testing remain
  unimplemented or unverified. Provider word timing and speaker IDs are saved
  as provenance but do not yet drive editable speaker labels or word-level UI.
