import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { DEMOS, DemoKey, HelpDemoStyles } from './demos';
import BackButton from '@/components/feature/BackButton';

type CatId = 'record' | 'ai' | 'manage' | 'account';

interface Feature {
  icon: string;
  name: string;
  desc: string;
  /** Mobile route the "go to app" button navigates to */
  route: string;
  /** Text for the "go to app" button, defaults to "Try it" */
  cta?: string;
  /** Key of the matching live-demo component (optional) */
  demo?: DemoKey;
  /** Steps (one by one) */
  steps?: string[];
}

interface Category {
  id: CatId;
  label: string;
  icon: string;
  intro: string;
  features: Feature[];
}

// Manual content: only documents features that actually exist in code, grouped by category. Routes adapted for mobile.
const CATEGORIES: Category[] = [
  {
    id: 'record',
    label: 'Recording & Transcription',
    icon: 'ri-mic-line',
    intro: 'Turn classroom audio into text in real time. Recording, recognition, and speaker separation all run on your device — no audio is ever uploaded.',
    features: [
      {
        icon: 'ri-mic-2-line',
        name: 'Live Recording & Transcription',
        desc: 'Subtitles appear as the teacher speaks, with a choice of SenseVoice / Paraformer / streaming recognition models. Recognition runs locally; transcription keeps going even if you close the page mid-recording, and it’s still there when you return.',
        route: '/record',
        cta: 'Start Recording',
        demo: 'record',
        steps: [
          'Navigate to the Record page and tap the red "Start Recording" button.',
          'Speak naturally or place your device near the instructor. Live subtitles will appear with timestamps.',
          'Switch recognition models or pause anytime. Transcription continues seamlessly in the background.',
          'When lecture ends, tap "Stop" and the session will be saved automatically.',
        ],
      },
      {
        icon: 'ri-user-voice-line',
        name: 'Speaker Separation & Voiceprints',
        desc: 'Automatically tells speakers apart by voice and tracks how long each one talks. After recording you can rename a speaker, and the system remembers their voiceprint to recognize the same person automatically next time.',
        route: '/record',
        demo: 'speaker',
        steps: [
          'Just record as usual — the system labels the speaker for each sentence automatically (e.g. “Speaker 1”).',
          'After recording ends, tap a speaker to rename them (e.g. “Prof. Wang”).',
          'Once renamed, the system remembers the voiceprint and recognizes this teacher automatically next time.',
          'Check each speaker’s share of speaking time in the statistics.',
        ],
      },
      {
        icon: 'ri-mark-pen-line',
        name: 'Mark Key Point',
        desc: 'Mark the sentence just spoken as a highlight with one tap while recording; you can also highlight sentences one by one in your history. The highlight color is preserved when exporting to Word, so key sentences stand out at a glance when you review.',
        route: '/record',
        demo: 'mark',
        steps: [
          'When you hear something important while recording, tap “Mark Highlight” to highlight the sentence just spoken.',
          'You can also tap any sentence in a past transcript to highlight it or remove the highlight.',
          'The highlight color is kept when exporting to Word.',
        ],
      },
      {
        icon: 'ri-camera-line',
        name: 'Capture Board',
        desc: 'Snap whiteboard or slide photos during lecture. Images and transcript timestamps synchronize automatically for synchronized visual and textual review.',
        route: '/record',
        demo: 'photo',
        steps: [
          'When you see important board notes while recording, tap “Capture Board” to snap the current view.',
          'The screenshot is automatically linked to the current transcript timestamp.',
          'When reviewing, the matching board screenshot appears right next to that timestamp.',
        ],
      },
    ],
  },
  {
    id: 'ai',
    label: 'AI Features',
    icon: 'ri-sparkling-2-line',
    intro: 'Leverage LLM intelligence to refine transcripts and convert raw lectures into structured study materials.',
    features: [
      {
        icon: 'ri-eraser-line',
        name: 'AI Real-Time Correction',
        desc: "After text appears, homophone errors are corrected asynchronously (e.g. \"Green Company\" -> \"Green's Formula\", \"projection\" -> \"mapping\"), bringing subtitles closer to what the teacher meant. It never interrupts the live subtitles - proofreading happens quietly in the background. Can be enabled by default in Settings.",
        route: '/record',
        demo: 'correction',
        steps: [
          'Enable "AI Real-Time Correction" while recording (or set it as default in Profile settings).',
          'Subtitles first stream rapidly for zero-lag display, followed by automatic intelligent polish.',
          'DeepSeek proofreads in the background and, a few seconds later, replaces homophone errors with the correct wording.',
        ],
      },
      {
        icon: 'ri-scissors-cut-line',
        name: 'AI Smart Segmentation',
        desc: 'A teacher’s pauses can break one sentence into many fragments. Smart segmentation merges the fragments by meaning, then adds punctuation and re-splits them, so the whole passage reads smoothly and coherently.',
        route: '/record',
        demo: 'segment',
        steps: [
          'Turn on “AI Smart Segmentation.”',
          'The system groups the ASR fragments — broken up by pauses — by meaning.',
          'After merging, it adds punctuation and re-splits automatically to produce smooth, complete sentences.',
        ],
      },
      {
        icon: 'ri-translate-2',
        name: 'Automatic English Translation',
        desc: 'When speech in other languages is detected, an automatic translation subtitle line is displayed below the source line for effortless bilingual comprehension.',
        route: '/record',
        demo: 'translate',
        steps: [
          'Turn on “Automatic English Translation.”',
          'The system translates automatically when it detects an English sentence.',
          'The translated subtitle fades in below the original line, side by side.',
        ],
      },
      {
        icon: 'ri-magic-line',
        name: 'AI Lesson Summary',
        desc: 'After you stop recording, an AI summary and key points for the lesson are compiled automatically, point by point. You can also regenerate them manually anytime in “Summary Preview.”',
        route: '/record',
        demo: 'summary',
        steps: [
          'Stop recording, and the system automatically generates a comprehensive session summary.',
          'Key takeaways and concepts are organized into clear bullet points.',
          'Tap "Regenerate" anytime inside the Summary tab to refresh analysis.',
        ],
      },
      {
        icon: 'ri-book-read-line',
        name: 'Review Flashcards & Self-Test',
        desc: 'Generate interactive Q&A flashcards (with spaced-repetition schedules) and self-tests from lecture content. Flip cards to reveal answers or query the AI assistant directly.',
        route: '/courses',
        cta: 'Go to Courses',
        demo: 'flashcard',
        steps: [
          'Tap "Generate Flashcards / Self-Test" in any lecture session details.',
          'Tap a card to flip it and see the answer, then rate how well you remembered it.',
          'The system schedules your next review using the Ebbinghaus curve.',
          'Got a question? Ask the AI directly about the lesson’s content.',
        ],
      },
      {
        icon: 'ri-file-text-line',
        name: 'Course Overview Summary',
        desc: 'Aggregate multiple lecture sessions into a master course summary, connecting concepts across the entire semester syllabus.',
        route: '/courses',
        cta: 'Go to Courses',
        demo: 'courseSummary',
        steps: [
          'Select any course from the Courses list.',
          'The system compiles key points across all recorded sessions.',
          'Generate a comprehensive master summary of the complete course.',
        ],
      },
      {
        icon: 'ri-pie-chart-2-line',
        name: 'Exam Topic Prediction',
        desc: 'The AI analyzes the lecture content to predict exam topics and shows each topic’s weight in a pie chart. Tap a topic to replay the matching audio clip, so your revision stays focused.',
        route: '/courses',
        cta: 'Go to Courses',
        demo: 'examPie',
        steps: [
          'Open "Exam Topic Prediction" in course details.',
          'View pie charts highlighting key exam topics weighted by instructor emphasis.',
          'Tap any exam topic to jump directly to audio segments where it was taught.',
        ],
      },
      {
        icon: 'ri-file-list-3-line',
        name: 'Mock Exam',
        desc: 'Generate mock exams with multiple-choice and conceptual questions based on actual course content for rigorous self-evaluation.',
        route: '/courses',
        cta: 'Go to Courses',
        demo: 'quiz',
        steps: [
          'Tap "Generate Mock Exam" in Course Details.',
          'AI generates test questions tailored to course lecture transcripts.',
          'Review answers and explanations after completion.',
        ],
      },
    ],
  },
  {
    id: 'manage',
    label: 'Courses & Materials',
    icon: 'ri-folder-2-line',
    intro: 'Archive, search, and share every session, with official syllabi integrated for reference.',
    features: [
      {
        icon: 'ri-history-line',
        name: 'Past Sessions',
        desc: 'View and search the transcript and summary of every past session, with instant keyword search and export to Word / PDF for archiving.',
        route: '/courses',
        cta: 'View History',
        demo: 'history',
        steps: [
          'Open the list of past sessions.',
          'Type a keyword in the search box to filter matching sessions in real time.',
          'Open a session to view its full transcript and summary.',
          'Export to Word or PDF when needed.',
        ],
      },
      {
        icon: 'ri-price-tag-3-line',
        name: 'Tag Management',
        desc: 'Add colored tags to courses and manage all your tags in one place, making it easy to organize and quickly find them by theme (e.g. “Final Exam Key” or “Common Mistakes”).',
        route: '/tags',
        cta: 'Manage Tags',
        demo: 'tag',
        steps: [
          'Tap “Add Tag” on a course and pick an existing tag or create a new one.',
          'Set a name and color for the tag.',
          'Add, delete, and rename tags all in one place on the Tag Management page.',
          'Filter by tag to quickly find related courses.',
        ],
      },
      {
        icon: 'ri-booklet-line',
        name: 'Reference Materials',
        desc: 'Browse official syllabi / reference PDFs by subject. Check the relevant subject before recording to use it as context for AI correction, improving recognition of technical terms.',
        route: '/syllabus',
        cta: 'Open Materials',
        demo: 'reference',
        steps: [
          'Open Reference Materials and browse syllabi / PDFs by subject.',
          'Check the subject relevant to this session before recording.',
          'That material then serves as context for AI correction, making terminology more accurate.',
        ],
      },
      {
        icon: 'ri-share-forward-line',
        name: 'Share Session',
        desc: 'Generate read-only shareable links for sessions. Recipients can view transcripts and summaries without logging in. Links can be revoked anytime.',
        route: '/courses',
        cta: 'Go to Courses',
        demo: 'share',
        steps: [
          'Tap “Share” on a session to generate a read-only link.',
          'Send the link to a classmate or teacher.',
          'They can view it without signing in.',
          'When you no longer want to share, revoke the link with one tap to disable it.',
        ],
      },
    ],
  },
  {
    id: 'account',
    label: 'Settings & Account',
    icon: 'ri-user-settings-line',
    intro: 'Preset recording and AI behavior to match your habits, and manage your account.',
    features: [
      {
        icon: 'ri-sparkling-line',
        name: 'AI Processing Defaults',
        desc: 'Configure default AI features for recordings: Real-Time Correction, Smart Segmentation, and Live Translation.',
        route: '/profile',
        cta: 'Go to Settings',
        demo: 'toggle',
        steps: [
          'Navigate to Profile → "AI Processing Defaults".',
          'Toggle on the AI features you want enabled by default.',
          'All future recordings will automatically apply these settings.',
        ],
      },
      {
        icon: 'ri-equalizer-line',
        name: 'Recording Settings',
        desc: 'Adjust microphone pickup sensitivity and select input audio sources (Microphone or System Audio for online lectures).',
        route: '/profile',
        cta: 'Go to Settings',
        steps: [
          'Navigate to Profile → "Pickup Sensitivity".',
          'Adjust slider according to ambient sound levels.',
          'Select recognition model and audio input device on the Record page.',
        ],
      },
      {
        icon: 'ri-user-line',
        name: 'Account & Sign Out',
        desc: 'View your current account and role, and sign out securely.',
        route: '/profile',
        cta: 'Go to Settings',
        steps: ['View account info and role in Profile page.', 'Tap "Sign Out" when needed.'],
      },
    ],
  },
];

