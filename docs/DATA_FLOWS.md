# Data Flows, Sovereign Boundaries & Egress Controls

This document details how personal data, audio, transcripts, images, and documents flow within **ClassSync Pro** and documents the sovereign egress boundaries enforced by default.

---

## 1. Sovereign Data Architecture & Ingress/Egress Boundaries

Under default configuration (`ALLOW_CROSS_BORDER_TRANSFER=false`), **zero student audio, transcripts, or personal data leave local or India-region infrastructure**. Every operation is local-first, and optional cloud integrations use sovereign provider adapters:

```
[ Student / Teacher ]
        |
        v
 [ Browser WebRTC ] 
        |  (WSS / HTTPS :5901 - TLS 1.3 encrypted)
        v
+-----------------------------------------------------------------------------------------+
|                              LOCAL HOST / INDIA VPC BOUNDARY                             |
|                                                                                         |
|  1. Ingestion: aiohttp server (Port 5901)                                               |
|  2. Voice Activity Detection: Silero VAD (100% Local CPU)                                |
|  3. Speaker Diarization: 3D-Speaker eres2netv2 (100% Local CPU)                         |
|  4. Highlighting: Heuristic Regex Cues (100% Local CPU)                                 |
|                                                                                         |
|  +-----------------------------------------------------------------------------------+  |
|  |                             PROVIDER ADAPTER GATEWAY                              |  |
|  |     (Enforces: ALLOW_CROSS_BORDER_TRANSFER=false; blocks unapproved egress)       |  |
|  +-----------------------------------------------------------------------------------+  |
|             |                             |                            |                |
|             v                             v                            v                |
|     [ ASR Adapter ]                [ LLM Adapter ]            [ Storage Adapter ]       |
|    - IndicConformer (Local)       - Local Ollama/vLLM        - Local records/ (Default) |
|    - Whisper / Sherpa-onnx        - AWS Bedrock (ap-south-1) - AWS S3 (ap-south-1, SSE) |
|    - Sarvam Saaras v3 (India)     - Azure OpenAI (Central IN)- MinIO (Self-hosted IN)   |
|    - Bhashini (Govt. India)       - Sarvam LLM (India)                                  |
|                                                                                         |
|  Database: PostgreSQL (India region) / Local SQLite                                     |
|  Logging: Local audit.jsonl synchronized via NPL/NIC NTP (CERT-In 2022 aligned)         |
+-----------------------------------------------------------------------------------------+
```

---

## 2. Local & Sovereign Provider Adapter Specifications

| Subsystem | Approved Local / India Provider Adapter | Processing Location | Sovereign Guarantee |
| :--- | :--- | :--- | :--- |
| **Speech Recognition** | `IndicConformerASRAdapter` (AI4Bharat / Indic-Transcribe) | Local GPU/CPU or India Cloud | Open-source (MIT); runs on self-hosted infrastructure. |
| **Speech Recognition** | `Whisper` / `SherpaOnnxASRAdapter` | Local CPU / Host | 100% offline; zero bytes transmitted over network. |
| **Speech Recognition** | `SarvamASRAdapter` (Saaras v3) | India (Bengaluru/Mumbai) | Data processed and stored inside India. |
| **Speech Recognition** | `BhashiniASRAdapter` | India (Govt. of India Cloud) | National Language Translation Mission (NLTM) sovereign platform. |
| **LLM Summaries** | `LocalLLMAdapter` (Ollama / vLLM) | Local Host / On-Premise | Open weights (Llama 3.2 / Qwen 2.5); runs fully offline. |
| **LLM Summaries** | `AWSBedrockIndiaAdapter` | AWS Mumbai (`ap-south-1`) | Encrypted in-transit & at-rest within AWS India boundary. |
| **LLM Summaries** | `AzureIndiaAdapter` | Azure Central India (Pune) | Customer data remains in India. |
| **Vision & OCR** | `TesseractIndicAdapter` / `RapidOCRLocalAdapter` | Local Host CPU | On-device OCR; timetable and board images never leave host. |
| **Object Storage** | `S3IndiaStorageAdapter` | AWS S3 Mumbai / MinIO India | Server-side encryption (SSE-S3/KMS), signed URLs only, private bucket. |
| **Authentication** | `IndianSMTPAdapter` (AWS SES Mumbai / Zoho IN) | India | TLS-encrypted email OTP delivery via Indian/institutional infrastructure. |
| **GPU Overlap Separation** | `separator_client.py` (`<LAN-IP>:<PORT>`) | Local LAN / On-Premise | Stays inside institution private network. |
| **Frontend Web Assets** | Local Vite bundle | Self-Hosted | No runtime calls to third-party font CDNs or analytics. |
