# System Architecture — ClassSync Pro (India Sovereign Deployment)

This document describes the sovereign, privacy-first system architecture of **ClassSync Pro**.

---

## 1. Architecture Overview

```
                                      CLASSSYNC PRO ARCHITECTURE
                                      
  +----------------------------------------------------------------------------------------------------+
  |                                        FRONTEND CLIENTS                                            |
  |  - Desktop Web: English Default, Semantic Keys, Noto Sans Devanagari & Atkinson Hyperlegible Fonts |
  |  - Companion Mobile App (/m): React 19 + Vite + Capacitor                                          |
  |  - Word Add-in: English Manifest & Taskpane, Institutional Config                                  |
  |  - Zero external CDN / Google Fonts at runtime (100% self-hosted static assets)                    |
  +----------------------------------------------------------------------------------------------------+
                                                   |
                                     (TLS 1.3 HTTPS / WSS on Port 5901)
                                                   v
  +----------------------------------------------------------------------------------------------------+
  |                          SOVEREIGN BACKEND (India VPC / On-Premise Host)                           |
  |                                                                                                    |
  |  +--------------------+  +---------------------+  +--------------------+  +---------------------+  |
  |  | Silero VAD (Local) |  | 3D-Speaker (Local)  |  | Highlight (Regex)  |  | Math/Greek (Eng/Ind)|  |
  |  +--------------------+  +---------------------+  +--------------------+  +---------------------+  |
  |                                                                                                    |
  |  +-----------------------------------------------------------------------------------------------+ |
  |  |                       PROVIDER ADAPTER GATEWAY (ALLOW_CROSS_BORDER_TRANSFER=false)            | |
  |  +-----------------------------------------------------------------------------------------------+ |
  |           |                        |                       |                       |               |
  |           v                        v                       v                       v               |
  |   +---------------+        +---------------+       +---------------+       +---------------+       |
  |   | ASR ADAPTERS  |        |  LLM ADAPTER  |       |  OCR ADAPTER  |       |STORAGE ADAPTER|       |
  |   +---------------+        +---------------+       +---------------+       +---------------+       |
  |   - IndicConformer         - Local Ollama/         - Tesseract OCR         - Local records/        |
  |     (AI4Bharat local)        vLLM (India GPU)        + Indic Packs           (default on-disk)     |
  |   - Sherpa-onnx            - AWS Bedrock           - RapidOCR (local)      - AWS S3 ap-south-1     |
  |     (SenseVoice/Zipf)        ap-south-1            - Self-hosted             (SSE, signed URLs,    |
  |   - Sarvam Saaras v3       - Azure OpenAI            Vision Model            private bucket)       |
  |     (India API/VPC)          Central India                                                         |
  |   - Bhashini (Govt)        - Sarvam LLM (IN)                                                       |
  |   - Deepgram (Gated*)                                                                              |
  |                                                                                                    |
  |  +-----------------------------------------------------------------------------------------------+ |
  |  |                       AUTHENTICATION, AUDIT & COMPLIANCE (CERT-In / DPDP)                     | |
  |  |  - Auth: India-hosted Email OTP (AWS SES Mumbai / Zoho IN) + Indian SMS Gateway / OIDC SSO     | |
  |  |  - Audit Logging: 180-day secure access logs, brute-force IP lockout, NPL/NIC NTP clock sync    | |
  |  |  - Data Residency Guard: Strict block on unapproved cross-border egress                        | |
  |  +-----------------------------------------------------------------------------------------------+ |
  +----------------------------------------------------------------------------------------------------+
```

*\*Deepgram requires explicit operator activation with a visible "Audio leaves India" banner.*

---

## 2. Core Architectural Components

| Architectural Component | Implementation | Technical Justification |
| :--- | :--- | :--- |
| **Hosting & Data Residency** | Strictly within **India Region** (AWS Mumbai `ap-south-1`, Hyderabad `ap-south-2`, Azure Central India, or Indian on-premise datacenter). | Mandatory under DPDP Act 2023 for student personal data and CERT-In directions. |
| **Speech Recognition (Local)** | **AI4Bharat IndicConformer 600M** / Indic-Transcribe (covering 22+ Indian languages: Hindi, Marathi, Tamil, etc., MIT License) + **Sherpa-onnx** / **Whisper** (offline). | Provides accurate recognition for Indian regional languages and accents without audio leaving the server. |
| **Speech Recognition (Cloud API)** | **Sarvam Saaras v3** (India cloud/VPC, code-mix Hinglish support) & **Bhashini** (Govt. of India NLTM API). Optional Deepgram behind explicit warning. | Audio processed entirely inside Indian jurisdiction with native support for Indian multilingual classrooms. |
| **Speech Translation** | **IndicTrans2** (self-hosted open weights), **Bhashini**, **Sarvam Translate**, or local LLM adapter. | Sovereign, accurate translation across Indian and global languages. |
| **LLM Summaries & Notes** | **Provider Adapter (OpenAI-compatible)**: Default **Local Ollama / vLLM** on local GPU (Llama 3.2, Qwen 2.5) or **AWS Bedrock / Azure OpenAI India**. | Prevents classroom lecture transcripts from crossing unapproved borders. |
| **Document & Board OCR** | **Self-hosted Tesseract with Indic language packs** + **RapidOCR (local ONNX)** + optional self-hosted multimodal model on local GPU. | Eliminates outbound image transmission of classroom blackboards and student schedules. |
| **File Storage** | **Local filesystem (`records/`)** by default, or **S3-compatible bucket in India region (`ap-south-1`)** with SSE-S3/KMS, private ACL, and presigned URLs. | Audio, transcripts, and board photos stored securely on sovereign storage infrastructure. |
| **Authentication & OTP** | **Indian Email/SMS Adapter**: AWS SES Mumbai, Zoho India, standard college SMTP, and SMS OTP with optional institutional OIDC SSO. | Reliable, local delivery of login verification codes. |
| **Frontend Localization** | **Semantic English keys** (e.g. `recording.start`) with English as default locale (`en`). | Clean, consistent international UI accessible across all institutions. |
| **Typography & Assets** | Self-hosted **Inter**, **Noto Sans Devanagari**, and **Atkinson Hyperlegible** bundled locally; 0 runtime CDN/Google Fonts queries. | Accessible, high-contrast, multi-script rendering without third-party tracking. |
| **Cybersecurity & Audit** | **CERT-In 2022 Aligned**: NTP synchronization with NPL India / NIC servers, 180-day structured access logs, progressive IP lockout. | Adherence to India's National Cyber Security directions under Section 70B(6) of IT Act, 2000. |

---

## 3. Architectural Design Principles

1. **Hybrid VAD Chunking for IndicConformer**: Pairing IndicConformer 600M with `silero-vad` emits chunks every 2.0–3.5 seconds during natural pauses, delivering near-streaming interactive captions while retaining 100% offline accuracy.
2. **Standard OpenAI-Compatible LLM Gateway**: The LLM adapter standardizes on the OpenAI API spec (`/v1/chat/completions`), supported natively by Ollama, vLLM, AWS Bedrock Converse, Azure OpenAI, and Sarvam AI for plug-and-play flexibility with zero vendor lock-in.