export default function HelpPage() {
  const navigate = useNavigate();
  const [active, setActive] = useState<CatId>('record');
  const current = CATEGORIES.find((c) => c.id === active) ?? CATEGORIES[0];

  return (
    <div className="min-h-full bg-background-50">
      <HelpDemoStyles />

      {/* Header */}
      <div className="px-5 md:px-8 pt-6 md:pt-8 pb-4">
        <BackButton />
        <h1 className="text-lg md:text-2xl font-bold text-foreground-900 flex items-center gap-2">
          <i className="ri-book-2-line text-accent-500"></i>User Guide
        </h1>
        <p className="text-xs md:text-sm text-foreground-400 mt-1">
          Every feature includes dynamic demos, explanations, and step-by-step guides. Tap "Try it" to jump directly to that page.
        </p>
      </div>

      <div className="px-5 md:px-8 pb-8 max-w-5xl">
        {/* Category switch: chips scroll horizontally on narrow screens, single row on wide screens */}
        <div className="flex gap-2 overflow-x-auto no-scrollbar -mx-5 px-5 md:mx-0 md:px-0 pb-1 mb-4">
          {CATEGORIES.map((c) => (
            <button
              key={c.id}
              onClick={() => setActive(c.id)}
              className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-sm whitespace-nowrap cursor-pointer transition-colors flex-shrink-0 ${
                active === c.id
                  ? 'bg-accent-500 text-background-50 font-semibold shadow-sm'
                  : 'bg-background-100 text-foreground-600 border border-background-200'
              }`}
            >
              <i className={`${c.icon} text-base`}></i>
              <span>{c.label}</span>
              <span
                className={`text-xs ${
                  active === c.id ? 'text-background-50/80' : 'text-foreground-300'
                }`}
              >
                {c.features.length}
              </span>
            </button>
          ))}
        </div>

        {/* Current category intro */}
        <div className="mb-4">
          <h3 className="text-base md:text-lg font-bold text-foreground-900 flex items-center gap-2">
            <i className={`${current.icon} text-accent-500`}></i>
            {current.label}
          </h3>
          <p className="text-xs text-foreground-400 mt-1">{current.intro}</p>
        </div>

        {/* Feature cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {current.features.map((f) => {
            const Demo = f.demo ? DEMOS[f.demo] : null;
            return (
              <div
                key={f.name}
                className="flex flex-col bg-background-50 border border-background-200 rounded-2xl p-4"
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

                {/* Live demo */}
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
                      Steps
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

                {/* Go to app */}
                <div className="mt-auto pt-3 border-t border-background-100">
                  <button
                    onClick={() => navigate(f.route)}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-accent-600 hover:text-accent-700 cursor-pointer"
                  >
                    {f.cta ?? 'Try it'}
                    <i className="ri-arrow-right-line"></i>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
