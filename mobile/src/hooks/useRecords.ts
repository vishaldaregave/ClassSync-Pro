import { useState, useCallback, useEffect } from 'react';
import { apiFetch } from '@/lib/api';

// The fields returned by the backend don't exactly match this app's types, so adapt them here.
function fmtDuration(sec?: number): string {
  const s = Math.floor(sec || 0);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  return s % 60 ? `${m}mins${s % 60}s` : `${m}minutes`;
}
function titleOf(sid: string, title?: string): string {
  return (title && title.trim()) || sid.replace(/^\d{4}-\d{2}-\d{2}_\d{4}_?/, '') || sid;
}
// Each backend /api/sessions entry: { id, title, duration_s, owner, lines, summary?, key_points?, ... }
function adaptSession(s: Record<string, unknown>): SessionRecord {
  const sid = (s.id ?? s.sid) as string;
  return {
    sid,
    title: titleOf(sid, s.title as string | undefined),
    date: sid.slice(0, 10),
    duration: fmtDuration(s.duration_s as number),
    course_id: s.course_id as string | undefined,
    tags: (s.tags as string[]) || [],
    summary: s.summary as string | undefined,
    key_points: s.key_points as string[] | undefined,
  };
}

// ── types ──
export interface SessionRecord {
  sid: string;
  title: string;
  date: string;
  duration: string;
  course_id?: string;
  tags: string[];
  summary?: string;
  key_points?: string[];
}

export interface TranscriptionLine {
  line_id: number;
  ts: string;
  start: number;
  end: number;
  speaker: string;
  text: string;
  kind?: 'key' | 'define' | null;
  highlight_spans?: { start: number; end: number; text: string; reason: string; category?: string; score?: number }[];
  translation?: string;
  translation_status?: 'pending' | 'ready' | 'failed' | 'unavailable' | 'cancelled' | 'not_needed';
  translation_error?: string;
}

export interface SummaryCitation {
  line_id: number;
  ts: string;
  start: number;
  quote: string;
}

export interface SessionDetail {
  sid: string;
  title: string;
  date: string;
  duration: string;
  course_id?: string;
  tags: string[];
  transcription: TranscriptionLine[];
  summary_language?: string;
  summary_citations?: SummaryCitation[];
  summary?: string;
  key_points?: string[];
  corrections?: string[];   // AI-flagged mishearings ("Misheard X Should be Y"), one-click replaceable
  applied?: string[];       // corrections already applied (hidden from the replace list)
  shots?: ShotRecord[];
}

export interface Course {
  id: string;
  name: string;
  color: string;
  session_ids: string[];
  hotwords: string;
  corrections: CorrectionRule[];
}

export interface CorrectionRule {
  from: string;
  to: string;
  enabled: boolean;
}

export interface SearchResult {
  sid: string;
  title: string;
  date: string;
  line_id: number;
  ts: string;
  start: number;
  speaker: string;
  text: string;
  kind: string;
}

export interface SearchResponse {
  results: SearchResult[];
  total: number;
}

export interface StudyResponse {
  generation?: StudyGeneration;
  flashcards: Flashcard[];
  quiz: QuizItem[];
}

export interface StudyGeneration {
  requested: number;
  accepted: number;
  status: 'running' | 'partial' | 'complete' | 'failed' | 'cancelled';
}

export interface Flashcard {
  id?: string;
  topic?: string;
  difficulty?: string;
  front: string;
  back: string;
  ts: string;
  start: number;
}

export interface QuizItem {
  id?: string;
  topic?: string;
  difficulty?: string;
  question: string;
  options: string[];
  answer: number;
  why: string;
  ts: string;
  start: number;
}

export interface AskResponse {
  answer: string;
  cites: Cite[];
  corrections?: CorrectionSuggestion[];
}

export interface Cite {
  line_id: number;
  ts: string;
  start: number;
  text: string;
}

export interface CorrectionSuggestion {
  from: string;
  to: string;
  line_id: number;
}

