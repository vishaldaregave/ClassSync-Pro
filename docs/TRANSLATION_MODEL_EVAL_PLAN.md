# Phase 07B — Dedicated translation model research and evaluation plan

## Status and scope

This is a research/preparation artifact, not a translation-quality result. No
IndicTrans2 inference or model-weight download was performed. After approval,
the official `uv` 0.14.0 Linux bootstrap and CPython 3.13.18 runtime were
downloaded to the isolated D: evaluation folder; the bootstrap SHA-256 was
verified. A venv was created, but dependency installation did not complete:
large CUDA wheel downloads stalled/timed out, and `uv pip list` confirmed no
packages were installed in the venv. Partial wheel/cache data may remain in
the isolated D: cache. No production source, dependency manifest, or shared
model cache was changed.
The existing Qwen 2.5 3B measurements remain the baseline in
[`TRANSLATION_EVAL.md`](TRANSLATION_EVAL.md). Its ten inputs are copied
with their source, target, text, reference, and checks unchanged into the first
ten records of
[`../eval/translation_fixtures_phase07b.json`](../eval/translation_fixtures_phase07b.json)
for paired comparisons. All 33 references in that file are drafts pending
independent review.

## Model candidates and language coverage

AI4Bharat's official Hugging Face interface lists the distilled En–Indic,
Indic–En, and Indic–Indic checkpoints as supported model variants. The model
cards list Hindi (`hin_Deva`) and Marathi (`mar_Deva`); the two English
directional models additionally list English (`eng_Latn`). The Indic–Indic
checkpoint is Indic-only and does not list English.

| Direction | Exact checkpoint | Relevant language codes | Model-card parameter count | `model.safetensors` size | Pinned card revision |
| --- | --- | --- | ---: | ---: | --- |
| English → Hindi/Marathi | `ai4bharat/indictrans2-en-indic-dist-200M` | `eng_Latn` → `hin_Deva` / `mar_Deva` | 274,584,576 | 1,098,427,592 bytes (1.02 GiB) | `2cfd0a20057756d756bf3e53528f492afc52f91a` |
| Hindi/Marathi → English | `ai4bharat/indictrans2-indic-en-dist-200M` | `hin_Deva` / `mar_Deva` → `eng_Latn` | 228,316,160 | 913,353,672 bytes (0.85 GiB) | `d66a2122ad6d28184f3dc3797b652bd80ae3f65f` |
| Hindi ↔ Marathi | `ai4bharat/indictrans2-indic-indic-dist-320M` | `hin_Deva` ↔ `mar_Deva` | 320,861,184 | 1,283,534,352 bytes (1.20 GiB) | `ffb7582b6d43791f1fb26b2153fc065f2e9ea575` |

The repository names use rounded “200M”/“320M” labels; the parameter counts
above come from the checkpoint metadata and should be used for resource
estimates. The three safetensors files total 3,295,315,616 bytes (about
3.07 GiB), before tokenizer, vocabulary, code, and environment files. Each
repository also contains a near-duplicate `pytorch_model.bin`; the Hub reports
about 9.14 GB of aggregate storage across all three repositories when both
weight formats are included. An approved download should pin the revisions and
select safetensors plus required config/tokenizer/vocabulary files, not fetch
both weight formats indiscriminately.

All three model cards report the MIT license, and the project README lists
model checkpoints under MIT. MIT generally permits commercial use when its
notice and attribution conditions are met; this is not legal advice. Each
checkpoint is marked `gated: auto`: the public metadata is readable, but
accessing files requires accepting the Hugging Face conditions and sharing
account information as requested by the host. The project also contains
separately licensed evaluation/training data, and the inference code and
dependencies have their own licenses. Review those separately before
redistribution or commercial deployment.

The model repositories enable custom Transformers code (`trust_remote_code`).
Any evaluation must pin the listed revision, inspect the downloaded code, and
run it only in the isolated environment. Do not enable unpinned remote code in
the production backend.

### Candidate assessment

- **Start with the two 200M-labelled directional checkpoints.** Together they
  cover English↔Hindi and English↔Marathi. Keep IndicTrans2 as an experimental
  local translation candidate; the Phase 07 Qwen failure evidence motivates
  this comparison but does not predict its outcome.
