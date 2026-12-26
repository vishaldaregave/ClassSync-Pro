# Open-Source Related Projects Survey & Architecture Analysis

This document surveys relevant open-source projects in the speech-to-text, meeting transcription, and educational note-taking domains, comparing architectural choices and informing ClassSync Pro's design.

---

## 1. Project Categories & Representative Work

### A. Speech Recognition Engines (Local & Edge)
- **IndicConformer (AI4Bharat)**: Multilingual speech recognition across Indian languages and English, supporting local execution.
- **sherpa-onnx** (Next-gen Kaldi): Lightweight, highly portable ONNX runtime for ASR, TTS, and VAD running on CPU with ~0.05 RTF.
- **whisper.cpp / faster-whisper**: High-performance C++/CTranslate2 implementations of Whisper for accurate offline transcription.

### B. Speaker Diarization & Voiceprints
- **3D-Speaker**: Multi-accent, far-field speaker recognition toolkit. The `eres2netv2` architecture provides high embedding stability on CPU.
- **pyannote.audio**: Neural speaker diarization pipeline.

### C. Voice Activity Detection (VAD)
- **silero-vad**: Ultra-lightweight (~1 MB), real-time neural VAD with low false-trigger rates and sub-millisecond execution.

### D. Meeting & Classroom AI Summarization
- **Open-WebUI / LibreChat**: Multi-model web interfaces for LLM interactions.
- **Meeting-Minutes-AI**: Post-meeting batch summarizers using OpenAI-compatible APIs.

---

## 2. Architectural Comparison Matrix

| Capability | Whisper / Whisper.cpp | SenseVoice (sherpa-onnx) | ClassSync Pro Architecture |
|---|---|---|---|
| **CPU Real-Time Factor (RTF)** | 0.40 - 0.50 (Small model) | 0.04 - 0.06 | **0.05 (local ONNX / IndicConformer)** |
| **Punctuation & Capitalization** | Integrated | External CT-Transformer | **CT-Transformer / Built-in Punctuation** |
| **Speaker Diarization** | External required | External required | **Integrated 3D-Speaker CPU** |
| **Math & LaTeX Rendering** | Text only | Text only | **KaTeX rendering + export** |
| **Offline Operation** | Full offline | Full offline | **Full local-first core** |
| **Textbook Cross-Reference** | None | None | **Syllabus / Material grounding** |

---

## 3. Architectural Conclusions

1. **Local-First Core**: Keep speech capture, diarization, and transcripts local on CPU/GPU for low latency, zero cloud costs, and full privacy compliance.
2. **Provider Adapters for Indian Languages**: Support AI4Bharat (IndicConformer), Sarvam Saaras v3, and Bhashini ULCA for Indian languages and Hinglish streaming alongside Whisper/SenseVoice.
3. **Domain Terminology Support**: Use phonetic matching and syllabus glossaries to handle Indian accent phonetic variations and multilingual code-mixing.
