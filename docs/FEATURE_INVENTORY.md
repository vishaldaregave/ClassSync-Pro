# Feature & Capability Inventory: ClassSync Pro

This inventory documents every user-visible feature, backend capability, route, dependency, and manual verification test in ClassSync Pro.

---

## 1. Core Feature & Capability Matrix

| Feature / Capability | Description & Logic | Key Source Files | Route(s) / Entrypoints | Dependencies | Manual Verification Test |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Live Audio Recording & Ingestion** | Real-time audio stream capture via browser microphone or system loopback audio; frame-by-frame buffering at 16kHz mono. | `frontend/src/hooks/useLiveCaption.ts`, `backend/service/recorder.py`, `backend/service/audio.py` | WebSocket: `/ws` | Web Audio API, NumPy | Open `/app`, click "Start Recording" (or mic icon), speak into mic. Verify audio waveform moves and packets reach `/ws`. |
| **Streaming ASR: SenseVoice** | Offline CPU speech recognition using `sherpa-onnx` SenseVoice small model (zh/en/ja/ko/yue). Fast (RTF ~0.047), highly accurate. | `backend/service/asr.py`, `backend/service/asr_backends.py` | Called via `ASRWorker` on `/ws` | `sherpa-onnx`, ONNXRuntime | Set `asr.backend: "sensevoice"` in `config.json`. Speak English or regional languages; verify transcribed text appears within ~500ms. |
| **Streaming ASR: Zipformer** | Continuous streaming word-by-word streaming recognition with trailing silence endpointing and CT-Transformer punctuation. | `backend/service/stream_asr.py`, `backend/service/asr_backends.py` | `/ws` (streaming mode) | `sherpa-onnx` streaming zipformer | Set `asr.backend: "zipformer"`. Speak continuously; verify words stream incrementally before pause. |
| **Streaming ASR: Wu Dialect (WenetSpeech)** | On-device regional dialect recognition running on Conformer CTC ONNX model. | `backend/service/asr_backends.py` (`WenetCTCBackend`) | `/ws` | `sherpa-onnx` conformer CTC | Select dialect backend `wenet_ctc` with model configured; feed dialect audio; check output. |
| **ASR: Whisper / FunASR Backends** | Whisper (faster-whisper small/medium int8) or FunASR (`iic/SenseVoiceSmall`) local fallbacks. | `backend/service/asr_backends.py` (`WhisperBackend`, `FunASRBackend`) | `/ws` | `faster-whisper`, PyTorch / CTranslate2 | Configure `backend: "whisper"`; verify transcription completes on sentence pauses. |
| **Cloud ASR: DashScope / Paraformer / Gummy** | Optional cloud recognition adapter (Sarvam / Bhashini / compatible streaming API). | `backend/service/asr_backends.py` (`AliyunASRBackend`, `AliyunParaformerBackend`, `AliyunFunASRBackend`, `AliyunGummyBackend`) | `/ws` | `dashscope`, `DASHSCOPE_API_KEY` | Set `backend: "aliyun_paraformer"`; verify cloud recognition responses over WebSocket. |
| **Silero Voice Activity Detection (VAD)** | Energy & neural VAD segmentation. Chunks audio streams into speech utterances (threshold 0.35, min speech 180ms, min silence 600ms, max 12s). | `backend/service/vad.py` | Internal pipeline | Silero VAD ONNX model | Run `python backend/service/selftest.py <wav_file>`. Verify `VAD OK` and sentence splits reported. |
| **Speaker Diarization & Voiceprints** | Extracts speaker embedding vectors via `3D-Speaker` `eres2netv2` ONNX model; clusters voices into Teacher / Student IDs (EMA smoothing 0.25). | `backend/service/speaker.py`, `backend/service/voiceprint.py` | `/api/voiceprints`, `/api/voices` | `onnxruntime`, NumPy, cosine similarity | In a recording session with 2 different speakers, verify speaker tags (`Speaker 1`, `Speaker 2`) distinguish them. |
| **Optional GPU Overlap Separation** | Microservice client that posts dual-speaker overlapping audio to a GPU worker and receives 2 separated audio streams. | `backend/service/separator_client.py`, `backend/service/sep_worker.py` | Internal client call on overlap | `http.client`, NumPy, Jetson/GPU worker | Trigger overlap mode in `RecordingControls.tsx`; send mixed audio; check 2 streams returned. |
| **Term Correction & Domain Adaptation** | Corrects ASR homophone slips using subject glossaries and phonetic/accent-fuzzy matching (Soundex / Levenshtein). | `backend/service/term_fix.py`, `backend/service/subject_terms.py`, `backend/service/subject_terms.json` | `/api/terms/learn` | phonetic index, regex | Feed sentence with phonetic misspelling of a term registered in `subject_terms.json`; verify corrected string. |
| **Rule-Based Highlighting & Emphasis** | Real-time sentence scoring using verbal cues (strong +2, medium +1), definition phrasing (+2), math density (+1), repeated emphasis (+1). | `backend/service/highlight.py` | Internal ASR pipeline & `/api/transcript/{sid}/autohighlight` | Regex rules | In recording, speak "Notice that the definition of X is Y". Verify line tagged with `[Definition]` or `[Key Point]`. |
| **AI Summaries & Study Notes** | Generates structured markdown summaries, key concepts, formulas, exam hints, and student questions from transcripts via LLM. | `backend/service/summarize.py` | `POST /api/summarize`, `GET/POST /api/transcript/{sid}/summary` | DeepSeek API / LLM adapter, urllib | Click "Generate Summary" on any transcript session; inspect returned JSON cards and tabs. |
| **Course-Level Exam Prediction & Mock Tests** | Aggregates all session transcripts across an entire course to predict exam point distributions, KaTeX formulas, and 20-question mock tests. | `backend/service/course.py` | `POST /api/course/summary`, `POST /api/course/exam`, `POST /api/course/mock` | LLM adapter, KaTeX frontend | Open Course Detail page -> "Exam Prediction" -> Click "Generate Mock Exam". Check quiz rendered. |
| **Timetable OCR & Bell Schedule Import** | Extracts course timetable from screenshot or PDF using RapidOCR + LLM column reconstruction and bell schedule time mapping. | `backend/service/timetable.py` | `POST /api/import/timetable`, `POST /api/import/timetable-pdf` | RapidOCR / Qwen-VL, PyMuPDF (`fitz`) | Go to Dashboard -> Import Timetable -> upload timetable image; verify parsed course calendar. |
| **Official Syllabus Catalog & Proxy Cache** | Proxies and caches official course syllabus PDFs from university portals to avoid mixed-content / CORS issues. | `backend/service/syllabus_official.py`, `backend/service/syllabus.py` | `/api/syllabus`, `/api/syllabus/official/{school}/{course}` | `urllib.request` | Request `/api/syllabus/schools` and check cached syllabus PDF rendering. |
| **File Storage: Local Records & OSS** | Dual storage backend: saves audio (`.wav`), transcripts (`.jsonl`), board shots (`.jpg`), and notes locally in `records/` or S3-compatible object storage. | `backend/service/oss_store.py`, `backend/service/server.py` | `GET /api/audio/{sid}`, `GET /api/shot/{sid}/{file}` | Filesystem or `oss2` SDK | Record 10s audio, stop; verify `records/<sid>/audio.wav` and `transcript.jsonl` exist on disk. |
| **Classroom Media & Board Photos** | Uploads blackboard photos taken during class; attaches timestamps and notes; synchronizes with transcript timeline. | `backend/service/board.py` | `POST /api/shot/{sid}`, `GET /api/shots/{sid}`, `DELETE /api/shot/{sid}/{shot}` | Filesystem storage | Snap a board photo in Meeting mode; verify thumbnail appears in timeline strip at current timestamp. |
| **Class & Meeting Document Libraries** | Manages uploaded slides, PDFs, DOCX handouts; extracts text for LLM grounding and term correction. | `backend/service/class_files.py`, `backend/service/meeting.py` | `/api/class/files`, `/api/meeting/files` | `pypdf`, `python-docx` | Upload course slide PDF in Class Library; check text extraction and toggle inclusion in summary. |
| **User Authentication & PBKDF2 Sessions** | User registration with email verification code, PBKDF2 password hashing (600,000 iterations), token auth, brute-force IP lockout. | `backend/service/accounts.py`, `backend/service/mailer.py`, `backend/service/db.py` | `POST /api/register`, `POST /api/login`, `GET /api/me`, `POST /api/logout`, `POST /api/account/delete` | `hashlib`, `secrets`, PostgreSQL / SQLite | Register new account with test email, login, verify bearer token returned and stored in localStorage. |
| **Recordings, Courses & Tag Management** | Organizes classes into courses, tags (e.g. "Calculus", "Midterm"), semester calendars, and full-text search across transcripts. | `backend/service/course.py`, `backend/service/recordings_db.py` | `/api/courses`, `/api/tags`, `/api/search`, `/api/sessions` | SQLite / PostgreSQL | Search for a specific lecture keyword via `/api/search?q=integral`; verify matching transcript hits. |
| **Shared Transcript Link Sharing** | Generates revocable read-only public sharing keys for transcripts and AI summaries with password or expiry protection. | `backend/service/server.py` | `POST /api/share`, `GET /api/shares`, `GET /api/shared/{key}`, `POST /api/share/{key}/revoke` | In-memory / DB share store | Click "Share" on transcript, copy link, open in incognito window; verify read-only view. |
| **Word Office.js Add-in** | Desktop task pane extension for Microsoft Word; opens mic, streams live lecture captions and key points directly into document. | `backend/addin/manifest.xml`, `panel.html`, `panel.js`, `taskpane.html`, `taskpane.js` | Served from `https://localhost:5901/` static | Office.js, HTTPS, WebSocket | Sideload `manifest.xml` in MS Word; open task pane; click "Connect"; verify live captions insert into doc. |
| **Desktop React 19 Frontend** | Modern single-page web app built with React 19, TypeScript, Tailwind CSS, Vite, KaTeX, Recharts, and dnd-kit. | `frontend/src/*`, `frontend/vite.config.ts`, `frontend/package.json` | Served at `/app`, `/app/{tail:.*}` | Node.js, Vite, React 19 | Run `cd frontend && npm run dev`; navigate to `http://localhost:5173`; verify interactive UI. |