export interface ShotRecord {
  id: string;
  url: string;
  at: number;
  ts: string;
  note?: string;
}

export interface ShotsResponse {
  shots: ShotRecord[];
}

// ── hooks ──

// List all sessions
export function useSessions() {
  const [sessions, setSessions] = useState<SessionRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await apiFetch<{ sessions: Record<string, unknown>[] }>('/api/sessions');
      setSessions((data.sessions || []).map(adaptSession));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchAll(); }, [fetchAll]);

  return { sessions, loading, error, refresh: fetchAll };
}

// Single session detail (with transcription lines)
export function useSessionDetail(sid: string | null) {
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetch = useCallback(async () => {
    if (!sid) return;
    setLoading(true);
    setError('');
    try {
      const enc = encodeURIComponent(sid);
      // Transcript body
      const t = await apiFetch<{ dir: string; lines: Record<string, unknown>[] }>(`/api/transcript/${enc}`);
      // Summary (may not exist, ignore errors)
      let saved: Pick<SessionDetail, 'summary_language' | 'summary_citations'> = {};
      let summary: string | undefined;
      let key_points: string[] | undefined;
      let corrections: string[] | undefined;
      let applied: string[] | undefined;
      try {
        const s = await apiFetch<{ summary?: string; key_points?: string[]; corrections?: string[]; applied?: string[]; summary_language?: string; summary_citations?: SummaryCitation[] }>(`/api/transcript/${enc}/summary`);
        saved = { summary_language: s.summary_language, summary_citations: s.summary_citations };
        summary = s.summary; key_points = s.key_points; corrections = s.corrections; applied = s.applied;
      } catch { /* no summary was ever saved */ }
      // Whiteboard shots (may not exist)
      let shots: ShotRecord[] | undefined;
      try {
        const sh = await apiFetch<ShotsResponse>(`/api/shots/${enc}`);
        shots = sh.shots;
      } catch { /* ignore */ }
      setDetail({
        sid,
        title: titleOf(sid),
        date: sid.slice(0, 10),
        duration: '',
        tags: [],
        transcription: (t.lines || []).map((l) => ({
          line_id: l.id as number,
          ts: (l.ts as string) || '',
          start: (l.start as number) || 0,
          end: (l.end as number) || 0,
          speaker: (l.speaker as string) || '',
          text: (l.text as string) || '',
          translation: l.translation as string | undefined,
          translation_status: l.translation_status as TranscriptionLine['translation_status'],
          translation_error: l.translation_error as string | undefined,
        })),
        summary, key_points, corrections, applied, shots, ...saved,
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load');
    } finally {
      setLoading(false);
    }
  }, [sid]);

  useEffect(() => { fetch(); }, [fetch]);

  return { detail, loading, error, refresh: fetch };
}

// Search across courses
export function useSearch() {
  const [results, setResults] = useState<SearchResult[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const search = useCallback(async (q: string) => {
    if (!q.trim()) {
      setResults([]);
      setTotal(0);
      return;
    }
    setLoading(true);
    setError('');
    try {
      const data = await apiFetch<SearchResponse>(`/api/search?q=${encodeURIComponent(q)}&limit=50`);
      setResults(data.results || []);
      setTotal(data.total || 0);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Search failed');
    } finally {
      setLoading(false);
    }
  }, []);

  return { results, total, loading, error, search };
}

// Study - flashcards / quiz
export function useStudy() {
  const [data, setData] = useState<StudyResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [progress, setProgress] = useState<StudyGeneration | null>(null);
  const [job, setJob] = useState<string | null>(null);

  const generate = useCallback(async (sid: string, mode: 'flashcards' | 'quiz', cachedOnly = false, signal?: AbortSignal) => {
    setLoading(true);
    setError('');
    const jobId = cachedOnly ? null : Array.from(crypto.getRandomValues(new Uint8Array(16)),
      (value) => value.toString(16).padStart(2, '0')).join('');
    const path = `/api/study/jobs/${jobId}`;
    setJob(jobId);
    setProgress(null);
    let active = true;
    const timer = jobId ? window.setInterval(() => {
      void apiFetch<StudyGeneration>(path).then((status) => { if (active) setProgress(status); }).catch(() => {});
    }, 1500) : undefined;
    try {
      const res = await apiFetch<StudyResponse>('/api/study', {
        method: 'POST',
        signal,
        body: JSON.stringify({ sid, mode, cached_only: cachedOnly, refresh: !cachedOnly, job_id: jobId }),
      });
      if (!signal?.aborted) {
        if (res.generation?.status !== 'cancelled') setData(res);
        setProgress(res.generation ?? null);
      }
    } catch (e) {
      if (!signal?.aborted) setError(e instanceof Error ? e.message : 'Generation failed');
    } finally {
      active = false;
      window.clearInterval(timer);
      setJob(null);
      if (!signal?.aborted) setLoading(false);
    }
  }, []);

  const cancel = useCallback(() => {
    if (job) void apiFetch(`/api/study/jobs/${job}`, { method: 'DELETE' }).catch(() => {});
  }, [job]);
  return { data, loading, error, generate, progress, cancel, clear: () => setData(null) };
}

// Ask (chat with context)
export function useAskStream() {
  const [answer, setAnswer] = useState('');
  const [cites, setCites] = useState<Cite[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const ask = useCallback(async (sid: string, question: string, history: { role: string; content: string }[]) => {
    setLoading(true);
    setError('');
    setAnswer('');
    setCites([]);
    try {
      const res = await apiFetch<AskResponse>('/api/ask', {
        method: 'POST',
        body: JSON.stringify({ sid, question, history }),
      });
      setAnswer(res.answer || '');
      setCites(res.cites || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Question request failed');
    } finally {
      setLoading(false);
    }
  }, []);

  return { answer, cites, loading, error, ask, clear: () => { setAnswer(''); setCites([]); } };
}

// Courses CRUD
export function useCourses() {
  const [courses, setCourses] = useState<Course[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await apiFetch<{ courses: Course[] }>('/api/courses');
      setCourses(data.courses || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load courses');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchAll(); }, [fetchAll]);

  const create = useCallback(async (name: string): Promise<Course | null> => {
    try {
      const c = await apiFetch<Course>('/api/courses', {
        method: 'POST',
        body: JSON.stringify({ name }),
      });
      setCourses((prev) => [...prev, c]);
      return c;
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create course');
      return null;
    }
  }, []);

  const update = useCallback(async (id: string, patch: Partial<Pick<Course, 'name' | 'hotwords' | 'corrections'>>) => {
    try {
      await apiFetch(`/api/courses/${id}`, {
        method: 'PATCH',
        body: JSON.stringify(patch),
      });
      setCourses((prev) => prev.map((c) => (c.id === id ? { ...c, ...patch } : c)));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to update course');
    }
  }, []);

  const remove = useCallback(async (id: string) => {
    try {
      await apiFetch(`/api/courses/${id}`, { method: 'DELETE' });
      setCourses((prev) => prev.filter((c) => c.id !== id));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to delete course');
    }
  }, []);

  return { courses, loading, error, refresh: fetchAll, create, update, remove };
}

// Assign session to course
export async function assignSessionToCourse(sid: string, courseId: string | null) {
  return apiFetch(`/api/sessions/${sid}/course`, {
    method: 'POST',
    body: JSON.stringify({ course_id: courseId }),
  });
}

// Shots
export async function uploadShot(sid: string, at: number, imageBase64: string) {
  return apiFetch<ShotRecord>(`/api/shot/${sid}`, {
    method: 'POST',
    body: JSON.stringify({ at, image: imageBase64 }),
  });
}

export async function fetchShots(sid: string) {
  return apiFetch<ShotsResponse>(`/api/shots/${sid}`);
}

export async function deleteShot(sid: string, shotId: string) {
  return apiFetch(`/api/shot/${sid}/${shotId}`, { method: 'DELETE' });
}
