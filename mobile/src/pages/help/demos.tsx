import { useEffect, useState } from 'react';

/**
 * Collection of "live demo" components for the help/usage page.
 * All drawn with pure CSS / SVG / React state loops, with no external images / GIFs / assets,
 * keeping the app offline and self-contained. Animations use transform / opacity to stay lightweight.
 * Respects prefers-reduced-motion: when on, animations degrade to a static "final state".
 */

/* ------------------------------------------------------------------ */
/* Generic hooks                                                       */
/* ------------------------------------------------------------------ */

function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState<boolean>(() =>
    typeof window !== 'undefined' &&
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  );
  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    const onChange = () => setReduced(mq.matches);
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);
  return reduced;
}

/** Advance a step counter [0, total) on a loop. When reduced, freeze on the last frame. */
function useCycle(total: number, interval: number, reduced: boolean): number {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (reduced) {
      setI(total - 1);
      return;
    }
    setI(0);
    const id = window.setInterval(() => setI((v) => (v + 1) % total), interval);
    return () => window.clearInterval(id);
  }, [total, interval, reduced]);
  return reduced ? total - 1 : i;
}

/* ------------------------------------------------------------------ */
/* Keyframes injected once (rendered a single time for the whole page) */
/* ------------------------------------------------------------------ */

const KEYFRAMES = `
@keyframes hd-mic {
  0%,100% { transform: scale(1); box-shadow: 0 0 0 0 rgba(239,68,68,.5); }
  50%     { transform: scale(1.12); box-shadow: 0 0 0 6px rgba(239,68,68,0); }
}
@keyframes hd-bar {
  0%,100% { transform: scaleY(.35); }
  50%     { transform: scaleY(1); }
}
@keyframes hd-sweep {
  0%   { background-size: 0% 100%; }
  60%  { background-size: 100% 100%; }
  100% { background-size: 100% 100%; }
}
@keyframes hd-star {
  0%,55% { transform: scale(0) rotate(-40deg); opacity: 0; }
  70%    { transform: scale(1.35) rotate(0deg); opacity: 1; }
  100%   { transform: scale(1) rotate(0deg); opacity: 1; }
}
@keyframes hd-flip {
  0%,42%  { transform: rotateY(0deg); }
  50%,92% { transform: rotateY(180deg); }
  100%    { transform: rotateY(0deg); }
}
@keyframes hd-flash {
  0%,70%,100% { opacity: 0; }
  80%         { opacity: .85; }
}
@keyframes hd-shimmer {
  0%   { transform: translateX(-120%); }
  100% { transform: translateX(220%); }
}
@keyframes hd-caret {
  0%,100% { opacity: 1; }
  50%     { opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .hd-anim { animation: none !important; }
}
`;

export function HelpDemoStyles() {
  return <style dangerouslySetInnerHTML={{ __html: KEYFRAMES }} />;
}

/* ------------------------------------------------------------------ */
/* Mini "app UI" frame                                                  */
/* ------------------------------------------------------------------ */

function Screen({
  title,
  icon,
  children,
  tint = 'accent',
}: {
  title: string;
  icon: string;
  children: React.ReactNode;
  tint?: 'accent' | 'red';
}) {
  return (
    <div className="rounded-xl border border-background-200 bg-background-100 overflow-hidden select-none">
      <div className="flex items-center gap-1.5 px-2.5 h-6 bg-background-200/70 border-b border-background-200">
        <span className="w-1.5 h-1.5 rounded-full bg-red-400/70" />
        <span className="w-1.5 h-1.5 rounded-full bg-amber-400/70" />
        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400/70" />
        <span
          className={`ml-1 flex items-center gap-1 text-[10px] font-medium ${
            tint === 'red' ? 'text-red-500' : 'text-accent-600'
          }`}
        >
          <i className={icon} />
          {title}
        </span>
      </div>
      <div className="p-2.5">{children}</div>
    </div>
  );
}