---

## 2. Exhaustive List of All 80 aiohttp Routes in `server.py`

| # | HTTP Method | Route Path | Handler Function / Callback | Auth / Token Gate | Description |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `GET` | `/ws` | `self.ws_handler` | Token / Session | WebSocket connection for real-time classroom audio streaming, live transcript delivery, and speaker assignment. |
| 2 | `GET` | `/ws_meeting` | `self.meeting_ws` | Token / Session | WebSocket connection for meeting mode transcription, translation, and participant separation. |
| 3 | `POST` | `/api/meeting/minutes` | `self.api_meeting_minutes` | Yes | Generates structured meeting minutes and action items from meeting transcript using LLM. |
| 4 | `POST` | `/api/meeting/slides` | `self.api_meeting_slides` | Yes | Uploads and associates presentation slides with meeting timestamps. |
| 5 | `GET` | `/api/meeting/files` | `self.api_meeting_files` | Yes | Lists uploaded reference documents and files associated with meetings. |
| 6 | `POST` | `/api/meeting/files` | `self.api_meeting_file_upload` | Yes | Uploads a new document/slide to the meeting file repository. |
| 7 | `GET` | `/api/meeting/files/{id}` | `self.api_meeting_file_get` | Yes | Downloads or previews a specific meeting file by its ID. |
| 8 | `DELETE` | `/api/meeting/files/{id}` | `self.api_meeting_file_delete` | Yes | Deletes a meeting file from disk and database. |
| 9 | `GET` | `/api/class/files` | `self.api_class_files` | Yes | Lists textbook PDFs, lecture slides, and handouts in the classroom library. |
| 10 | `POST` | `/api/class/files` | `self.api_class_file_upload` | Yes | Uploads a classroom document, extracts text, and indexes it for summary grounding. |
| 11 | `GET` | `/api/class/files/{id}` | `self.api_class_file_get` | Yes | Retrieves a specific classroom file content. |
| 12 | `DELETE` | `/api/class/files/{id}` | `self.api_class_file_delete` | Yes | Removes a classroom file from storage and index. |
| 13 | `GET` | `/api/meeting/history` | `self.api_meeting_history` | Yes | Retrieves saved past meeting sessions and metadata. |
| 14 | `POST` | `/api/meeting/history` | `self.api_meeting_history_save` | Yes | Saves or updates a meeting session history record. |
| 15 | `DELETE` | `/api/meeting/history/{id}` | `self.api_meeting_history_delete` | Yes | Deletes a past meeting record. |
| 16 | `GET` | `/health` | `lambda r: web.json_response(...)` | No | Service health check endpoint returning server status and token requirements. |
| 17 | `POST` | `/api/register/code` | `self.api_register_code` | Public / Invite | Sends a registration verification OTP code to the provided email address via SMTP. |
| 18 | `POST` | `/api/register` | `self.api_register` | Public / Invite | Completes new user registration given email, OTP verification code, and password. |
| 19 | `POST` | `/api/login` | `self.api_login` | Public | Authenticates user credentials and issues a 30-day bearer session token. |
| 20 | `GET` | `/api/me` | `self.api_me` | Yes | Returns the authenticated user profile, role, email, and preferences. |
| 21 | `POST` | `/api/logout` | `self.api_logout` | Yes | Revokes the current session token. |
| 22 | `POST` | `/api/account/delete` | `self.api_account_delete` | Yes (Password required) | Permanently deletes account, voiceprints, recordings, notes, and imposes a 3-day email cooldown. |
| 23 | `POST` | `/api/summarize` | `self.api_summarize` | Yes | Triggers on-demand LLM summarization for a provided transcript. |
| 24 | `GET` | `/api/sessions` | `self.api_sessions` | Yes | Returns list of recorded lecture sessions filtered by user, course, or date. |
| 25 | `GET` | `/api/transcript/{sid}` | `self.api_transcript` | Yes | Retrieves the complete transcript for a recording session with speaker tags and timestamps. |
| 26 | `POST` | `/api/transcript/{sid}/edit` | `self.api_edit_line` | Yes | Edits the transcribed text of a specific sentence line in a session. |
| 27 | `GET` | `/api/transcript/{sid}/edits` | `self.api_edits` | Yes | Retrieves change history and manual edits made to session transcript lines. |
| 28 | `POST` | `/api/transcript/{sid}/mark` | `self.api_mark_line` | Yes | Toggles or sets a manual highlight/mark on a transcript line (`key`, `define`, or none). |
| 29 | `POST` | `/api/transcript/{sid}/autohighlight` | `self.api_autohighlight` | Yes | Runs heuristic rule-based or AI autohighlighting over the entire session transcript. |
| 30 | `POST` | `/api/transcript/{sid}/speaker` | `self.api_rename_speaker` | Yes | Renames a speaker ID across all lines in a session (e.g. `Speaker 1` -> `Prof. Sharma`). |
| 31 | `GET` | `/api/transcript/{sid}/note` | `self.api_get_note` | Yes | Retrieves user personal markdown notes written alongside the session transcript. |
| 32 | `POST` | `/api/transcript/{sid}/note` | `self.api_save_note` | Yes | Saves user personal notes for a session. |
| 33 | `POST` | `/api/transcript/{sid}/summary` | `self.api_save_summary` | Yes | Saves manual edits or generated AI summary for a session. |
| 34 | `GET` | `/api/transcript/{sid}/summary` | `self.api_get_summary` | Yes | Retrieves the cached AI summary, key concepts, and exam questions for a session. |
| 35 | `POST` | `/api/terms/learn` | `self.api_learn_term` | Yes | Adds a corrected technical term to user's learned domain terms glossary. |
| 36 | `POST` | `/api/import/timetable` | `self.api_import_timetable` | Yes | Parses timetable screenshot image using OCR and structures it into semester calendar. |
| 37 | `POST` | `/api/import/timetable-pdf` | `self.api_import_timetable_pdf` | Yes | Parses timetable PDF document and extracts recurring course schedules. |
| 38 | `GET` | `/api/syllabus` | `self.api_syllabus_list` | Yes | Lists available course syllabi in local database. |
| 39 | `GET` | `/api/syllabus/schools` | `self.api_syllabus_schools` | Yes | Returns list of educational institutions in official syllabus catalog. |
| 40 | `GET` | `/api/syllabus/official/{school}/{course}` | `self.api_syllabus_official_pdf` | Yes | Proxies and returns official syllabus PDF for a course from the school catalog. |
| 41 | `GET` | `/api/syllabus/page/{school}/{course}` | `self.api_syllabus_official_page` | Yes | Proxies school syllabus web portal page. |
| 42 | `GET` | `/api/syllabus/{name}` | `self.api_syllabus_get` | Yes | Retrieves parsed syllabus JSON for a specific course name. |
| 43 | `GET` | `/api/voices` | `self.api_voices` | Yes | Returns active voice IDs detected across recent classroom sessions. |
| 44 | `GET` | `/api/voiceprints` | `self.api_voiceprints` | Yes | Lists saved voiceprint profiles (name, audio sample, embedding status). |
| 45 | `POST` | `/api/voiceprints` | `self.api_voiceprint_add` | Yes | Registers a new speaker voiceprint from audio sample. |
| 46 | `DELETE` | `/api/voiceprints/{id}` | `self.api_voiceprint_delete` | Yes | Deletes a saved voiceprint profile. |
| 47 | `GET` | `/api/schedule` | `self.api_get_schedule` | Yes | Retrieves student's semester timetable and class calendar schedule. |
| 48 | `POST` | `/api/schedule` | `self.api_save_schedule` | Yes | Saves or updates student semester timetable schedule. |
| 49 | `GET` | `/api/tags` | `self.api_get_tags` | Yes | Lists all custom user course tags. |
| 50 | `POST` | `/api/tags` | `self.api_save_tags` | Yes | Creates or updates user course tags. |
| 51 | `GET` | `/api/settings` | `self.api_get_settings` | Yes | Retrieves user preferences (audio device, VAD sensitivity, UI language, theme). |
| 52 | `POST` | `/api/settings` | `self.api_save_settings` | Yes | Saves user preferences. |
| 53 | `POST` | `/api/course/summary` | `self.api_course_summary` | Yes | Synthesizes a high-level course overview across all semester classes. |
| 54 | `POST` | `/api/course/exam` | `self.api_course_exam` | Yes | Analyzes semester transcripts to generate exam-point probability distribution. |
| 55 | `POST` | `/api/course/mock` | `self.api_course_mock` | Yes | Generates a 20-question mock exam test paper with answers and explanations. |
| 56 | `POST` | `/api/share` | `self.api_share` | Yes | Generates a shareable URL key for a session transcript. |
| 57 | `GET` | `/api/shares` | `self.api_share_list` | Yes | Lists all active share links created by the user. |
| 58 | `POST` | `/api/share/{key}/revoke` | `self.api_share_revoke` | Yes | Revokes a previously generated share link. |
| 59 | `GET` | `/api/shared/{key}` | `self.api_shared` | Public | Serves read-only shared transcript and summary to public visitors. |
| 60 | `GET` | `/api/audio/{sid}` | `self.api_audio` | Yes | Streams or serves the recorded `.wav` audio file for session replay. |
| 61 | `GET` | `/api/search` | `self.api_search` | Yes | Performs full-text search across all recorded transcripts and notes. |
| 62 | `POST` | `/api/study` | `self.api_study` | Yes | Generates study flashcards and interactive Q&A items from lecture text. |
| 63 | `POST` | `/api/ask` | `self.api_ask` | Yes | Interactive RAG/AI chat answering questions grounded in class transcripts. |
| 64 | `POST` | `/api/shot/{sid}` | `self.api_shot_add` | Yes | Uploads a blackboard photo taken during a lecture session. |
| 65 | `GET` | `/api/shots/{sid}` | `self.api_shots` | Yes | Lists all blackboard photos attached to a session with timestamps. |
| 66 | `GET` | `/api/shot/{sid}/{file}` | `self.api_shot_file` | Yes | Serves blackboard photo JPEG/PNG file. |
| 67 | `DELETE` | `/api/shot/{sid}/{shot}` | `self.api_shot_delete` | Yes | Deletes a blackboard photo. |
| 68 | `POST` | `/api/shot/{sid}/{shot}/note` | `self.api_shot_note` | Yes | Attaches a textual caption or note to a blackboard photo. |
| 69 | `GET` | `/api/courses` | `self.api_courses` | Yes | Lists all enrolled courses for the authenticated user. |
| 70 | `POST` | `/api/courses` | `self.api_course_create` | Yes | Creates a new course entry in the database. |
| 71 | `PATCH` | `/api/courses/{cid}` | `self.api_course_update` | Yes | Updates course details (name, color, instructor, credits). |
| 72 | `DELETE` | `/api/courses/{cid}` | `self.api_course_delete` | Yes | Deletes a course and disassociates its sessions. |
| 73 | `POST` | `/api/sessions/{sid}/course` | `self.api_assign_course` | Yes | Links an existing recording session to a specific course. |
| 74 | `POST` | `/api/sessions/{sid}/tags` | `self.api_set_tags` | Yes | Updates tags associated with a recording session. |
| 75 | `POST` | `/api/sessions/{sid}/title` | `self.api_rename_session` | Yes | Renames a recording session title. |
| 76 | `GET` | `/app` | `spa` | Token / Public | Serves desktop single-page application `index.html`. |
| 77 | `GET` | `/app/{tail:.*}` | `spa` | Token / Public | SPA client-side route fallback for all `/app/*` navigation. |
| 78 | `GET` | `/m` | `spa_m` | Token / Public | Serves mobile/tablet web client entrypoint. |
| 79 | `GET` | `/m/{tail:.*}` | `spa_m` | Token / Public | Mobile SPA client-side route fallback. |
| 80 | `static` | `/` | `ADDIN_DIR` | Public | Serves Word Office.js add-in manifest, taskpane HTML, CSS, and icons. |

