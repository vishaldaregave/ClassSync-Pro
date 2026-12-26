// Recent user-facing updates shown in "What's New" (changelog). Newest first.
export interface Release {
  date: string; // YYYY-MM-DD
  items: string[];
}

export const CHANGELOG: Release[] = [
  {
    date: '2026-09-01',
    items: [
      'Export Mock Exams: In course "Mock Exams", click "Export" to save as Word or PDF with questions followed by reference answers and exam tips for self-study.',
      'Comprehensive AI Summaries: Covers the entire lecture rather than only the introduction; all announcements, guidelines, and schedules are included as key takeaways.',
      'New Post-Class Auto-Annotate: Click once on any recorded lecture to run AI across the transcript and highlight instructor definitions (green) and key points (yellow).',
    ],
  },
  {
    date: '2026-08-25',
    items: [
      'Added "Meeting Translation" guide: Multilingual live captions, presentation layout, meeting minutes, document management, and meeting history with interactive demos.',
    ],
  },
  {
    date: '2026-08-21',
    items: [
      'Meeting Translation History: Every meeting session with bilingual transcripts and minutes is automatically archived and synced across devices.',
      'Refined AI Translation: Real-time live captions followed by sentence-level AI refinement to eliminate ambiguities in streaming text.',
      'Meeting records now display on the dashboard calendar with translation icons for quick replay.',
      'Multi-Language Subtitles: Select up to 3 subtitle languages simultaneously (English, Hindi, French, German, Spanish, Japanese, Korean, etc.).',
    ],
  },
  {
    date: '2026-08-20',
    items: [
      'Added Meeting Translation: Live bidirectional speech translation with full-screen presentation mode.',
      'Automated Meeting Minutes: Automatically generates overview, discussion points, action items, and assignees.',
    ],
  },
  {
    date: '2026-08-18',
    items: [
      'Added FAQ & Troubleshooting guide covering audio setup, recording system audio, changing models, speaker separation, and term correction.',
    ],
  },
  {
    date: '2026-08-17',
    items: [
      'Added Speaker Overlap Separation (Experimental): Uses GPU to separate simultaneous overlapping speech into dual caption lines.',
      'Email OTP verification for user registration and account management.',
      'One-tap Term Correction in AI Summary: Replaces phonetic transcription slips across the transcript and updates glossaries.',
    ],
  },
  {
    date: '2026-08-11',
    items: [
      'Calendar drill-down: Drill down step by step from Year to Month, Week, and Day views.',
      'Standardized in-app dropdown menus across all platforms.',
      'Line icon redesign: Clean, consistent linear icons replacing emoji across recording bars and settings.',
    ],
  },
  {
    date: '2026-08-10',
    items: [
      'Multilingual Recognition: Recognizes English, French, German, Italian, Spanish, Russian, Japanese, Korean with live translation.',
      'Source ⇄ Target language swap picker.',
      'Continuous streaming recognition: Lower latency and natural sentence segmentation.',
      'Fixed system audio capture on desktop browsers.',
    ],
  },
  {
    date: '2026-08-06',
    items: [
      'Translation added French, German, Italian, Japanese, and Korean.',
      'Export to Word now produces authentic .docx files.',
      'AI summaries localized to current interface language.',
      'Dialect recognition support converted into standard language.',
    ],
  },
];

/** The newest release date — used to show/clear the "unseen updates" dot. */
export const LATEST_CHANGELOG = CHANGELOG[0]?.date ?? '';