- **Add the 320M-labelled Indic–Indic checkpoint** for Hindi↔Marathi, which the
  directional pair cannot provide directly.
- **Mixed Hindi-English and Marathi-English remain unproven.** Checkpoint
  support for a language pair is not evidence of within-utterance
  code-switching support. The models take a source/target language pair; they
  do not expose a mixed-language source code. Evaluate mixed captions as a
  separate track and never silently label a whole mixed caption as a known
  source language.
- The Hugging Face interface demonstrates PyTorch inference, GPU selection,
  FP16 conversion, and optional 4/8-bit quantization. The example loads all
  three models, batches four sentences, and uses beam search; that resource
  pattern is not appropriate to assume for ClassSync. The official repository
  also describes CTranslate2-ported artifacts for efficient inference.
  CTranslate2 4.9.5 is already installed in the project environment, but the
  exact distilled CTranslate2 artifact revisions, sizes, and Windows
  compatibility have not been verified here. Treat that as a follow-up
  runtime option, not as an already validated model path.

## Local environment and bounded installation plan

Snapshot from the current workstation:

| Resource | Observed |
| --- | --- |
| Host / WSL | Windows with WSL2 Ubuntu |
| Host / WSL Python | Windows project venv: Python 3.11.9; WSL Ubuntu: Python 3.14.4 |
| System RAM | 15.78 GiB total; 7.09 GiB available at inspection |
| GPU | NVIDIA RTX 3050 Laptop, compute capability 8.6, 6,144 MiB VRAM; 1,182 MiB in use on Windows and 1,471 MiB in use in a later WSL snapshot |
| Disk C: | 2.13 GiB free |
| Disk D: | 151.58 GiB free |
| WSL GPU access | `nvidia-smi` sees the GPU in Ubuntu WSL2; Windows CTranslate2 4.9.5 reports one CUDA device |

In the current project virtual environment, `ctranslate2==4.9.5`,
`faster-whisper==1.2.1`, `huggingface_hub==2.9.0`, and
`tokenizers==0.23.3` are present. `torch`, `transformers`, `sentencepiece`,
`sacremoses`, and `IndicTransToolkit` are absent. The current Python
environment therefore cannot load the Transformers checkpoints as-is.

The official Hugging Face setup script creates Python 3.9, installs PyTorch
from the CUDA 11.8 wheel index, requires `transformers>=4.33.2`, installs
SentencePiece, NLTK, Sacremoses, MosesTokenizer, and installs
`IndicTransToolkit` from its GitHub repository. It also installs optional
packages (`bitsandbytes`, `scipy`, `accelerate`, `datasets`, and
`flash-attn>=2.1`). The script is Conda/Bash-oriented and does not pin most
versions.

The current `IndicTransToolkit` 1.1.1 metadata adds a material compatibility
constraint: it requires Python >=3.10, recommends NumPy >=2.1, PyTorch >=2.5,
and Transformers >=4.51, and explicitly says it is for Linux/macOS and is not
built or tested on Windows. Its dependencies include Cython, Sacremoses,
Transformers, SacreBLEU, and `indic-nlp-library-itt`; the package compiles a
Cython extension. PyPI has Linux wheels through CPython 3.13, but none for
CPython 3.14. WSL currently has Python 3.14.4, no `pip`/`ensurepip`, no
compiler, and no Python 3.10–3.13 executable. The project venv has Python
3.11.9 on Windows, but the toolkit publishes no Windows wheel. Therefore the
native Windows Transformers route is not a supported setup, and the official
older bootstrap script's Python 3.9 conflicts with the current toolkit.

WSL2 Ubuntu can see the RTX 3050, but PyTorch GPU execution has not been
tested. Do not install the broad upstream shell script or compile a toolchain
into the shared WSL distribution as an implicit workaround.

**Proposed isolated setup after approval**

1. Use Ubuntu WSL2, not the native Windows process, for the HF Transformers
   interface. Obtain a Python 3.13 runtime in the isolated D: evaluation area
   (the compatible `indictranstoolkit==1.1.1` manylinux CPython 3.13 wheel is
   548,380 bytes) or separately approve a Linux build toolchain; do not modify
   the shared WSL distribution implicitly.