---

## 3. Configuration Keys Blueprint (`config.json` & Environment Variables)

| Section / Key | Type | Default Value | Description |
| :--- | :--- | :--- | :--- |
| `audio.device` | string/null | `null` | System audio input device index or name (`null` = default mic). |
| `audio.loopback` | boolean | `false` | Capture system audio output (loopback) instead of microphone. |
| `audio.gain` | float | `1.0` | Software input gain multiplier. |
| `vad.threshold` | float | `0.35` | Speech detection activation threshold (0.0 to 1.0). |
| `vad.exit_threshold` | float | `0.22` | Silence detection release threshold. |
| `vad.min_speech_ms` | integer | `180` | Minimum speech duration in milliseconds to trigger utterance. |
| `vad.min_silence_ms` | integer | `600` | Silence duration required to split an utterance into a sentence. |
| `vad.max_utterance_ms`| integer | `12000` | Maximum length of single utterance before forced soft cut. |
| `paragraph.new_para_gap_ms` | integer | `1500` | Silence gap triggering new paragraph in transcript. |
| `paragraph.break_on_speaker_change` | boolean | `true` | Split paragraphs automatically when speaker changes. |
| `asr.backend` | string | `"sensevoice"` | Active speech recognition engine (`sensevoice`, `zipformer`, `whisper`, `funasr`, `aliyun`). |
| `asr.model` | string | `"small"` | Whisper model size (`tiny`, `base`, `small`, `medium`). |
| `asr.compute_type` | string | `"int8"` | Quantization mode (`int8`, `float32`, `float16`). |
| `asr.prompt` | string | `"..."` | Acoustic / stylistic priming prompt for ASR. |
| `asr.hotwords` | string | `"..."` | Space-separated domain hotwords to bias recognition. |
| `asr.drop_texts` | array[str] | `["..."]` | Hallucination phrases to discard automatically. |
| `speaker.enabled` | boolean | `true` | Enable 3D-Speaker voiceprint clustering. |
| `speaker.model` | string | `"eres2netv2"` | Speaker embedding ONNX model name. |
| `speaker.threshold` | float | `0.3` | Cosine similarity threshold for speaker identification. |
| `highlight.enabled` | boolean | `true` | Enable automatic rule-based highlight scoring. |
| `highlight.key_score`| integer | `2` | Minimum score required to flag a sentence as a key point. |
| `server.port` | integer | `5901` | TCP port for aiohttp server. |
| `server.host` | string | `"0.0.0.0"` | Bind address (`0.0.0.0` for LAN access, `127.0.0.1` for local only). |
| `server.require_token`| boolean | `true` | Protect access behind session or global tokens. |
| `server.public` | boolean | `false` | Public internet mode with strict IP lockout and access logging. |
| `deepseek.base_url` | string | `"https://api.deepseek.com"` | Base URL for LLM summary service. |
| `deepseek.model` | string | `"deepseek-chat"` | LLM model name for summaries. |
