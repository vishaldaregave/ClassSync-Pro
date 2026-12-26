# Data Processors Register (DPDP Act 2023 & DPDP Rules 2025)

> [!NOTE]
> This register lists all sub-processors and external service providers that may process personal data on behalf of EEClass India.
> Under Section 8(1) and 8(2) of the Digital Personal Data Protection (DPDP) Act 2023, the Data Fiduciary is responsible for any processing undertaken by a Data Processor under a valid contract or Data Processing Agreement (DPA).
> The **Contract / DPA Status** column is reserved for the institutional operator / deployer to record verified agreement references.

---

## 1. Hosting & Infrastructure

| Processor Name | Service Description | Personal Data Handled | Hosting & Processing Region | Egress / Transfer Safeguards | Contract / DPA Status (Operator to Fill) |
|---|---|---|---|---|---|
| **On-Premise / Campus Data Center** | Primary application host, database & storage | Audio recordings, transcripts, user credentials, class metadata, notes | Local Institutional Campus (India) | Local network isolation, encrypted storage | *N/A (First-party)* |
| **AWS India (Mumbai / `ap-south-1`)** *(Optional deployment)* | Cloud application hosting, RDS PostgreSQL, S3 bucket storage | User accounts, metadata, encrypted class audio & transcripts | Mumbai, Maharashtra, India (`ap-south-1`) | AWS Customer Agreement, India Data Residency, SSE-S3 / KMS encryption | `[ ]` |
| **Azure India (Pune / `centralindia`)** *(Optional deployment)* | Cloud virtual machine hosting & blob storage | Application backups, user metadata | Pune, Maharashtra, India (`centralindia`) | Microsoft Online Services Terms (OST) India, TLS 1.3 | `[ ]` |

---

## 2. Automated Speech Recognition (ASR) Providers

| Processor Name | Service Description | Personal Data Handled | Hosting & Processing Region | Egress / Transfer Safeguards | Contract / DPA Status (Operator to Fill) |
|---|---|---|---|---|---|
| **IndicConformer (Local AI4Bharat)** *(Default)* | Offline speech-to-text inference on host CPU/GPU | Classroom speech audio chunks (PCM 16kHz) | Local Server (India) | **Zero network egress**; 100% on-premises execution | *N/A (Open Source / On-Premise)* |
| **Sherpa-ONNX / Zipformer / SenseVoice** *(Optional local)* | Offline streaming ASR on local CPU | Microphone speech audio stream | Local Server (India) | **Zero network egress**; runs entirely in-process | *N/A (Open Source / On-Premise)* |
| **Sarvam AI (Saaras v3)** *(Cloud)* | Streaming speech recognition for Indian languages & Hinglish | Real-time audio stream via WebSocket | India Data Centers (Mumbai / Bengaluru) | Data processed entirely within India; TLS 1.3 encrypted WebSocket | `[ ]` |
| **Bhashini (National Language Translation Mission)** | Government ASR pipeline for 22 scheduled languages | Audio fragments via REST inference | Government MeitY / NIC Cloud (India) | Public Digital Infrastructure (DPI) terms, hosted in India | `[ ]` |
| **Deepgram Nova-2** *(Off by default)* | Streaming English speech recognition | Audio stream via WebSocket | United States / Global Cloud | **Cross-Border Transfer**: Disabled by default (`ALLOW_CROSS_BORDER=false`). Refuses execution unless explicitly enabled and admin acknowledged | `[ ]` |

---

## 3. Language Models (LLM) & Summarisation

| Processor Name | Service Description | Personal Data Handled | Hosting & Processing Region | Egress / Transfer Safeguards | Contract / DPA Status (Operator to Fill) |
|---|---|---|---|---|---|
| **Local Ollama / vLLM (Qwen2.5 / Llama 3.2)** *(Default)* | Local lecture summarisation, glossary generation, and revision QA | Lecture transcripts (with PII pre-redacted) | Local Server / Campus GPU (India) | **Zero network egress**; localhost socket communication | *N/A (Open Source / On-Premise)* |
| **AWS Bedrock Mumbai (`ap-south-1`)** *(Optional cloud)* | Managed LLM inference (Claude / Llama) | Lecture transcripts (PII pre-redacted) | Mumbai, India (`ap-south-1`) | AWS Data Processing Addendum (India Data Residency), TLS 1.3 | `[ ]` |
| **Azure OpenAI Central India (Pune)** *(Optional cloud)* | Managed GPT-4o / Mini inference | Lecture transcripts (PII pre-redacted) | Pune, India (`centralindia`) | Azure BAA & DPA, no data retention for model training | `[ ]` |
| **Sarvam LLM** *(Optional cloud)* | Indic language generation | Lecture transcripts in Hindi / Marathi | India Data Centers | India Data Residency | `[ ]` |

---

## 4. Verification & Communication Services

| Processor Name | Service Description | Personal Data Handled | Hosting & Processing Region | Egress / Transfer Safeguards | Contract / DPA Status (Operator to Fill) |
|---|---|---|---|---|---|
| **Campus / Local SMTP Server** | Email verification code & password reset delivery | Destination email address, verification codes | Local Campus / Educational Institution (India) | TLS delivery, internal mail relay | *N/A (Internal)* |
| **Amazon SES Mumbai (`ap-south-1`)** *(Optional)* | Outbound transactional emails | Destination email address, account notices | Mumbai, India (`ap-south-1`) | AWS DPA, India region | `[ ]` |
| **SMS Gateway (CDAC / NIC / SMS Provider)** *(Optional)* | Parental/Guardian OTP verification SMS | Guardian mobile phone number, 6-digit OTP code | India | Indian DLT-registered transactional SMS headers | `[ ]` |
| **DigiLocker / MeriPehchan** *(Pluggable stub)* | Government-authorized verifiable parental consent | Consent token, Aadhaar demographic verification token | National Informatics Centre (NIC) India | *Pluggable architecture; documented as not implemented in current release* | `[ ]` |

---

## 5. Verification & Operator Checklist

Before deploying EEClass India to production in an educational institution, the system administrator / legal officer must complete the following verifications:
- [ ] Confirm `ALLOW_CROSS_BORDER=false` in `config.json` to lock processing within Indian territory.
- [ ] Execute Data Processing Agreements (DPAs) with any chosen cloud processors (AWS, Sarvam, Azure).
- [ ] Verify that third-party processors do not use personal classroom audio or transcripts for AI model training or retention beyond session processing.
- [ ] Record the signed contract identifiers in the table above.