2. Keep the venv, Hugging Face cache, pip cache, benchmark outputs, and model
   files under `D:\ClassSync-translation-eval\` (mounted in WSL as
   `/mnt/d/ClassSync-translation-eval/`). Do not use C: or modify the
   repository venv.
3. Resolve/freeze PyTorch (CUDA build), Transformers `>=4.51,<5`, NumPy
   `>=2.1`, SentencePiece, NLTK, Sacremoses, MosesTokenizer,
   `indic-nlp-library-itt`, Cython, SacreBLEU, and `IndicTransToolkit==1.1.1`
   from its pinned upstream commit
   `3efb8418d0721b4ce267c2b3586899d313191357`. The toolkit's declared
   dependencies cover Cython, Sacremoses, Transformers, SacreBLEU, and
   `indic-nlp-library-itt`; the official example additionally imports
   SentencePiece, NLTK, MosesTokenizer, and PyTorch. `accelerate` may be
   needed by the chosen loading options. Do not add `bitsandbytes`,
   `flash-attn`, or training/evaluation extras unless a measured need and
   Linux compatibility justify them. Exact resolved versions and wheel sizes
   remain unknown until the isolated resolution step.
4. Verify `torch.cuda.is_available()` inside WSL before loading any weights.
   Smoke-test one short translation on CPU, then one model at a time on CUDA
   in FP16, batch one. Load/evict direction-specific models instead of
   eagerly loading all three. Preserve a tested CPU path if CUDA setup or
   headroom fails.
5. Download the three pinned safetensors checkpoints only after gated access
   is established. Budget about 3.1 GiB for the three weight files and reserve
   at least 5 GiB for model-side vocab/config/code, wheels, logs, and cache
   churn; record actual transfer sizes. D: has ample space.

An FP16 copy of the static weights is estimated from parameter counts at about
0.43–0.60 GiB per model, before CUDA context, activations, tokenizer, and
runtime allocations. This is an estimate, not measured peak VRAM. One
checkpoint at a time appears plausible against the observed roughly 4.8 GiB
free VRAM, but the running ASR/backend workload can reduce headroom; measure
it. The official code includes CPU inference. No CPU latency or RAM figure for
IndicTrans2 has been measured. Keep CPU fallback as a tested option, not a
real-time performance claim.

**Rollback:** stop the isolated evaluator, remove only the named
`D:\ClassSync-translation-eval` directory if the user approves cleanup, and
unset its process-local `HF_HOME`/`PIP_CACHE_DIR`. Do not alter the project
`.venv`, shared model caches, app configuration, or production dependencies.
No model files or packages have been installed in this phase.

## Technical-string protection design

The official Fairseq/CTranslate2 preprocessing path already normalizes
Indic-script numerals and uses placeholders for URLs, emails, selected
multi-number patterns, and social handles. That is useful prior art, but it
does not establish protection for equations, arbitrary numeric-plus-unit
values, programming syntax, technical acronyms, course glossary phrases, or
proper nouns. Its numeric patterns intentionally skip short matches, so a
value such as `5.0` is not guaranteed to be protected by that path.

For the evaluation adapter, use a separate deterministic span-protection
layer:

1. Scan the original text without transliteration or destructive Unicode
   normalization. Use Unicode-aware offsets and longest-match precedence:
   code spans/URLs/identifiers; equations and operator expressions; numeric
   values with their attached units; then explicit course glossary phrases,
   acronyms, and configured proper nouns. Resolve overlaps by documented
   priority and retain the exact original source span.
2. Replace each selected span with a unique, ordered opaque marker. Use a
   bounded marker count, avoid marker strings already present in the caption,
   and record the exact marker-to-source-span mapping. Do not turn extracted
   vocabulary into automatic correction rules.
3. Translate only after protection. Before restoration, require every expected
   marker to appear exactly once, reject unknown/duplicate/missing/modified
   markers, and verify expected order where the source spans are order-bound.
   Any check failure is a failed translation, never a success-shaped fallback.
4. Restore exact original spans and verify that no marker remains and every
   protected value, equation, unit, identifier, and glossary form is byte-for-
   byte preserved. Surface a retryable failure if validation fails.
5. Keep semantic review independent. Exact placeholder restoration does not
   prove that the surrounding sentence preserves negation, causal direction,
   comparison, argument roles, or completeness. Human reviewers must score
   those separately.

The marker encoding must be tested against the tokenizer/model before use;
ordinary angle-bracket markers may be split, rewritten, or translated.
Injective opaque strings alone do not guarantee stable tokenization. Do not
ship until missing, duplicated, reordered, and corrupted marker cases all fail
closed in deterministic tests.

## Translation adapter and mixed-source design

Keep the existing `TranslationAdapter` queue, stable caption IDs,
session-scoped deduplication, timeout/cancellation, persistence, and retry
contract. Add an isolated provider adapter selected by an explicit
source/target pair:

| Pair | Route |
| --- | --- |
| `en` → `hi` or `mr` | En–Indic checkpoint |
| `hi` or `mr` → `en` | Indic–En checkpoint |
| `hi` ↔ `mr` | Indic–Indic checkpoint |
| Anything else | Explicit unsupported-language failure |

The provider worker should have one bounded inference slot and a bounded
queue; return the original caption immediately from the existing service.
Translate finalized captions, preserve original text, return results keyed by
caption ID, and persist translation/status through the existing lifecycle.
Never let a delayed provisional result replace a finalized result. Split long
captions at sentence boundaries without reordering; reject or explicitly
report over-limit segments rather than silently truncating. Route to
`already_target` only when reliable language evidence supports it.

For code-switching, prefer trustworthy caption/word-level language metadata if
available. The current translation interface's whole-caption `auto` hint is
not itself a model language code. A dominant-script heuristic can be used
only as a separately measured routing aid; it cannot establish that a mixed
caption is translated correctly. Do not transliterate English terms as a
substitute for translation. Keep mixed Hindi-English and Marathi-English
fixtures, scores, and limitations separate from single-language scores.

## Fixture and human-review plan

`eval/translation_fixtures_phase07b.json` contains 33 deterministic fixtures:

| Group | Count |
| --- | ---: |
| Existing Phase 07 inputs reused for paired Qwen comparison | 10 |
| English → Hindi | 7 total |
| English → Marathi | 6 total |
| Hindi → English | 5 total |
| Marathi → English | 5 total |
| Mixed Hindi-English | 4 |
| Mixed Marathi-English | 5 |
| Already-target case | 1 |

The 23 single-language direction cases include the reused cases; mixed and
already-target cases are listed separately. Coverage includes computer
science, engineering terminology, multiword phrases, formulas, numerical
values, units, acronyms, proper nouns, negation, and longer explanations.
Every reference is marked `draft_unreviewed`; the old Phase 07 references
were also not independently reviewed.

Before scoring, have two independent Hindi/Marathi-English bilingual
reviewers verify each reference against its source, with technical subject
matter review for equations and engineering meaning. Resolve disagreements
with a third adjudicator. Keep the references locked before comparing system
outputs; blind reviewers to model identity. Record changes and reviewer status
without relabeling draft references as validated prematurely.

## Reproducible benchmark protocol

1. Use the exact same 33 source strings and target languages for Qwen 2.5 3B,
   each supported IndicTrans2 route, and IndicTrans2 with protection enabled.
   Include the ten legacy cases unchanged. No cloud translation provider is
   involved.
2. Run single-caption inference (batch one). Pin model revisions, tokenizer
   and library versions, generation settings, GPU/CPU mode, protection rules,
   and source commit. Record per-item output, status, model-load time, first
   result latency, total caption latency, and errors.
3. Measure cold start from process start through first translation and warm
   latency over repeated runs after warm-up. Report median and P95, not only
   averages. Record peak process RAM, host available RAM, and GPU/VRAM before,
   during, and after inference. Separate model-only from end-to-end adapter
   timings.
4. Repeat with ClassSync backend and intended local ASR services active.
   Capture GPU/host headroom and translation queue wait time. Never send audio
   or captions to Deepgram, Alibaba, or another cloud provider.
5. Have reviewers score semantic correctness, completeness/omissions,
   terminology, negation/relations, and fluency independently. Separately
   check equations, values, units, names, acronyms, and placeholder integrity
   for exact preservation. Report each category and disagreement; automated
   BLEU/chrF-style similarity can be supplemental only.
6. Report mixed-language separately; do not combine it into single-language
   accuracy. Establish quality and latency acceptance thresholds before any
   language is labeled production-validated.

## Current findings and remaining uncertainties

- **Confirmed from official metadata/docs:** the three checkpoint IDs,
  direction families, listed Hindi/Marathi/English codes, approximate weight
  sizes, MIT model-checkpoint license, gated file access, HF inference path,
  optional quantization examples, official CPU-capable inference code, and
  availability of CTranslate2-ported artifacts.
- **Locally confirmed:** host/WSL Python, GPU visibility, disk and RAM
  snapshots, the relevant project packages present/absent, and current
  WSL/toolkit platform mismatch.
- **Not measured or proven:** translation quality, Hindi/Marathi technical
  term accuracy, mixed-language performance, peak memory, CUDA compatibility
  of a pinned stack, Windows native compatibility, translation latency with
  ClassSync active, exact dependency wheel sizes, or CTranslate2 artifact
  checksums/sizes. No model has been downloaded or executed.

## Approval and access status

Approval to create an isolated environment and download the three pinned
checkpoints was received. The isolated WSL folder, SHA-verified `uv` bootstrap,
CPython 3.13.18 runtime, and empty venv now exist on D:. No Hugging Face token
is configured; the secure token request timed out without returning a secret.
The first CUDA 13.2 PyTorch dependency resolution timed out fetching an
NVIDIA-hosted wheel. Two CUDA 12.8 PyTorch 2.9.1 attempts then stalled
fetching large CUDA wheels; the serialized retry stalled on the 255.1 MiB
`nvidia-cusolver-cu12` download even with an extended timeout and was stopped.
`uv pip list` confirms the venv remains empty; no IndicTrans2 model weights
were requested or downloaded.

Next-step options are:

1. Retry the CUDA PyTorch package transfer with a different approved install
   source or continue the current CUDA 12.8 install; then retry secure gated
   model authentication when the private token request is available.
2. Use a CPU-only PyTorch environment for an explicitly CPU-scoped smoke test
   and benchmark, with GPU performance left unmeasured.
3. Investigate the official CTranslate2-exported distilled artifacts as an
   alternate packaging route. The existing Windows CTranslate2 runtime can
   see the GPU, but artifact IDs, sizes/checksums, and exact compatibility
   must be verified, and that would change the previously approved download
   artifacts.
4. Stop at this preparation stage.

No production source or dependencies were changed. The isolated venv remains
empty; no model weights were downloaded.

## Official sources

- [AI4Bharat IndicTrans2 repository and documentation](https://github.com/AI4Bharat/IndicTrans2)
- [Official Hugging Face-compatible interface and setup script](https://github.com/AI4Bharat/IndicTrans2/tree/main/huggingface_interface)
- [IndicTrans2 En–Indic distilled model card](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M) · [metadata/files](https://huggingface.co/api/models/ai4bharat/indictrans2-en-indic-dist-200M?blobs=true)
- [IndicTrans2 Indic–En distilled model card](https://huggingface.co/ai4bharat/indictrans2-indic-en-dist-200M) · [metadata/files](https://huggingface.co/api/models/ai4bharat/indictrans2-indic-en-dist-200M?blobs=true)
- [IndicTrans2 Indic–Indic distilled model card](https://huggingface.co/ai4bharat/indictrans2-indic-indic-dist-320M) · [metadata/files](https://huggingface.co/api/models/ai4bharat/indictrans2-indic-indic-dist-320M?blobs=true)
- [Official IndicTrans2 inference normalization and placeholder code](https://github.com/AI4Bharat/IndicTrans2/blob/main/inference/normalize_regex_inference.py)
- [IndicTransToolkit repository](https://github.com/VarunGumma/IndicTransToolkit)
- [IndicTransToolkit 1.1.1 package metadata and platform wheels](https://pypi.org/project/indictranstoolkit/1.1.1/)
- [PyTorch local installation selector](https://pytorch.org/get-started/locally/)
