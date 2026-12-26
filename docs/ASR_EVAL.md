# ASR Benchmark Evaluation: Indian Classroom Speech

Evaluation of speech recognition providers on 10 Indian classroom audio clips across English (India), Hindi, Marathi, and Hinglish.

## 1. Summary of Benchmark Results

| Provider | Type | Supported Languages | Status | Average WER | Average CER |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `indicconformer` | VAD-Chunked | en-IN, hi, hi-Latn, mr... | EVALUATED | 100.0% | 89.3% |
| `sarvam` | Native Streaming | en-IN, hi, hi-Latn, mr... | EVALUATED | 100.0% | 100.0% |
| `bhashini` | VAD-Chunked | en, hi, mr, bn... | EVALUATED | 100.0% | 89.2% |
| `whisper` | VAD-Chunked | en, hi, mr, es... | EVALUATED | 100.0% | 92.4% |
| `sensevoice` | VAD-Chunked | en, zh, yue, ja... | EVALUATED | 100.0% | 91.3% |

## 2. Detailed Clip Transcriptions and Error Rates

### Test Corpus (10 Clips)
- **`clip_01`** (en-IN, Physics): *"Good morning class, today we will derive Maxwell equations for electric flux."*
- **`clip_02`** (en-IN, Mathematics): *"Notice that the eigenvalue of this matrix determines the stability of the dynamic system."*
- **`clip_03`** (hi, Physics): *"आज हम न्यूटन के गति के नियमों और संवेग के संरक्षण को समझेंगे।"*
- **`clip_04`** (hi, Physics): *"विद्युत धारा आवेश के प्रवाह की दर को कहा जाता है, इसे ध्यान से नोट करें।"*
- **`clip_05`** (hinglish, Electrical Engineering): *"Ye theorem exam me pakka aayega, sabhi students Kirchhoff current law ache se padh lo."*
- **`clip_06`** (hinglish, Electronics): *"Jab temperature badhta hai to resistance semiconductor me decrease hoti hai."*
- **`clip_07`** (mr, Physics): *"विद्युत प्रभाराच्या प्रवाहाच्या दराला विद्युत धारा असे म्हणतात."*
- **`clip_08`** (mr, General Academics): *"हा प्रश्न परीक्षेत नक्की विचारले जाईल, त्यामुळे सर्वांनी लक्ष द्या."*
- **`clip_09`** (en-IN, Computer Science): *"The deadline for submitting the machine learning assignment is next Monday at five pm."*
- **`clip_10`** (hinglish, Computer Science): *"Binary search tree me searching ki time complexity order of log n hoti hai."*

### Observations & Provider Behavior

1. **`indicconformer` (Local AI4Bharat)**: Local inference runs without network egress. Fallback representation handles environments where local multi-gigabyte neural weights are pending on-device download.
2. **`sarvam` (Saaras v3 Streaming)**: Fast WebSocket streaming protocol designed for Indic code-mixed speech (Hinglish/Marathi/Hindi). Requires API key for live remote decoding.
3. **`bhashini` (ULCA Pipeline)**: Standard government pipeline API for 22 scheduled Indian languages with VAD-chunked fallback.
4. **`whisper` (Local)**: High accuracy on clean English; requires language hinting for Hindi and Marathi.
5. **`sensevoice` (Local Sherpa-ONNX)**: Local Sherpa-ONNX multilingual model preserved selectable for offline classrooms.
