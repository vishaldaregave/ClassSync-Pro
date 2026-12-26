import { useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { DEMOS, DemoKey, HelpDemoStyles } from './demos';
import BackButton from '@/components/feature/BackButton';
import { startGuide } from '@/hooks/useGuide';
import { useT } from '@/lib/i18n';

type CatId = 'record' | 'ai' | 'meeting' | 'manage' | 'account' | 'faq';

interface Faq {
  q: string;
  a: string[];
  route?: string;
  cta?: string;
}

const FAQS: Faq[] = [
  {
    q: 'How do I configure which features are enabled by default for recordings?',
    a: [
      'Go to Settings -> AI Processing Defaults and toggle the options you want: Real-time Correction, Smart Segmentation, Translation, or Auto Summaries.',
      'Once configured, every new recording will automatically use these settings without needing manual selection.',
    ],
    route: '/settings',
    cta: 'Open Settings',
  },
  {
    q: 'How do I record computer audio for online lectures or webinars?',
    a: [
      'Go to Settings -> Recording -> Default Audio Source and select "System Audio" (use microphone for in-person classes).',
      'When starting a recording in Chrome or Edge, select "Share Tab Audio" or "Share System Audio" in the browser prompt to capture audio.',
    ],
    route: '/settings',
    cta: 'Recording Settings',
  },
  {
    q: 'How do I switch recognition models, accents, or languages?',
    a: [
      'Go to Settings -> Recording -> Recognition Model to switch models.',
      'By default, local models run offline. For Indic languages or multilingual transcription, select the corresponding provider or cloud model.',
    ],
    route: '/settings',
    cta: 'Recording Settings',
  },
  {
    q: 'What should I do if multiple people speak simultaneously?',
    a: [
      'Enable the "Multi-speaker Separation (Experimental)" toggle in the recording bar. The backend separates overlapping speech streams onto distinct tracks.',
      'If separation is unavailable, it automatically falls back to standard recognition.',
    ],
  },
  {
    q: 'How can I prevent specialized terms from being misrecognized?',
    a: [
      '1. Enable "AI Real-time Correction" so LLM post-processing automatically corrects phonetic errors in context.',
      '2. Before recording, select the relevant subject in "Course Materials" to provide domain context.',
      '3. On the AI Summary tab, use "Replace All" to fix any remaining term across the transcript and update custom dictionaries.',
    ],
  },
  {
    q: 'How do I change "Speaker 1" to an actual name?',
    a: [
      'After recording ends, click any speaker label to rename them (e.g. "Prof. Sharma").',
      'The system saves the speaker voiceprint and automatically recognizes them in future lectures, updating across past sessions.',
    ],
  },
  {
    q: 'Will my lecture be lost if I close the tab or disconnect during recording?',
    a: [
      'No. Recording and recognition continue running on the server. When you reopen the page, the ongoing transcript is restored.',
      'Note: AI summaries are generated when you click "Stop Recording" -> "Confirm End", so remember to end sessions properly.',
    ],
  },
  {
    q: 'How do I export or share a lecture?',
    a: [
      'Export: Open the lecture from History and export as Word (.docx) or PDF.',
      'Share: Click "Share" on any lecture to create a read-only link. Recipients can view the transcript without logging in, and links can be revoked anytime.',
    ],
    route: '/course',
    cta: 'View History',
  },
  {
    q: 'Where are summaries, exam points, practice quizzes, and flashcards generated?',
    a: [
      'Lecture AI Summary: Generated automatically when ending a recording, or manually refreshed in the Summary tab.',
      'Course Summary, Exam Predictions, and Mock Exams: Open Dashboard -> click Total Courses -> select a course -> open the respective tabs.',
      'Flashcards and Self-Test Questions: Generated in the "Review" tab on the recording page.',
    ],
  },
  {
    q: 'Is my audio and lecture data secure? Is it uploaded anywhere?',
    a: [
      'Audio recognition and voiceprint identification run locally on your server; audio is never sent to third-party clouds unless explicitly configured.',
      'Only text transcripts are processed by the LLM when AI features (correction, summaries) are invoked.',
      'Each account is strictly isolated: you only see your own courses, timetable, and voiceprints.',
    ],
  },
  {
    q: 'Can I use this on mobile or tablet?',
    a: [
      'Yes. The web app is responsive and works smoothly on mobile and tablet browsers.',
      'You can record on a tablet in class and review transcripts or summaries on your phone or laptop with real-time sync.',
    ],
  },
  {
    q: 'How do I delete my account?',
    a: [
      'Go to Settings -> Account and click Delete Account.',
      'For security and cooling-off, the associated email cannot be registered again for 3 days.',
    ],
    route: '/settings',
    cta: 'Account Settings',
  },
];

interface Feature {
  icon: string;
  name: string;
  desc: string;
  route: string;
  cta?: string;
  demo?: DemoKey;
  steps?: string[];
  targets?: string[];
}

interface Category {
  id: CatId;
  label: string;
  icon: string;
  intro: string;
  features: Feature[];
}

const CATEGORIES: Category[] = [
  {
    id: 'record',
    label: 'Recording & Transcription',
    icon: 'ri-mic-line',
    intro: 'Turn lecture audio into text in real time. Processing and speaker diarization run securely without exposing audio data.',
    features: [
      {
        icon: 'ri-mic-2-line',
        name: 'Real-time Recording & Transcription',
        desc: 'Live streaming subtitles as you speak. Local ASR models process audio with zero dropouts even if the browser tab disconnects.',
        route: '/course',
        cta: 'Start Recording',
        demo: 'record',
        steps: [
          'Enter or update the lecture name in the Course Name field.',
          'Click "Start Recording" to begin audio capture.',
          'Click "Highlight" when a key concept is explained to mark the sentence.',
          'Click "Capture Board" to take a photo of the whiteboard or slide aligned to the timestamp.',
          'Click "Stop Recording" and confirm to generate AI summaries and archive the session.',
        ],
        targets: [
          '[data-guide="rec-name"]',
          '[data-guide="rec-start"]',
          '[data-guide="rec-mark"]',
          '[data-guide="rec-shoot"]',
          '[data-guide="rec-stop"]',
        ],
      },
      {
        icon: 'ri-user-voice-line',
        name: 'Speaker Diarization & Voiceprints',
        desc: 'Automatically distinguishes different speakers and tracks speaking time. Name speakers once and voiceprints recognize them automatically in future classes.',
        route: '/course',
        demo: 'speaker',
        steps: [
          'Record normally; sentences are tagged with speaker labels (e.g. Speaker 1).',
          'After recording, click a speaker label to rename them (e.g. Prof. Sharma).',
          'The voiceprint is saved and will be recognized in future sessions.',
          'Check the speaking distribution chart to review talk time.',
        ],
        targets: ['[data-guide="rec-start"]', '', '', ''],
      },
      {
        icon: 'ri-mark-pen-line',
        name: 'Highlight Key Points',
        desc: 'One-click highlighting of key sentences during or after recording. Highlights are preserved when exporting to Word or PDF.',
        route: '/course',
        demo: 'mark',
        steps: [
          'Click "Highlight" during recording to mark the current sentence.',
          'You can also click any sentence in the transcript history to toggle highlights.',
          'Exporting to Word or PDF retains all color highlights for fast revision.',
        ],
        targets: ['[data-guide="rec-mark"]', '', ''],
      },
      {
        icon: 'ri-camera-line',
        name: 'Capture Board & Slides',
        desc: 'Capture whiteboard photos or slide snapshots during class. Images are automatically synchronized with the exact audio timestamp.',
        route: '/course',
        demo: 'photo',
        steps: [
          'Click "Capture Board" during recording to snap the current board or screen.',
          'The snapshot is automatically linked to the current transcript timestamp.',
          'When reviewing, view the board snapshot side-by-side with the transcript.',
        ],
        targets: ['[data-guide="rec-shoot"]', '', ''],
      },
    ],
  },
  {
    id: 'ai',
    label: 'AI Capabilities',
    icon: 'ri-sparkling-2-line',
    intro: 'Enhance transcripts with real-time phonetic correction, sentence restructuring, and automated study aids.',
    features: [
      {
        icon: 'ri-eraser-line',
        name: 'AI Real-time Correction',
        desc: 'Asynchronously corrects phonetic errors and homophones in the background without stuttering the live captions.',
        route: '/course',
        demo: 'correction',
        steps: [
          'Enable "AI Real-time Correction" in the recording controls or settings.',
          'Transcripts appear instantly and stream smoothly.',
          'The AI corrects misheard terms in the background within seconds.',
        ],
        targets: ['[data-guide="ai-correct"]', '', ''],
      },
      {
        icon: 'ri-scissors-cut-line',
        name: 'AI Smart Segmentation',
        desc: 'Merges broken speech fragments caused by pauses into coherent, well-punctuated sentences.',
        route: '/course',
        demo: 'segment',
        steps: [
          'Enable "AI Smart Segmentation".',
          'Short ASR fragments are clustered semantically.',
          'Punctuation and casing are applied to form complete sentences.',
        ],
        targets: ['[data-guide="ai-seg"]', '', ''],
      },
      {
        icon: 'ri-translate-2',
        name: 'Auto Translation',
        desc: 'Detects spoken language and displays translated subtitles below the original text in real time.',
        route: '/course',
        demo: 'translate',
        steps: [
          'Enable "Auto Translation".',
          'The system detects speech and translates it in real time.',
          'Translated subtitles appear beneath the original transcript.',
        ],
      },
      {
        icon: 'ri-magic-line',
        name: 'AI Course Summary',
        desc: 'Generates structured lecture minutes and bullet points automatically upon stopping, or refreshed on demand.',
        route: '/course',
        demo: 'summary',
        steps: [
          'Click "Confirm End" to finish recording and trigger summary generation.',
          'Review the summary and key takeaways in the Summary tab.',
          'Click "Regenerate Summary" anytime from the transcription tab.',
        ],
        targets: ['[data-guide="rec-stop"]', '[data-guide="tab-summary"]', '[data-guide="gen-summary"]'],
      },
      {
        icon: 'ri-book-read-line',
        name: 'Flashcards & Quizzes',
        desc: 'Generates Q&A flashcards with spaced repetition scheduling and self-test practice questions.',
        route: '/course',
        cta: 'Open Review',
        demo: 'flashcard',
        steps: [
          'Switch to the "Review" tab and click "Generate Flashcards" or "Generate Quiz".',
          'Flip flashcard cards to test yourself and rate recall difficulty.',
          'Spaced repetition schedules your next revision session.',
          'Ask follow-up questions directly to the AI about the lecture.',
        ],
        targets: ['[data-guide="tab-review"]', '[data-guide="make-flashcard"]', '', ''],
      },
      {
        icon: 'ri-file-text-line',
        name: 'Course Comprehensive Summary',
        desc: 'Synthesizes multiple lecture sessions of a subject into a unified course syllabus summary.',
        route: '/',
        cta: 'Open Dashboard',
        demo: 'courseSummary',
        steps: [
          'Click the "Total Courses" card on the Dashboard to view your courses.',
          'Select the course you want to summarize.',
          'Navigate to the "Course Summary" tab.',
          'Click "Regenerate" to build a comprehensive summary across all sessions.',
        ],
        targets: ['[data-guide="dash-courses"]', '[data-guide="course-pick"]', '[data-guide="cd-tab-summary"]', '[data-guide="cd-regen"]'],
      },
      {
        icon: 'ri-pie-chart-2-line',
        name: 'Exam Prediction',
        desc: 'Analyzes lecture transcripts to identify high-probability exam topics and displays distribution charts.',
        route: '/',
        cta: 'Open Dashboard',
        demo: 'examPie',
        steps: [
          'Click "Total Courses" on the Dashboard.',
          'Select a course and open the "Exam Predictions" tab.',
          'Review topic weightings on the chart and click a topic to hear relevant audio clips.',
        ],
        targets: ['[data-guide="dash-courses"]', '[data-guide="course-pick"]', '[data-guide="cd-tab-exam"]', ''],
      },
      {
        icon: 'ri-file-list-3-line',
        name: 'Practice Exam Papers',
        desc: 'Generates practice quizzes with multiple-choice and conceptual questions based on actual lecture content.',
        route: '/',
        cta: 'Open Dashboard',
        demo: 'quiz',
        steps: [
          'Click "Total Courses" on the Dashboard and pick a course.',
          'Open the "Mock Exam" tab.',
          'Click "Regenerate" to create a fresh practice quiz and check your answers.',
        ],
        targets: ['[data-guide="dash-courses"]', '[data-guide="course-pick"]', '[data-guide="cd-tab-mock"]', '[data-guide="cd-regen"]'],
      },
    ],
  },
  {
    id: 'meeting',
    label: 'Meeting Translator',
    icon: 'ri-translate-2',
    intro: 'Real-time multi-language projection and minutes generation for presentations, classes, and conferences.',
    features: [
      {
        icon: 'ri-translate-2',
        name: 'Multilingual Live Subtitles',
        desc: 'Select up to 3 languages. Speak in one language while real-time subtitles display side-by-side in all selected languages.',
        route: '/meeting',
        cta: 'Open Meeting Translator',
        demo: 'meetingLive',
        steps: [
          'Select subtitle languages (up to 3) in the language selector.',
          'Click "Start" in the top bar and grant microphone access.',
          'Speak into the microphone; all selected languages appear in synchronized columns.',
          'Adjust microphone gain if recording a conference table.',
        ],
      },
      {
        icon: 'ri-slideshow-2-line',
        name: 'Projection Layouts',
        desc: 'Designed for projectors and large displays: full-width subtitles, zoomable font sizes, stacked or vertical columns, and fullscreen mode.',
        route: '/meeting',
        cta: 'Open Meeting Translator',
        demo: 'meetingProjection',
        steps: [
          'Adjust font size using "-" / "%" / "+" for high visibility on large screens.',
          'Toggle between Horizontal (stacked) and Vertical (column) layouts.',
          'Click Fullscreen to project, and collapse the top bar for maximum screen area.',
        ],
      },
      {
        icon: 'ri-file-list-3-line',
        name: 'Meeting Minutes',
        desc: 'Automatically generates structured minutes with title, overview, key discussions, decisions, and action items with assignees.',
        route: '/meeting',
        cta: 'Open Meeting Translator',
        demo: 'meetingMinutes',
        steps: [
          'Click "Stop" to automatically generate meeting minutes.',
          'Select language tabs to view minutes in any translated language.',
          'Click "Export PDF" to export multi-language minutes in one document.',
        ],
      },
      {
        icon: 'ri-folder-3-line',
        name: 'File Library & Presentation',
        desc: 'Upload slide decks, PDFs, or videos to present alongside live subtitles with resizable split views.',
        route: '/meeting',
        cta: 'Open Meeting Translator',
        demo: 'meetingFiles',
        steps: [
          'Click "Files" to open the library and upload your PPT or video.',
          'Double-click a file to present it above the subtitle strip.',
          'Navigate slides with arrow keys and drag the divider to resize the view.',
          'Click close to return to full subtitle mode.',
        ],
      },
      {
        icon: 'ri-history-line',
        name: 'Meeting History',
        desc: 'Archived records of past meetings with bilingual transcripts and minutes, synced across devices.',
        route: '/meeting',
        cta: 'Open Meeting Translator',
        demo: 'meetingHistory',
        steps: [
          'Meetings are automatically saved upon ending.',
          'Click "History" in the top bar to review past meetings.',
          'Meeting records are also accessible directly from the Dashboard calendar.',
        ],
      },
    ],
  },
  {
    id: 'manage',
    label: 'Course & Material Management',
    icon: 'ri-folder-2-line',
    intro: 'Organize, search, share, and review lectures with syllabus integration.',
    features: [
      {
        icon: 'ri-history-line',
        name: 'Historical Lectures',
        desc: 'Search past lecture transcripts and summaries with instant keyword filtering and export to Word or PDF.',
        route: '/course',
        cta: 'View History',
        demo: 'history',
        steps: [
          'Open the History tab in Course View.',
          'Type keywords into the search box to filter lectures instantly.',
          'Click any lecture to view full transcript and summary.',
          'Export to Word (.docx) or PDF as needed.',
        ],
        targets: ['[data-guide="tab-history"]', '', '', ''],
      },
      {
        icon: 'ri-price-tag-3-line',
        name: 'Tag Management',
        desc: 'Assign color-coded tags to lectures (e.g. "Exam Review", "Important") for easy filtering and organization.',
        route: '/tags',
        cta: 'Manage Tags',
        demo: 'tag',
        steps: [
          'Click "Add Tag" on any lecture card to assign existing or new tags.',
          'Set custom names and color themes for each tag.',
          'Manage, rename, or delete tags on the Tag Management page.',
          'Filter the dashboard by tag to find related lectures instantly.',
        ],
        targets: ['[data-guide="tags-add"]', '', '', ''],
      },
      {
        icon: 'ri-booklet-line',
        name: 'Course Materials',
        desc: 'Browse official syllabi and reference materials by subject to improve AI correction context during lectures.',
        route: '/reference',
        cta: 'Open Materials',
        demo: 'reference',
        steps: [
          'Browse syllabi and reference documents by subject.',
          'Select relevant subjects before recording a lecture.',
          'Domain reference material is used as context for accurate terminology.',
        ],
      },
      {
        icon: 'ri-share-forward-line',
        name: 'Share Lectures',
        desc: 'Generate secure, read-only links to share lecture transcripts and summaries with peers without requiring login.',
        route: '/course',
        demo: 'share',
        steps: [
          'Click "Share" on any lecture to create a read-only link.',
          'Send the link to students or colleagues.',
          'Recipients can view transcripts and summaries without logging in.',
          'Revoke the link anytime to disable access immediately.',
        ],
      },
    ],
  },
  {
    id: 'account',
    label: 'Settings & Account',
    icon: 'ri-user-settings-line',
    intro: 'Customize recording defaults, AI preferences, audio inputs, and account details.',
    features: [
      {
        icon: 'ri-sparkling-line',
        name: 'AI Processing Defaults',
        desc: 'Configure default AI features to automatically run on every recording session without manual toggling.',
        route: '/settings',
        cta: 'Open Settings',
        demo: 'toggle',
        steps: [
          'Toggle default preferences for Correction, Segmentation, Translation, and Summaries.',
          'Future recording sessions will automatically launch with these options enabled.',
        ],
        targets: ['[data-guide="set-ai"]', ''],
      },
      {
        icon: 'ri-equalizer-line',
        name: 'Recording Settings',
        desc: 'Choose recognition models, microphone sensitivity, and audio input sources (microphone vs system audio).',
        route: '/settings',
        cta: 'Open Settings',
        steps: [
          'Click the "Recording" tab in Settings.',
          'Select your preferred recognition model and input sensitivity.',
          'Choose default audio source: Microphone for classrooms, System Audio for online calls.',
        ],
        targets: ['[data-guide="set-cat-record"]', '[data-guide="set-record"]', '[data-guide="set-record"]'],
      },
      {
        icon: 'ri-user-line',
        name: 'Account & Security',
        desc: 'View account details, role permissions, and sign out securely.',
        route: '/settings',
        cta: 'Open Settings',
        steps: [
          'Click the "Account" tab in Settings to view email and role.',
          'Click "Log Out" to securely terminate your active session.',
        ],
        targets: ['[data-guide="set-cat-account"]', '[data-guide="set-logout"]'],
      },
    ],
  },
];

export default function HelpPage() {
  const t = useT();
  const navigate = useNavigate();
  const [sp, setSp] = useSearchParams();
  const raw = sp.get('cat') || '';
  const active: CatId = (['record', 'ai', 'meeting', 'manage', 'account', 'faq'].includes(raw) ? raw : 'record') as CatId;
  const setActive = (id: CatId) => setSp({ cat: id }, { replace: true });
  const current = CATEGORIES.find((c) => c.id === active) ?? CATEGORIES[0];
  const [openFaq, setOpenFaq] = useState<number>(0);

  return (
    <div className="min-h-screen bg-background-100">
      <HelpDemoStyles />
      {/* Top bar */}
      <nav className="sticky top-0 z-30 bg-background-50/95 backdrop-blur-sm border-b border-background-200">
        <div className="flex items-center gap-3 h-14 px-6 max-w-7xl mx-auto">
          <BackButton className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-background-100 text-foreground-500 cursor-pointer">
            <i className="ri-arrow-left-line"></i>
          </BackButton>
          <h1 className="text-sm font-semibold text-foreground-900 flex items-center gap-2">
            <i className="ri-book-2-line"></i>{t('user_guide')}
          </h1>
          <button
            onClick={() => navigate('/')}
            className="ml-auto text-xs text-foreground-400 hover:text-foreground-600 flex items-center gap-1 cursor-pointer"
          >
            <i className="ri-home-4-line"></i>{t('back_to_dashboard')}
          </button>
        </div>
      </nav>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6">
        <div className="mb-5">
          <h2 className="text-2xl font-bold text-foreground-900">{t('feature_guide')}</h2>
          <p className="text-sm text-foreground-400 mt-1">
            {t('every_feature_comes_with_an_animated_demo_a_d')}
          </p>
        </div>

        <div className="flex flex-col md:flex-row gap-5 items-start">
          {/* Left: category sidebar */}
          <aside className="w-full md:w-56 flex-shrink-0 flex md:flex-col gap-1.5 overflow-x-auto md:sticky md:top-20 no-scrollbar">
            {CATEGORIES.map((c) => (
              <button
                key={c.id}
                onClick={() => setActive(c.id)}
                className={`flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-sm whitespace-nowrap cursor-pointer transition-colors flex-shrink-0 md:w-full ${
                  active === c.id
                    ? 'bg-accent-500 text-background-50 font-semibold shadow-sm'
                    : 'text-foreground-600 hover:bg-background-50'
                }`}
              >
                <i className={`${c.icon} text-base`}></i>
                <span>{c.label}</span>
                <span
                  className={`ml-auto text-xs ${
                    active === c.id ? 'text-background-50/80' : 'text-foreground-300'
                  }`}
                >
                  {c.features.length}
                </span>
              </button>
            ))}
            <button
              onClick={() => setActive('faq')}
              className={`flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-sm whitespace-nowrap cursor-pointer transition-colors flex-shrink-0 md:w-full ${
                active === 'faq'
                  ? 'bg-accent-500 text-background-50 font-semibold shadow-sm'
                  : 'text-foreground-600 hover:bg-background-50'
              }`}
            >
              <i className="ri-question-answer-line text-base"></i>
              <span>{t('faq')}</span>
              <span className={`ml-auto text-xs ${active === 'faq' ? 'text-background-50/80' : 'text-foreground-300'}`}>
                {FAQS.length}
              </span>
            </button>
          </aside>

          {/* Right: FAQ accordion, or feature cards under this category */}
          <div className="flex-1 min-w-0 w-full">
            <div className="mb-4">
              <h3 className="text-lg font-bold text-foreground-900 flex items-center gap-2">
                <i className={`${active === 'faq' ? 'ri-question-answer-line' : current.icon} text-accent-500`}></i>
                {active === 'faq' ? t('faq') : current.label}
              </h3>
              <p className="text-xs text-foreground-400 mt-1">
                {active === 'faq' ? t('quick_answers_to_common_how-tos_and_questions') : current.intro}
              </p>
            </div>

            {active === 'faq' ? (
              <div className="flex flex-col gap-2.5">
                {FAQS.map((f, i) => {
                  const open = openFaq === i;
                  return (
                    <div
                      key={i}
                      className={`bg-background-50 border rounded-2xl overflow-hidden transition-colors ${
                        open ? 'border-accent-400' : 'border-background-200'
                      }`}
                    >
                      <button
                        onClick={() => setOpenFaq(open ? -1 : i)}
                        className="w-full flex items-center gap-3 px-4 py-3.5 text-left cursor-pointer hover:bg-background-100/50"
                      >
                        <span className="w-6 h-6 flex-shrink-0 flex items-center justify-center rounded-lg bg-accent-100 text-accent-600 text-xs font-bold">
                          Q
                        </span>
                        <span className="flex-1 min-w-0 text-sm font-semibold text-foreground-900">{f.q}</span>
                        <i
                          className={`ri-arrow-down-s-line text-foreground-400 transition-transform ${
                            open ? 'rotate-180' : ''
                          }`}
                        ></i>
                      </button>
                      {open && (`
                        <div className="px-4 pb-4 pl-[3.25rem]">
                          <div className="space-y-2 border-l-2 border-accent-100 pl-3">
                            {f.a.map((line, j) => (
                              <p key={j} className="text-xs text-foreground-600 leading-relaxed">
                                {line}
                              </p>
                            ))}
                          </div>
                          {f.route && (
                            <button
                              onClick={() => navigate(f.route!)}
                              className="mt-3 ml-3 inline-flex items-center gap-1 text-xs font-semibold text-accent-600 hover:text-accent-700 cursor-pointer"
                            >
                              {f.cta ?? 'Try It'}
                              <i className="ri-arrow-right-line"></i>
                            </button>
                          )}
                        </div>
                      `)}
                    </div>
                  );
                })}
              </div>
            ) : (
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
              {current.features.map((f) => {
                const Demo = f.demo ? DEMOS[f.demo] : null;
                return (
                  <div
                    key={f.name}
                    className="flex flex-col bg-background-50 border border-background-200 rounded-2xl p-4 hover:border-accent-400 transition-colors"
                  >
                    {/* Title */}
                    <div className="flex items-start gap-3 mb-3">
                      <div className="w-9 h-9 flex-shrink-0 flex items-center justify-center bg-accent-100 text-accent-600 rounded-xl">
                        <i className={`${f.icon} text-lg`}></i>
                      </div>
                      <div className="min-w-0">
                        <h4 className="text-sm font-semibold text-foreground-900">{f.name}</h4>
                        <p className="text-xs text-foreground-400 leading-relaxed mt-1">{f.desc}</p>
                      </div>
                    </div>

                    {/* Animated demo */}
                    {Demo && (
                      <div className="mb-3">
                        <Demo />
                      </div>
                    )}

                    {/* Steps */}
                    {f.steps && f.steps.length > 0 && (
                      <div className="mb-3">
                        <div className="flex items-center gap-1 text-[11px] font-semibold text-foreground-500 mb-2">
                          <i className="ri-list-ordered-2 text-accent-500"></i>
                          {t('steps')}
                        </div>
                        <ol className="space-y-1.5">
                          {f.steps.map((s, idx) => (
                            <li key={idx} className="flex items-start gap-2">
                              <span className="mt-px w-4 h-4 flex-shrink-0 flex items-center justify-center rounded-full bg-accent-100 text-accent-600 text-[9px] font-bold">
                                {idx + 1}
                              </span>
                              <span className="text-xs text-foreground-600 leading-relaxed">{s}</span>
                            </li>
                          ))}
                        </ol>
                      </div>
                    )}

                    {/* Go use it */}
                    <div className="mt-auto pt-3 border-t border-background-100">
                      <button
                        onClick={() => { startGuide(f.name, f.steps, f.targets); navigate(f.route); }}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-accent-600 hover:text-accent-700 cursor-pointer"
                      >
                        {f.cta ? f.cta : t('try_it')}
                        <i className="ri-arrow-right-line"></i>
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
