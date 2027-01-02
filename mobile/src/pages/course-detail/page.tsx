import { useState, useEffect, useMemo, useCallback, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useSessions } from '@/hooks/useRecords';
import { apiFetch, getServerUrl, getToken } from '@/lib/api';
import BackButton from '@/components/feature/BackButton';

// ── Types (aligned with backend /api/course/* responses) ──
interface CourseSummary {
  summary: string;
  key_points: string[];
  chapters: { title: string; points: string[] }[];
  sessions?: number;
  at?: string;
  no_transcript?: boolean;
  ai_only?: boolean;
}
interface ExamRef {
  sid: string;
  ts: string;
  start: number;
  text: string;
}
interface ExamPoint {
  name: string;
  probability: number;
  reason: string;
  detail: string;
  refs?: ExamRef[];
}
interface CourseExam {
  points: ExamPoint[];
  sessions?: number;
  at?: string;
  no_transcript?: boolean;
  ai_only?: boolean;
}
interface MockQuestion {
  type: string;
  question: string;
  answer: string;
  point?: string;
}
interface CourseMock {
  questions: MockQuestion[];
  sessions?: number;
  at?: string;
  no_transcript?: boolean;
  ai_only?: boolean;
}

type TabId = 'summary' | 'audio' | 'exam' | 'mock';
const TABS: { id: TabId; label: string; icon: string }[] = [
  { id: 'summary', label: 'Course summary', icon: 'ri-magic-line' },
  { id: 'audio', label: 'Recordings', icon: 'ri-mic-line' },
  { id: 'exam', label: 'Exam Topic Prediction', icon: 'ri-pie-chart-2-line' },
  { id: 'mock', label: 'Mock Exam', icon: 'ri-file-list-3-line' },
];
const PIE = ['#f87171', '#60a5fa', '#a78bfa', '#34d399', '#fbbf24', '#fb7185', '#22d3ee', '#a3e635'];

const baseName = (t: string) =>
  (t || '').replace(/\s*(?:Lecture|Class|Session|Week)\s*\d+\s*$/i, '').replace(/\s*\(\s*\d+\s*\)\s*$/, '').trim();

// Backend /api/audio/{sid} returns the raw audio.wav directly; cross-origin <audio> can only use a token query param.
const audioUrl = (sid: string) =>
  `${getServerUrl()}/api/audio/${encodeURIComponent(sid)}?token=${encodeURIComponent(getToken())}`;
const audioDownloadUrl = (sid: string, filename: string) =>
  `${audioUrl(sid)}&download=${encodeURIComponent(filename)}`;

// Relevance between an exam-point name and a summary section: count of shared keywords
function overlapScore(a: string, b: string): number {
  const tok = (s: string) => new Set((s || '').toLowerCase().match(/[a-z0-9]{2,}/g) || []);
  const sa = tok(a);
  let n = 0;
  for (const w of tok(b)) if (sa.has(w)) n++;
  return n;
}

/* ---- SVG pie chart (slices labeled with exam-point name + percentage) ---- */
function Pie({ values, labels, selected, onSelect }: { values: number[]; labels: string[]; selected: number; onSelect: (i: number) => void }) {
  const total = values.reduce((s, v) => s + Math.max(0, v), 0) || 1;
  const cx = 100, cy = 100, r = 92;
  let acc = 0;
  const arcs = values.map((v, i) => {
    const frac = Math.max(0, v) / total;
    const start = (acc / total) * 2 * Math.PI;
    const mid = ((acc + Math.max(0, v) / 2) / total) * 2 * Math.PI;
    acc += Math.max(0, v);
    const end = (acc / total) * 2 * Math.PI;
    const large = end - start > Math.PI ? 1 : 0;
    const x1 = cx + r * Math.sin(start), y1 = cy - r * Math.cos(start);
    const x2 = cx + r * Math.sin(end), y2 = cy - r * Math.cos(end);
    const d = values.length === 1
      ? `M${cx - r},${cy} a${r},${r} 0 1,0 ${2 * r},0 a${r},${r} 0 1,0 ${-2 * r},0`
      : `M${cx},${cy} L${x1.toFixed(2)},${y1.toFixed(2)} A${r},${r} 0 ${large} 1 ${x2.toFixed(2)},${y2.toFixed(2)} Z`;
    const lr = values.length === 1 ? 0 : r * 0.62;
    const lx = cx + lr * Math.sin(mid), ly = cy - lr * Math.cos(mid);
    const name = labels[i] || '';
    const short = name.length > 5 ? name.slice(0, 5) + '…' : name;
    return { d, i, frac, lx, ly, short, pct: Math.round(frac * 100) };
  });
  return (
    <svg viewBox="0 0 200 200" className="w-52 h-52">
      {arcs.map((a) => (
        <path
          key={a.i}
          d={a.d}
          fill={PIE[a.i % PIE.length]}
          stroke="#fff"
          strokeWidth={selected === a.i ? 3 : 1}
          className={`cursor-pointer transition-opacity ${selected === a.i ? 'opacity-100' : 'opacity-80'}`}
          onClick={() => onSelect(a.i)}
        />
      ))}
      {arcs.filter((a) => a.frac >= 0.07).map((a) => (
        <text key={'t' + a.i} textAnchor="middle" fill="#fff" className="pointer-events-none select-none" style={{ fontWeight: 600 }}>
          <tspan x={a.lx} y={a.ly} fontSize="7.5">{a.short}</tspan>
          <tspan x={a.lx} y={a.ly + 9} fontSize="9">{a.pct}%</tspan>
        </text>
      ))}
    </svg>
  );
}