/** Small speaker tag */
function Speaker({ who }: { who: 'teacher' | 'student' }) {
  const teacher = who === 'teacher';
  return (
    <span
      className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[9px] font-semibold flex-shrink-0 ${
        teacher ? 'bg-accent-100 text-accent-700' : 'bg-primary-100 text-primary-700'
      }`}
    >
      <i className={teacher ? 'ri-user-2-fill' : 'ri-user-3-line'} />
      {teacher ? 'Teacher' : 'Student 1'}
    </span>
  );
}

/* ================================================================== */
/* 1. Real-time recording transcription                                 */
/* ================================================================== */

const RECORD_LINES = [
  { t: '09:12', s: 'Today we’ll look at applications of Green’s theorem' },
  { t: '09:12', s: 'It links line integrals with double integrals' },
  { t: '09:13', s: 'Note the orientation must be positive — that is, counterclockwise' },
  { t: '09:13', s: 'Let’s look at a worked example' },
];

export function RecordDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(RECORD_LINES.length + 3, 900, reduced);
  const shown = Math.min(i, RECORD_LINES.length);
  return (
    <Screen title="Recording 00:41" icon="ri-mic-fill" tint="red">
      <div className="flex items-center gap-2 mb-2">
        <span
          className="hd-anim w-2.5 h-2.5 rounded-full bg-red-500 flex-shrink-0"
          style={{ animation: 'hd-mic 1.1s ease-in-out infinite' }}
        />
        <div className="flex items-end gap-[3px] h-4">
          {[0, 1, 2, 3, 4].map((k) => (
            <span
              key={k}
              className="hd-anim w-[3px] bg-accent-400 rounded-full h-full origin-bottom"
              style={{ animation: `hd-bar .7s ease-in-out ${k * 0.12}s infinite` }}
            />
          ))}
        </div>
        <span className="ml-auto text-[9px] text-foreground-400">SenseVoice · On-device</span>
      </div>
      <div className="space-y-1.5 min-h-[76px]">
        {RECORD_LINES.slice(0, shown).map((l, idx) => (
          <div key={idx} className="flex gap-1.5 text-[10px] leading-snug">
            <span className="text-foreground-300 font-mono flex-shrink-0">{l.t}</span>
            <span className="text-foreground-700">
              {l.s}
              {idx === shown - 1 && shown < RECORD_LINES.length && !reduced && (
                <span
                  className="hd-anim inline-block w-[2px] h-[10px] bg-accent-500 ml-0.5 align-middle"
                  style={{ animation: 'hd-caret .8s step-end infinite' }}
                />
              )}
            </span>
          </div>
        ))}
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 2. Speaker diarization and voiceprints                               */
/* ================================================================== */

const SPEAKER_LINES: { who: 'teacher' | 'student'; s: string }[] = [
  { who: 'teacher', s: 'Let’s see how to solve this limit problem — any ideas?' },
  { who: 'student', s: 'Teacher, can we use L’Hôpital’s rule?' },
  { who: 'teacher', s: 'Yes, but first check that it’s the 0/0 form' },
];

export function SpeakerDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(SPEAKER_LINES.length + 3, 1000, reduced);
  const shown = Math.min(i, SPEAKER_LINES.length);
  return (
    <Screen title="Speaker Separation" icon="ri-user-voice-fill">
      <div className="space-y-2 min-h-[92px]">
        {SPEAKER_LINES.slice(0, shown).map((l, idx) => (
          <div
            key={idx}
            className="flex items-start gap-1.5"
            style={{ transition: 'opacity .3s', opacity: 1 }}
          >
            <Speaker who={l.who} />
            <span className="text-[10px] text-foreground-700 leading-snug pt-0.5">{l.s}</span>
          </div>
        ))}
      </div>
      <div className="mt-2 pt-2 border-t border-background-200 flex items-center gap-2 text-[9px] text-foreground-400">
        <i className="ri-fingerprint-line text-accent-500" />
        Voiceprint saved · recognized automatically next time
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 3. Mark key points                                                   */
/* ================================================================== */

export function MarkDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(2, 2000, reduced);
  const marked = reduced || i >= 1;
  return (
    <Screen title="Class Subtitles" icon="ri-mark-pen-fill">
      <div className="space-y-1.5 text-[10px] leading-snug min-h-[86px]">
        <div className="text-foreground-500">This step is the key to the whole problem—</div>
        <div className="flex items-start gap-1">
          <span
            className={marked ? 'hd-anim rounded px-0.5 text-foreground-800 font-medium' : 'text-foreground-800 font-medium'}
            style={
              marked
                ? {
                    backgroundImage: 'linear-gradient(rgba(253,224,71,.85),rgba(253,224,71,.85))',
                    backgroundRepeat: 'no-repeat',
                    backgroundPosition: 'left center',
                    animation: reduced ? 'none' : 'hd-sweep 1s ease-out forwards',
                    backgroundSize: reduced ? '100% 100%' : undefined,
                  }
                : undefined
            }
          >
            Integration by substitution will definitely be on the final
          </span>
          {marked && (
            <i
              className="hd-anim ri-star-fill text-amber-400 text-[11px] flex-shrink-0"
              style={{ animation: reduced ? 'none' : 'hd-star 1.2s ease-out forwards' }}
            />
          )}
        </div>
        <div className="text-foreground-500">Be sure to practice it until you’ve got it down.</div>
      </div>
      <div className="mt-2 flex items-center gap-1 text-[9px] text-accent-600">
        <i className="ri-mark-pen-line" />
        Tap “Mark Highlight” to highlight the sentence just spoken
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 4. Snap the blackboard                                               */
/* ================================================================== */

export function PhotoDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(2, 2200, reduced);
  const captured = reduced || i >= 1;
  return (
    <Screen title="Capture Board" icon="ri-camera-fill">
      <div className="relative rounded-lg bg-foreground-900 h-[92px] overflow-hidden flex items-center justify-center">
        {/* Simulated blackboard writing */}
        <div className="text-center leading-relaxed">
          <div className="text-emerald-300 text-[11px] font-semibold">∮ P dx + Q dy</div>
          <div className="text-background-50/80 text-[10px]">= ∬ (∂Q/∂x − ∂P/∂y) dσ</div>
          <div className="text-amber-200/80 text-[9px] mt-0.5">— Green’s Theorem —</div>
        </div>
        {/* Viewfinder corners */}
        <span className="absolute top-1.5 left-1.5 w-3 h-3 border-t-2 border-l-2 border-accent-300/80 rounded-tl" />
        <span className="absolute top-1.5 right-1.5 w-3 h-3 border-t-2 border-r-2 border-accent-300/80 rounded-tr" />
        <span className="absolute bottom-1.5 left-1.5 w-3 h-3 border-b-2 border-l-2 border-accent-300/80 rounded-bl" />
        <span className="absolute bottom-1.5 right-1.5 w-3 h-3 border-b-2 border-r-2 border-accent-300/80 rounded-br" />
        {/* Shutter flash */}
        {!reduced && (
          <span
            className="hd-anim absolute inset-0 bg-white pointer-events-none"
            style={{ animation: 'hd-flash 2.2s ease-out infinite' }}
          />
        )}
      </div>
      <div className="mt-1.5 flex items-center gap-1 text-[9px] text-foreground-400">
        <i className={`ri-check-line ${captured ? 'text-emerald-500' : 'text-foreground-300'}`} />
        Saved — matched to transcript timestamp 09:13
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 5. AI real-time correction                                           */
/* ================================================================== */

export function CorrectionDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(4, 1100, reduced); // 0 original 1 highlight 2 corrected 3 hold
  const stage = reduced ? 2 : i;
  const wrong = stage <= 1;
  return (
    <Screen title="AI Real-Time Correction" icon="ri-eraser-fill">
      <div className="min-h-[70px] flex flex-col justify-center">
        <div className="text-[11px] leading-relaxed text-foreground-700">
          We use
          <span
            className="mx-0.5 rounded px-1 py-0.5 font-medium transition-all duration-500"
            style={
              wrong
                ? {
                    color: '#b91c1c',
                    background: stage === 1 ? 'rgba(254,202,202,.9)' : 'transparent',
                    textDecoration: stage === 1 ? 'line-through' : 'none',
                  }
                : { color: 'oklch(var(--accent-700))', background: 'rgba(153,246,228,.6)' }
            }
          >
            {wrong ? 'Green Company' : 'Green’s Theorem'}
          </span>
          to compute this line integral.
        </div>
        <div className="mt-2 flex items-center gap-1 text-[9px]">
          <i
            className={`transition-colors ${
              wrong ? 'ri-loader-4-line text-foreground-400' : 'ri-check-double-line text-accent-500'
            }`}
          />
          <span className="text-foreground-400">
            {wrong ? 'DeepSeek is proofreading homophone errors…' : 'Corrected "company" to "formula"'}
          </span>
        </div>
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 6. AI smart sentence segmentation                                    */
/* ================================================================== */

const FRAGMENTS = ['This', 'theorem', 'is very', 'important', 'everyone', 'note it down'];

export function SegmentDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(3, 1300, reduced); // 0 fragments 1 merged 2 hold
  const merged = reduced || i >= 1;
  return (
    <Screen title="AI Smart Segmentation" icon="ri-scissors-cut-fill">
      <div className="min-h-[86px] flex flex-col justify-center gap-2">
        <div>
          <div className="text-[9px] text-foreground-400 mb-1">ASR Fragments</div>
          <div className="flex flex-wrap gap-1">
            {FRAGMENTS.map((f, idx) => (
              <span
                key={idx}
                className="px-1.5 py-0.5 rounded-md bg-background-200 text-foreground-500 text-[10px] transition-all duration-500"
                style={{
                  opacity: merged ? 0.35 : 1,
                  transform: merged ? 'scale(.92)' : 'scale(1)',
                }}
              >
                {f}
              </span>
            ))}
          </div>
        </div>
        <div className="flex items-center justify-center">
          <i
            className="ri-arrow-down-line text-accent-500 text-sm transition-opacity duration-500"
            style={{ opacity: merged ? 1 : 0.2 }}
          />
        </div>
        <div
          className="rounded-lg bg-accent-100 text-accent-800 text-[11px] px-2 py-1.5 font-medium transition-all duration-500"
          style={{ opacity: merged ? 1 : 0, transform: merged ? 'translateY(0)' : 'translateY(6px)' }}
        >
          This theorem is very important — everyone note it down.
        </div>
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 7. Automatic English translation                                     */
/* ================================================================== */

export function TranslateDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(3, 1400, reduced);
  const translated = reduced || i >= 1;
  return (
    <Screen title="Automatic English Translation" icon="ri-translate-2">
      <div className="min-h-[74px] flex flex-col justify-center gap-2">
        <div className="flex items-start gap-1.5">
          <span className="px-1.5 py-0.5 rounded bg-primary-100 text-primary-700 text-[9px] font-semibold flex-shrink-0">
            EN
          </span>
          <span className="text-[11px] text-foreground-700 leading-snug">
            The derivative measures the rate of change.
          </span>
        </div>
        <div
          className="flex items-start gap-1.5 transition-all duration-500"
          style={{ opacity: translated ? 1 : 0, transform: translated ? 'translateY(0)' : 'translateY(8px)' }}
        >
          <span className="px-1.5 py-0.5 rounded bg-accent-100 text-accent-700 text-[9px] font-semibold flex-shrink-0">
            ZH
          </span>
          <span className="text-[11px] text-accent-800 leading-snug">The derivative describes how fast something changes.</span>
        </div>
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 8. AI course overview                                                */
/* ================================================================== */

const SUMMARY_POINTS = [
  'Green’s theorem connects line integrals with double integrals',
  'Precondition: the closed curve is positively oriented (counterclockwise)',
  'Typical use: evaluating complex line integrals',
];

export function SummaryDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(SUMMARY_POINTS.length + 3, 850, reduced);
  const shown = Math.min(i, SUMMARY_POINTS.length);
  return (
    <Screen title="AI Lesson Summary" icon="ri-magic-fill">
      <div className="text-[10px] font-semibold text-foreground-800 mb-1.5 flex items-center gap-1">
        <i className="ri-sparkling-2-line text-accent-500" />
        Key Points
      </div>
      <div className="space-y-1.5 min-h-[76px]">
        {SUMMARY_POINTS.slice(0, shown).map((p, idx) => (
          <div key={idx} className="flex items-start gap-1.5" style={{ opacity: 1 }}>
            <span className="mt-[3px] w-3.5 h-3.5 rounded-full bg-accent-100 text-accent-600 text-[8px] flex items-center justify-center flex-shrink-0 font-bold">
              {idx + 1}
            </span>
            <span className="text-[10px] text-foreground-600 leading-snug">{p}</span>
          </div>
        ))}
        {shown < SUMMARY_POINTS.length && !reduced && (
          <div className="flex items-center gap-1 text-[9px] text-foreground-300">
            <i className="ri-loader-4-line" /> AI is organizing…
          </div>
        )}
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 9. Review flashcards and self-test                                   */
/* ================================================================== */

export function FlashcardDemo() {
  const reduced = usePrefersReducedMotion();
  return (
    <Screen title="Study Flashcards" icon="ri-book-read-fill">
      <div className="flex items-center justify-center min-h-[92px]" style={{ perspective: '600px' }}>
        <div
          className="hd-anim relative w-[150px] h-[80px]"
          style={{
            transformStyle: 'preserve-3d',
            animation: reduced ? 'none' : 'hd-flip 4s ease-in-out infinite',
          }}
        >
          {/* Front: question */}
          <div
            className="absolute inset-0 rounded-xl bg-background-50 border border-background-200 flex flex-col items-center justify-center px-2"
            style={{ backfaceVisibility: 'hidden' }}
          >
            <span className="text-[9px] text-accent-600 font-semibold mb-1">Q</span>
            <span className="text-[10px] text-foreground-700 text-center leading-snug">
              What is the precondition for Green’s theorem to hold?
            </span>
          </div>
          {/* Back: answer */}
          <div
            className="absolute inset-0 rounded-xl bg-accent-500 text-background-50 flex flex-col items-center justify-center px-2"
            style={{ backfaceVisibility: 'hidden', transform: 'rotateY(180deg)' }}
          >
            <span className="text-[9px] font-semibold mb-1 opacity-80">A</span>
            <span className="text-[10px] text-center leading-snug">A closed region + a positively oriented curve</span>
          </div>
        </div>
      </div>
      <div className="mt-1 text-center text-[9px] text-foreground-400">
        <i className="ri-time-line mr-0.5" />Ebbinghaus schedule · review again tomorrow
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 10. Overall course summary (aggregating multiple sessions)         */
/* ================================================================== */

export function CourseSummaryDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(4, 900, reduced); // 3 sessions merge in one by one + hold
  const merged = Math.min(i, 3);
  const lessons = ['Lesson 3 · Line Integrals', 'Lesson 4 · Green’s Theorem', 'Lesson 5 · Surface Integrals'];
  return (
    <Screen title="Course Overview Summary" icon="ri-file-text-fill">
      <div className="flex gap-2 min-h-[92px]">
        <div className="flex flex-col gap-1 w-[46%]">
          {lessons.map((l, idx) => (
            <div
              key={idx}
              className="rounded-md border border-background-200 bg-background-50 px-1.5 py-1 text-[9px] text-foreground-500 transition-all duration-500 flex items-center gap-1"
              style={{ opacity: idx < merged ? 0.4 : 1 }}
            >
              <i className="ri-file-3-line text-foreground-300" />
              {l}
            </div>
          ))}
        </div>
        <div className="flex items-center">
          <i className="ri-arrow-right-line text-accent-500 text-sm" />
        </div>
        <div className="flex-1 rounded-lg bg-accent-100 border border-accent-200 p-2">
          <div className="text-[9px] font-semibold text-accent-700 mb-1 flex items-center gap-1">
            <i className="ri-booklet-fill" />Whole-Course Summary
          </div>
          <div className="space-y-1">
            {['Integral calculus threaded together', 'Connections between the formulas', 'Roundup of high-frequency exam topics'].map((t, idx) => (
              <div
                key={idx}
                className="text-[9px] text-accent-800 flex items-center gap-1 transition-all duration-500"
                style={{ opacity: idx < merged ? 1 : 0.15 }}
              >
                <i className="ri-checkbox-circle-fill text-[9px]" />
                {t}
              </div>
            ))}
          </div>
        </div>
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 11. Exam-point prediction (animated pie chart)                     */
/* ================================================================== */

const EXAM_SEGMENTS = [
  { label: 'Green’s Theorem', pct: 40, color: 'oklch(0.6 0.12 178)' },
  { label: 'Line Integrals', pct: 30, color: 'oklch(0.68 0.19 82)' },
  { label: 'Multiple Integrals', pct: 20, color: 'oklch(0.7 0.1 250)' },
  { label: 'Other', pct: 10, color: 'oklch(0.85 0.015 95)' },
];

export function ExamPieDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(EXAM_SEGMENTS.length + 3, 700, reduced);
  const shown = Math.min(i, EXAM_SEGMENTS.length);

  let acc = 0;
  const arcs = EXAM_SEGMENTS.map((s, idx) => {
    const rot = acc * 3.6; // each 1% = 3.6deg
    acc += s.pct;
    return { ...s, rot, visible: idx < shown };
  });

  return (
    <Screen title="Exam Topic Prediction" icon="ri-pie-chart-2-fill">
      <div className="flex items-center gap-3 min-h-[92px]">
        <svg viewBox="0 0 60 60" className="w-[70px] h-[70px] flex-shrink-0">
          {arcs.map((a, idx) => (
            <circle
              key={idx}
              cx="30"
              cy="30"
              r="15"
              fill="none"
              stroke={a.color}
              strokeWidth="15"
              pathLength={100}
              strokeDasharray={`${a.pct} ${100 - a.pct}`}
              strokeDashoffset={a.visible ? 0 : a.pct}
              style={{
                transform: `rotate(${a.rot - 90}deg)`,
                transformOrigin: '30px 30px',
                transition: 'stroke-dashoffset .6s ease',
              }}
            />
          ))}
          <circle cx="30" cy="30" r="7.5" fill="oklch(var(--background-100))" />
        </svg>
        <div className="space-y-1 flex-1 min-w-0">
          {arcs.map((a, idx) => (
            <div
              key={idx}
              className="flex items-center gap-1.5 text-[9px] transition-opacity duration-500"
              style={{ opacity: a.visible ? 1 : 0.2 }}
            >
              <span className="w-2 h-2 rounded-sm flex-shrink-0" style={{ background: a.color }} />
              <span className="text-foreground-600 truncate">{a.label}</span>
              <span className="ml-auto font-semibold text-foreground-800">{a.pct}%</span>
            </div>
          ))}
        </div>
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 12. Mock exam                                                        */
/* ================================================================== */

const QUIZ_OPTIONS = ['Newton–Leibniz formula', 'Green’s Theorem', 'Stokes’ theorem', 'Gauss’s theorem'];
const QUIZ_ANSWER = 1;

export function QuizDemo() {
  const reduced = usePrefersReducedMotion();
  // Scan the 4 options, stop on the correct one, then hold
  const total = QUIZ_OPTIONS.length + 4;
  const i = useCycle(total, 500, reduced);
  const scanning = i < QUIZ_OPTIONS.length;
  const cursor = scanning ? i : QUIZ_ANSWER;
  const settled = reduced || i >= QUIZ_OPTIONS.length;

  return (
    <Screen title="Mock Exam · Question 2" icon="ri-file-list-3-fill">
      <div className="text-[10px] text-foreground-700 mb-1.5 leading-snug">
        Which formula is commonly used to convert a line integral over a closed planar region into a double integral?
      </div>
      <div className="space-y-1">
        {QUIZ_OPTIONS.map((opt, idx) => {
          const isAnswer = idx === QUIZ_ANSWER;
          const active = idx === cursor;
          const correct = settled && isAnswer;
          return (
            <div
              key={idx}
              className="flex items-center gap-1.5 px-1.5 py-1 rounded-md border text-[10px] transition-all duration-200"
              style={{
                borderColor: correct
                  ? 'oklch(0.7 0.15 150)'
                  : active
                  ? 'oklch(var(--accent-400))'
                  : 'oklch(var(--background-200))',
                background: correct
                  ? 'rgba(187,247,208,.5)'
                  : active
                  ? 'oklch(var(--accent-100))'
                  : 'transparent',
              }}
            >
              <span
                className="w-3.5 h-3.5 rounded-full border flex items-center justify-center text-[8px] font-bold flex-shrink-0"
                style={{
                  borderColor: correct ? 'oklch(0.6 0.15 150)' : 'oklch(var(--background-300))',
                  background: correct ? 'oklch(0.6 0.15 150)' : 'transparent',
                  color: correct ? 'white' : 'oklch(var(--foreground-400))',
                }}
              >
                {correct ? '✓' : String.fromCharCode(65 + idx)}
              </span>
              <span className={correct ? 'text-emerald-700 font-medium' : 'text-foreground-600'}>
                {opt}
              </span>
            </div>
          );
        })}
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 13. Tag management                                                   */
/* ================================================================== */

const TAGS = [
  { name: 'Advanced Calculus', color: 'oklch(0.6 0.12 178)' },
  { name: 'Final Exam Key', color: 'oklch(0.68 0.19 82)' },
  { name: 'Common Mistakes', color: 'oklch(0.62 0.2 25)' },
  { name: 'To Review', color: 'oklch(0.62 0.15 280)' },
];

export function TagDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(TAGS.length + 3, 750, reduced);
  const shown = Math.min(i, TAGS.length);
  return (
    <Screen title="Tag Management" icon="ri-price-tag-3-fill">
      <div className="min-h-[86px]">
        <div className="text-[9px] text-foreground-400 mb-1.5">Tag this session</div>
        <div className="flex flex-wrap gap-1.5">
          {TAGS.slice(0, shown).map((t, idx) => (
            <span
              key={idx}
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium"
              style={{
                background: `color-mix(in oklch, ${t.color} 18%, transparent)`,
                color: t.color,
              }}
            >
              <span className="w-1.5 h-1.5 rounded-full" style={{ background: t.color }} />
              {t.name}
            </span>
          ))}
          {shown < TAGS.length && (
            <span className="inline-flex items-center gap-0.5 px-2 py-0.5 rounded-full text-[10px] border border-dashed border-background-300 text-foreground-400">
              <i className="ri-add-line" />Add
            </span>
          )}
        </div>
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 14. Reference material (tick subjects as AI context)               */
/* ================================================================== */

export function ReferenceDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(2, 2000, reduced);
  const checked = reduced || i >= 1;
  return (
    <Screen title="Reference Materials · Advanced Mathematics" icon="ri-booklet-fill">
      <div className="space-y-1.5 min-h-[70px]">
        {['Advanced-Mathematics-Syllabus.pdf', 'Tongji 7th Edition · Chapter 11'].map((f, idx) => (
          <div
            key={idx}
            className="flex items-center gap-1.5 px-1.5 py-1 rounded-md bg-background-50 border border-background-200"
          >
            <i className="ri-file-pdf-2-line text-red-400 text-xs" />
            <span className="text-[10px] text-foreground-600 truncate">{f}</span>
            {idx === 0 && (
              <span
                className="ml-auto w-3.5 h-3.5 rounded border flex items-center justify-center text-[8px] transition-all duration-300 flex-shrink-0"
                style={{
                  borderColor: checked ? 'oklch(var(--accent-500))' : 'oklch(var(--background-300))',
                  background: checked ? 'oklch(var(--accent-500))' : 'transparent',
                  color: 'white',
                }}
              >
                {checked ? '✓' : ''}
              </span>
            )}
          </div>
        ))}
      </div>
      <div
        className="mt-1.5 flex items-center gap-1 text-[9px] transition-colors duration-300"
        style={{ color: checked ? 'oklch(var(--accent-600))' : 'oklch(var(--foreground-300))' }}
      >
        <i className="ri-link" />
        {checked ? 'Now used as AI-correction context for more accurate recognition' : 'Check a subject to use it as context'}
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 15. Share course (generate a read-only link)                       */
/* ================================================================== */

export function ShareDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(3, 1500, reduced); // 0 button 1 generating 2 link
  const stage = reduced ? 2 : i;
  return (
    <Screen title="Share Session" icon="ri-share-forward-fill">
      <div className="min-h-[74px] flex flex-col justify-center gap-2">
        {stage === 0 ? (
          <button className="mx-auto inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-accent-500 text-background-50 text-[10px] font-semibold">
            <i className="ri-link" />Generate Share Link
          </button>
        ) : (
          <div className="relative overflow-hidden rounded-lg border border-background-200 bg-background-50 px-2 py-1.5 flex items-center gap-1.5">
            <i className="ri-link text-accent-500 text-xs flex-shrink-0" />
            <span className="text-[10px] text-foreground-600 truncate font-mono">
              {stage === 1 ? 'Generating...' : 'classsync.app/s/9fx2a1'}
            </span>
            <span
              className={`ml-auto text-[9px] font-semibold flex-shrink-0 ${
                stage === 2 ? 'text-accent-600' : 'text-foreground-300'
              }`}
            >
              {stage === 2 ? 'Copy' : ''}
            </span>
            {stage === 1 && !reduced && (
              <span
                className="hd-anim absolute inset-y-0 w-1/3 bg-gradient-to-r from-transparent via-accent-200/60 to-transparent"
                style={{ animation: 'hd-shimmer 1.2s linear infinite' }}
              />
            )}
          </div>
        )}
        <div className="flex items-center gap-1 text-[9px] text-foreground-400">
          <i className="ri-eye-line" />Others can view it read-only without signing in · revoke anytime
        </div>
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 16. Course history (search + results)                              */
/* ================================================================== */

const HISTORY_ROWS = [
  { d: '05-12', t: 'Green’s Theorem and Its Applications' },
  { d: '05-10', t: 'Fundamentals of Line Integrals' },
];

export function HistoryDemo() {
  const reduced = usePrefersReducedMotion();
  const query = 'Green';
  const i = useCycle(query.length + 5, 450, reduced);
  const typed = reduced ? query : query.slice(0, Math.min(i, query.length));
  const doneTyping = i >= query.length;
  const rowsShown = doneTyping ? (typed.includes('Green') ? 1 : HISTORY_ROWS.length) : 0;

  return (
    <Screen title="Past Sessions" icon="ri-history-fill">
      <div className="flex items-center gap-1.5 rounded-lg border border-background-200 bg-background-50 px-2 py-1 mb-2">
        <i className="ri-search-line text-foreground-400 text-xs" />
        <span className="text-[10px] text-foreground-700">
          {typed}
          {!reduced && !doneTyping && (
            <span
              className="hd-anim inline-block w-[2px] h-[9px] bg-accent-500 ml-px align-middle"
              style={{ animation: 'hd-caret .8s step-end infinite' }}
            />
          )}
        </span>
      </div>
      <div className="space-y-1 min-h-[52px]">
        {HISTORY_ROWS.slice(0, rowsShown).map((r, idx) => (
          <div
            key={idx}
            className="flex items-center gap-2 px-1.5 py-1 rounded-md hover:bg-background-100 border border-background-200 bg-background-50"
          >
            <span className="text-[9px] font-mono text-foreground-400">{r.d}</span>
            <span className="text-[10px] text-foreground-700 truncate">{r.t}</span>
            <span className="ml-auto flex items-center gap-1 text-[9px] text-foreground-300">
              <i className="ri-file-word-2-line" />
              <i className="ri-file-pdf-2-line" />
            </span>
          </div>
        ))}
      </div>
    </Screen>
  );
}

/* ================================================================== */
/* 17. AI processing defaults / recording settings (toggle panel)     */
/* ================================================================== */

const TOGGLES = ['Real-Time Correction', 'Smart Segmentation', 'English Translation', 'Auto-Summary on End'];

export function ToggleDemo() {
  const reduced = usePrefersReducedMotion();
  const i = useCycle(TOGGLES.length + 3, 650, reduced);
  const onCount = Math.min(i, TOGGLES.length);
  return (
    <Screen title="AI Processing Defaults" icon="ri-sparkling-fill">
      <div className="space-y-1.5 min-h-[92px]">
        {TOGGLES.map((label, idx) => {
          const on = reduced || idx < onCount;
          return (
            <div key={idx} className="flex items-center gap-2">
              <span className="text-[10px] text-foreground-600">{label}</span>
              <span
                className="ml-auto relative w-7 h-4 rounded-full transition-colors duration-300 flex-shrink-0"
                style={{ background: on ? 'oklch(var(--accent-500))' : 'oklch(var(--background-300))' }}
              >
                <span
                  className="absolute top-0.5 w-3 h-3 rounded-full bg-white transition-all duration-300"
                  style={{ left: on ? '14px' : '2px' }}
                />
              </span>
            </div>
          );
        })}
      </div>
    </Screen>
  );
}

/* ------------------------------------------------------------------ */
/* Demo component registry: mapped by key                              */
/* ------------------------------------------------------------------ */

export const DEMOS: Record<string, React.ComponentType> = {
  record: RecordDemo,
  speaker: SpeakerDemo,
  mark: MarkDemo,
  photo: PhotoDemo,
  correction: CorrectionDemo,
  segment: SegmentDemo,
  translate: TranslateDemo,
  summary: SummaryDemo,
  flashcard: FlashcardDemo,
  courseSummary: CourseSummaryDemo,
  examPie: ExamPieDemo,
  quiz: QuizDemo,
  tag: TagDemo,
  reference: ReferenceDemo,
  share: ShareDemo,
  history: HistoryDemo,
  toggle: ToggleDemo,
};

export type DemoKey = keyof typeof DEMOS;
