# Phase 08 multilingual study evaluation

## Scope and method

Ran the existing local Ollama `qwen2.5:3b` against four authored lecture
fixtures in English, Hindi, Marathi, and mixed English/Hindi/Marathi. Each
contains two timestamped transcript rows with three sentences. Two sentences
carry technical examples and one supplies a direct tutor answer. The fixtures
exercise equations, numbers and units, code, terminology, and negation.
Subtitle translation was disabled for this evaluation. No recorded audio was
used.

Run from the repository root with the existing backend environment and
loopback Ollama already serving the model.

```powershell
.\.venv\Scripts\python.exe eval/study_multilingual.py
```

The harness starts a temporary ClassSync HTTP app and calls the production
summary, study, and tutor endpoints sequentially. Each row reports total
request time, sampled peak host memory in use, Ollama runner memory metadata,
and the complete response. The measurement below is one warm pass. The
backend and unrelated host processes were active, and no recording or offline
ASR session was active. The study queue defers generation during recording.

## Measured results

| Fixture | Summary time | Summary sentences selected | Flashcards accepted | Flashcard time | Quiz items accepted | Quiz time | Tutor time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| English | 1.075 s | 2/3 | 3/3 | 7.662 s | 1/3 | 18.915 s | 1.617 s |
| Hindi | 1.233 s | 2/3 | 3/3 | 4.882 s | 2/3 | 31.884 s | 4.088 s |
| Marathi | 1.240 s | 2/3 | 3/3 | 4.799 s | 1/3 | 21.490 s | 4.242 s |
| Mixed | 1.386 s | 2/3 | 3/3 | 3.774 s | 3/3 | 19.360 s | 4.139 s |

- **Evidence:** All eight selected summary excerpts and all four tutor answers
  matched their exact source sentences. Each summary selected the two
  technical sentences and omitted the third, which was the answer to the
  separate tutor question. All four tutor answers matched their expected
  sentence and retained its source line ID and timestamp.
- **Study:** All 12 cards and all seven accepted quiz items reconstructed their
  original quotation when their correct answer replaced the blank. Each quiz
  explanation exactly matched the cited sentence. Duplicate or near-duplicate
  options caused the observed quiz rejections. Three of four quizzes returned
  partial sets. The checks measure fidelity and acceptance. An independent
  reviewer has yet to assess distractor plausibility or pedagogical value.
- **Resources:** Peak sampled host memory in use ranged from 12,820 to 14,402
  MiB across the requests. These are host-wide figures, including other local
  processes. Ollama reported 2,168,371,280 bytes of runner memory and zero
  bytes in VRAM. The 16 measured requests totaled 131.786 seconds. A cold
  start and concurrent ASR resource usage were outside this pass.
- **Course sources:** A second real local Qwen API evaluation summarized two
  synthetic lectures in 4.15 s. Its source manifest contained the PDF, DOCX,
  PPTX, saved syllabus, and board OCR. Course supplements guide excerpt
  selection and retain separate provenance. An automated API regression with
  deterministic model responses verified quoted answers from each of the
  three document types, the syllabus, and the saved lecture. The foreign-file
  request returned 403 in both evaluations.
- **Saved materials:** Production desktop and mobile bundles reopened saved
  summaries and their citations, plus saved flashcards and quizzes, through
  the actual local ClassSync backend. The browser test used deterministic
  Ollama responses to verify regeneration and persistence separately from
  model quality.

## Limitations

English, Hindi, and Marathi select the summary heading language. The body
uses verbatim excerpts, so code-switching, technical details and attribution
remain intact. Cards and quizzes ask learners to complete an original
lecture excerpt. Tutor answers are extractive and retrieval is lexical with
a small set of technical aliases. It can miss synonymous or indirectly
answerable questions, and source fidelity alone cannot establish relevance or
support for every model-selected excerpt.

This is a small structural test suite with authored fixtures. Live classroom
coverage, independent bilingual quality review, longer Marathi and mixed
lectures, OCR fidelity for scanned Indic PDFs, and semantic equivalence of
model-written distractors remain unmeasured. Phase 07B IndicTrans2 evaluation
remains deferred pending gated repository access.