export default function CourseDetailPage() {
  const [sp] = useSearchParams();
  const name = sp.get('name') || '';
  const navigate = useNavigate();
  const { sessions } = useSessions();
  const [tab, setTab] = useState<TabId>('summary');
  const [summaryLanguage, setSummaryLanguage] = useState('en');
  const [summary, setSummary] = useState<CourseSummary | null>(null);
  const [exam, setExam] = useState<CourseExam | null>(null);
  const [mock, setMock] = useState<CourseMock | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');
  const [sel, setSel] = useState(0);
  const [jumpTarget, setJumpTarget] = useState('');
  const [highlightCh, setHighlightCh] = useState<number | null>(null);
  const audioRef = useRef<HTMLAudioElement>(null);
  const handledJumpRef = useRef('');
  const [playingKey, setPlayingKey] = useState('');

  const playRef = useCallback((sid: string, start: number, key: string) => {
    const a = audioRef.current;
    if (!a) return;
    if (a.getAttribute('data-sid') !== sid) {
      a.setAttribute('data-sid', sid);
      a.src = audioUrl(sid);
      a.load();
    }
    const go = () => { try { a.currentTime = start; } catch { /* ignore */ } void a.play().catch(() => undefined); };
    if (a.readyState >= 1) go();
    else a.addEventListener('loadedmetadata', go, { once: true });
    setPlayingKey(key);
  }, []);

  const courseSessions = useMemo(
    () => sessions.filter((s) => baseName(s.title) === name),
    [sessions, name]
  );

  const loadTab = useCallback(
    async (t: TabId, opts: { refresh?: boolean; aiOnly?: boolean } = {}) => {
      const { refresh = false, aiOnly = false } = opts;
      setErr('');
      const body = JSON.stringify({ name, refresh, ai_only: aiOnly, lang: t === 'summary' ? summaryLanguage : 'en' });
      try {
        if (t === 'summary' && (summary === null || refresh || aiOnly)) {
          setLoading(true);
          const r = await apiFetch<CourseSummary>('/api/course/summary', { method: 'POST', body });
          setSummary(r);
        } else if (t === 'exam' && (exam === null || refresh || aiOnly)) {
          setLoading(true);
          const r = await apiFetch<CourseExam>('/api/course/exam', { method: 'POST', body });
          setExam(r); setSel(0);
        } else if (t === 'mock' && (mock === null || refresh || aiOnly)) {
          setLoading(true);
          const r = await apiFetch<CourseMock>('/api/course/mock', { method: 'POST', body });
          setMock(r);
        }
      } catch (e) {
        setErr(e instanceof Error ? e.message : String(e));
      } finally {
        setLoading(false);
      }
    },
    [name, summary, exam, mock, summaryLanguage]
  );

  useEffect(() => { void loadTab(tab); /* eslint-disable-next-line */ }, [tab, name]);

  // From exam-point detail, clicking "View relevant summary section": switch to summary tab → load → locate and highlight the most relevant section
  useEffect(() => {
    if (tab !== 'summary' || !jumpTarget) return;
    if (jumpTarget === handledJumpRef.current) return;
    if (!summary || summary.no_transcript) { void loadTab('summary'); return; }
    handledJumpRef.current = jumpTarget;
    const chs = summary.chapters || [];
    let best = -1, bestScore = 1;
    chs.forEach((ch, i) => {
      const s = overlapScore(jumpTarget, ch.title) * 2 + overlapScore(jumpTarget, (ch.points || []).join(''));
      if (s > bestScore) { bestScore = s; best = i; }
    });
    setHighlightCh(best);
    const id = best >= 0 ? `sum-ch-${best}` : 'sum-keypoints';
    setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'center' }), 120);
    const clr = setTimeout(() => setHighlightCh(null), 3500);
    return () => clearTimeout(clr);
  }, [tab, jumpTarget, summary, loadTab]);

  // Placeholder for the "Pure AI one-click generate" option when there is no recording
  const NoTranscriptAI = ({ kind, onGen }: { kind: string; onGen: () => void }) => (
    <div className="flex flex-col items-center justify-center py-14 text-center">
      <div className="w-16 h-16 flex items-center justify-center bg-accent-100 rounded-2xl mb-4">
        <i className="ri-magic-line text-accent-600 text-2xl"></i>
      </div>
      <p className="text-sm text-foreground-600 mb-1">"{name}" has no classroom recordings</p>
      <p className="text-xs text-foreground-400 mb-5 max-w-xs">You can let AI generate initial reference notes based on general syllabus and common {kind}; regenerating after recording lectures will better match instructor content.</p>
      <button onClick={onGen} className="flex items-center gap-1.5 px-5 py-2.5 bg-accent-500 text-background-50 rounded-full text-sm font-semibold hover:bg-accent-600 cursor-pointer">
        <i className="ri-sparkling-line"></i>Generate with Pure AI {kind}
      </button>
    </div>
  );

  const Spinner = (
    <div className="flex flex-col items-center justify-center py-16 gap-3">
      <div className="w-8 h-8 border-2 border-accent-500 border-t-transparent rounded-full animate-spin"></div>
      <p className="text-sm text-foreground-400 text-center px-6">AI is analyzing all recordings for this class… (the first run is slower)</p>
    </div>
  );

  return (
    <div className="min-h-full bg-background-50">
      {/* Top bar */}
      <div className="sticky top-0 z-30 bg-background-50 border-b border-background-200 px-5 pt-4 pb-3">
        <BackButton />
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h1 className="text-base font-bold text-foreground-900 truncate">{name || 'Courses'}</h1>
            <p className="text-xs text-foreground-400 mt-0.5">Total {courseSessions.length} recorded sessions · AI course analytics</p>
          </div>
          {(tab === 'summary' || tab === 'exam' || tab === 'mock') && (
            <button
              onClick={() => void loadTab(tab, { refresh: true })}
              disabled={loading}
              className="flex items-center gap-1.5 px-3 py-1.5 bg-background-100 text-foreground-600 rounded-full text-xs font-medium hover:bg-background-200 cursor-pointer disabled:opacity-50 flex-shrink-0"
            >
              <i className="ri-refresh-line"></i>Regenerate
            </button>
          )}
        </div>

        {/* Tabs (horizontally scrollable) */}
        <div className="flex items-center gap-1 mt-3 overflow-x-auto no-scrollbar -mx-1 px-1">
          {TABS.map((t) => (
            <button
              key={t.id}
              onClick={() => setTab(t.id)}
              className={`flex items-center gap-1.5 px-3.5 py-2 rounded-full text-xs font-semibold transition-all cursor-pointer whitespace-nowrap flex-shrink-0 ${
                tab === t.id ? 'bg-accent-500 text-background-50' : 'bg-background-100 text-foreground-500'
              }`}
            >
              <i className={t.icon}></i>{t.label}
            </button>
          ))}
        </div>
      </div>

      <div className="px-5 py-4">
        {err && (
          <div className="bg-red-50 border border-red-200 rounded-xl p-4 mb-4">
            <p className="text-sm text-red-700"><i className="ri-error-warning-line mr-1"></i>{err}</p>
          </div>
        )}

        {/* ===== Course summary ===== */}
        {tab === 'summary' && (
          <div className="space-y-3 mb-4">
            <label className="block text-sm">
              Summary heading
              <select className="ml-2 border rounded px-2 py-1" value={summaryLanguage}
                onChange={(event) => setSummaryLanguage(event.target.value)}>
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="mr">Marathi</option>
              </select>
            </label>
            <AskCourse key={name} scope={{ name }} />
          </div>
        )}
        {tab === 'summary' && summary?.no_transcript && !loading && (
          <NoTranscriptAI kind="Course summary" onGen={() => void loadTab('summary', { aiOnly: true })} />
        )}
        {tab === 'summary' && (loading && (!summary || summary.no_transcript) ? Spinner : summary && !summary.no_transcript && (
          <div className="space-y-4">
            <div className="bg-background-50 border border-background-200 rounded-2xl p-5">
              <p className="text-sm leading-relaxed text-foreground-700 whitespace-pre-wrap">{summary.summary}</p>
            </div>
            {summary.key_points?.length > 0 && (
              <div id="sum-keypoints" className={`bg-background-50 border rounded-2xl p-5 transition-all ${highlightCh === -1 ? 'border-accent-400 ring-2 ring-accent-200' : 'border-background-200'}`}>
                <h3 className="text-sm font-semibold text-foreground-800 mb-3">Core knowledge points</h3>
                <div className="space-y-2">
                  {summary.key_points.map((p, i) => (
                    <div key={i} className="flex items-start gap-3 p-3 bg-background-100 rounded-xl">
                      <span className="w-6 h-6 flex items-center justify-center flex-shrink-0 bg-accent-500 text-background-50 rounded-full text-xs font-bold">{i + 1}</span>
                      <p className="text-sm text-foreground-700 pt-0.5">{p}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
            {summary.chapters?.map((ch, i) => (
              <div key={i} id={`sum-ch-${i}`} className={`bg-background-50 border rounded-2xl p-5 transition-all ${highlightCh === i ? 'border-accent-400 ring-2 ring-accent-200' : 'border-background-200'}`}>
                <h3 className="text-sm font-semibold text-accent-700 mb-2">{ch.title}</h3>
                <ul className="space-y-1.5">
                  {ch.points?.map((pt, j) => (
                    <li key={j} className="flex items-start gap-2 text-sm text-foreground-600">
                      <span className="w-1.5 h-1.5 rounded-full bg-accent-400 mt-2 flex-shrink-0"></span>{pt}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        ))}

        {/* ===== Recordings ===== */}
        {tab === 'audio' && (
          courseSessions.length === 0 ? (
            <p className="text-sm text-foreground-400 py-14 text-center">No recordings found for this course.</p>
          ) : (
            <div className="space-y-3">
              {courseSessions.map((s) => (
                <div key={s.sid} className="p-4 bg-background-50 border border-background-100 rounded-2xl">
                  <div className="flex items-center gap-3 mb-2.5">
                    <div className="w-8 h-8 flex items-center justify-center bg-primary-100 rounded-lg flex-shrink-0">
                      <i className="ri-file-music-line text-primary-600 text-sm"></i>
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-semibold text-foreground-800 truncate">{s.title}</p>
                      <p className="text-xs text-foreground-400 mt-0.5">{s.date}{s.duration ? ` · ${s.duration}` : ''}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2 mb-2.5">
                    <button onClick={() => navigate(`/session/${encodeURIComponent(s.sid)}`)} className="px-3 py-1.5 bg-background-100 text-foreground-600 rounded-full text-xs font-medium hover:bg-background-200 cursor-pointer whitespace-nowrap flex-shrink-0">
                      <i className="ri-file-text-line mr-1"></i>View transcript
                    </button>
                    <a href={audioDownloadUrl(s.sid, `${(s.title || 'Record').replace(/[\\/:*?"<>|]/g, '_')}.wav`)} className="px-3 py-1.5 bg-primary-100 text-primary-700 rounded-full text-xs font-medium hover:bg-primary-200 cursor-pointer whitespace-nowrap flex-shrink-0">
                      <i className="ri-download-2-line mr-1"></i>Export
                    </a>
                  </div>
                  <audio controls preload="none" src={audioUrl(s.sid)} className="w-full h-9">Your browser does not support audio playback.</audio>
                </div>
              ))}
            </div>
          )
        )}

        {/* ===== Exam-point prediction (pie chart) ===== */}
        {tab === 'exam' && exam?.no_transcript && !loading && (
          <NoTranscriptAI kind="Exam topics" onGen={() => void loadTab('exam', { aiOnly: true })} />
        )}
        {tab === 'exam' && (loading && (!exam || exam.no_transcript) ? Spinner : exam && !exam.no_transcript && exam.points?.length > 0 && (
          <div className="space-y-4">
            <div className="bg-background-50 border border-background-200 rounded-2xl p-5 flex flex-col items-center">
              <Pie values={exam.points.map((p) => p.probability)} labels={exam.points.map((p) => p.name)} selected={sel} onSelect={setSel} />
              <div className="mt-4 w-full space-y-1.5">
                {exam.points.map((p, i) => (
                  <button key={i} onClick={() => setSel(i)} className={`w-full flex items-center gap-2 px-2 py-1.5 rounded-lg text-left cursor-pointer ${sel === i ? 'bg-background-100' : ''}`}>
                    <span className="w-3 h-3 rounded-sm flex-shrink-0" style={{ background: PIE[i % PIE.length] }}></span>
                    <span className="text-xs text-foreground-700 flex-1 truncate">{p.name}</span>
                    <span className="text-xs font-bold text-foreground-800">{p.probability}%</span>
                  </button>
                ))}
              </div>
            </div>
            <div className="bg-background-50 border border-background-200 rounded-2xl p-5">
              {exam.points[sel] && (
                <>
                  <div className="flex items-center gap-2 mb-3">
                    <span className="w-3.5 h-3.5 rounded-sm flex-shrink-0" style={{ background: PIE[sel % PIE.length] }}></span>
                    <h3 className="text-base font-bold text-foreground-900 flex-1 min-w-0 truncate">{exam.points[sel].name}</h3>
                    <span className="px-2 py-0.5 bg-accent-100 text-accent-700 rounded-full text-xs font-bold flex-shrink-0">{exam.points[sel].probability}% likely to be tested</span>
                  </div>
                  <p className="text-xs text-foreground-500 mb-3 leading-relaxed"><i className="ri-lightbulb-line mr-1 text-amber-500"></i>{exam.points[sel].reason}</p>
                  <div className="border-t border-background-100 pt-3">
                    <p className="text-sm text-foreground-700 leading-relaxed whitespace-pre-wrap">{exam.points[sel].detail}</p>
                  </div>
                  <button
                    onClick={() => { setJumpTarget(exam.points[sel].name); setTab('summary'); }}
                    className="mt-4 flex items-center gap-1.5 px-3 py-1.5 bg-accent-100 text-accent-700 rounded-full text-xs font-medium hover:bg-accent-200 cursor-pointer"
                  >
                    <i className="ri-links-line"></i>View the related section in the course summary
                  </button>

                  {exam.points[sel].refs && exam.points[sel].refs!.length > 0 && (
                    <div className="mt-4 border-t border-background-100 pt-3">
                      <p className="text-xs font-semibold text-foreground-500 mb-2"><i className="ri-mic-line mr-1"></i>Instructor lecture segments covering this exam topic (Click to listen)</p>
                      <div className="space-y-1.5">
                        {exam.points[sel].refs!.map((r, i) => {
                          const key = `${sel}-${i}`;
                          return (
                            <button
                              key={i}
                              onClick={() => playRef(r.sid, r.start, key)}
                              className={`w-full flex items-start gap-2 text-left px-2.5 py-2 rounded-lg cursor-pointer transition-colors ${playingKey === key ? 'bg-primary-50 border border-primary-200' : 'bg-background-100 border border-transparent'}`}
                            >
                              <i className="ri-play-circle-line text-primary-500 mt-0.5 flex-shrink-0"></i>
                              <span className="text-xs font-mono text-foreground-400 flex-shrink-0">{r.ts}</span>
                              <span className="text-xs text-foreground-700 flex-1 leading-relaxed">{r.text}</span>
                            </button>
                          );
                        })}
                      </div>
                      <audio ref={audioRef} controls className="w-full h-9 mt-2" />
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        ))}

        {/* ===== Mock exam ===== */}
        {tab === 'mock' && mock?.no_transcript && !loading && (
          <NoTranscriptAI kind="Mock Exam" onGen={() => void loadTab('mock', { aiOnly: true })} />
        )}
        {tab === 'mock' && (loading && (!mock || mock.no_transcript) ? Spinner : mock && !mock.no_transcript && mock.questions?.length > 0 && (
          <div className="bg-background-50 border border-background-200 rounded-2xl p-5 space-y-5">
            <div className="flex items-center gap-2 pb-3 border-b border-background-100">
              <i className="ri-file-list-3-line text-accent-600"></i>
              <h3 className="text-sm font-semibold text-foreground-800 flex-1 min-w-0 truncate">"{name}" Mock Exam</h3>
              <span className="text-xs text-foreground-400 flex-shrink-0">Total {mock.questions.length} questions</span>
            </div>
            {mock.questions.map((q, i) => (
              <div key={i} className="space-y-1.5">
                <div className="flex items-start gap-2">
                  <span className="text-xs font-bold text-accent-600 mt-0.5 flex-shrink-0">{i + 1}.</span>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm text-foreground-800">
                      <span className="text-[11px] text-foreground-400 mr-1.5">[{q.type}]</span>{q.question}
                    </p>
                    <details className="mt-1.5">
                      <summary className="text-xs text-accent-600 cursor-pointer hover:text-accent-700 select-none">Show Answer</summary>
                      <p className="text-xs text-foreground-600 mt-1 p-2.5 bg-background-100 rounded-lg leading-relaxed whitespace-pre-wrap">{q.answer}</p>
                    </details>
                  </div>
                </div>
              </div>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

interface CourseCitation {
  source_type: string;
  sid?: string;
  label?: string;
  paragraph?: number;
  line_id: number;
  ts?: string;
  text: string;
}

function AskCourse({ scope }: { scope: { name?: string; tag?: string } }) {
  const [files, setFiles] = useState<{ id: string; name: string; ext: string }[]>([]);
  const [fileIds, setFileIds] = useState<string[]>([]);
  const [question, setQuestion] = useState('');
  const [result, setResult] = useState<{ answer: string; cites: CourseCitation[] }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function loadFiles() {
    try {
      const library = await apiFetch<{ files: typeof files }>('/api/class/files');
      setFiles(library.files.filter((file) => /^(?:\.pdf|\.docx|\.pptx|\.txt|\.md)$/.test(file.ext)));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function ask() {
    setBusy(true);
    setError('');
    setResult(undefined);
    try {
      setResult(await apiFetch<NonNullable<typeof result>>('/api/ask', {
        method: 'POST', body: JSON.stringify({ ...scope, question: question.trim(), file_ids: fileIds }),
      }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="border border-background-200 rounded-xl p-3 text-sm">
      <summary className="cursor-pointer font-semibold">Ask about this course</summary>
      <form className="space-y-3 mt-3" onSubmit={(event) => { event.preventDefault(); void ask(); }}>
        <label className="block">Question
          <input className="block w-full border rounded p-2" value={question} maxLength={500}
            onChange={(event) => setQuestion(event.target.value)} />
        </label>
        <button type="button" className="underline" onClick={() => void loadFiles()}>Choose reference files</button>
        {!!files.length && (
          <fieldset className="space-y-1 max-h-32 overflow-auto">
            <legend>Attach up to four files</legend>
            {files.map((file) => (
              <label key={file.id} className="block">
                <input className="mr-2" type="checkbox" checked={fileIds.includes(file.id)}
                  disabled={fileIds.length === 4 && !fileIds.includes(file.id)}
                  onChange={(event) => setFileIds(event.target.checked
                    ? [...fileIds, file.id] : fileIds.filter((id) => id !== file.id))} />
                {file.name}
              </label>
            ))}
          </fieldset>
        )}
        <button className="bg-accent-500 text-white rounded px-3 py-1 disabled:opacity-50"
          disabled={busy || !question.trim()}>{busy ? 'Searching…' : 'Ask'}</button>
      </form>
      {error && <p role="alert" className="mt-2 text-red-600">{error}</p>}
      {result && <div className="mt-3 space-y-2" aria-live="polite">
        {result.cites.length ? result.cites.map((cite) => (
          <blockquote key={`${cite.sid ?? cite.label}-${cite.line_id}-${cite.text}`} className="whitespace-pre-wrap">
            <span className="font-semibold block">
              {cite.label || cite.sid || 'Lecture'} {cite.ts || (cite.paragraph ? `· Paragraph ${cite.paragraph}` : '')}
            </span>
            {cite.text}
          </blockquote>
        )) : <p>{result.answer}</p>}
      </div>}
    </details>
  );
}
