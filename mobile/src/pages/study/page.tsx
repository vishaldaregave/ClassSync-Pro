import { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useSessions, useStudy, type Flashcard as StudyCard, type QuizItem } from '@/hooks/useRecords';

type Mode = 'flashcards' | 'quiz';

export default function StudyPage() {
  const [params] = useSearchParams();
  const { sessions, loading: sessLoading } = useSessions();
  const { data, loading, error, generate, clear, progress, cancel } = useStudy();

  const [sid, setSid] = useState<string>(params.get('sid') || '');
  const [mode, setMode] = useState<Mode>('flashcards');

  // When there's a session list and none is selected, default to the first one
  useEffect(() => {
    if (!sid && sessions.length > 0) setSid(sessions[0].sid);
  }, [sessions, sid]);

  useEffect(() => {
    if (!sid) return;
    const controller = new AbortController();
    void generate(sid, mode, true, controller.signal);
    return () => controller.abort();
  }, [sid, mode, generate]);

  return (
    <div className="min-h-full bg-background-50">
      {/* Header */}
      <div className="px-5 md:px-8 pt-6 md:pt-8 pb-4">
        <h1 className="text-lg md:text-2xl font-bold text-foreground-900">Study</h1>
        <p className="text-xs md:text-sm text-foreground-400 mt-1">Generate AI flashcards and self-tests based on lecture transcripts</p>
      </div>

      <div className="px-5 md:px-8 pb-24 md:pb-8 max-w-5xl">
        {/* Course picker */}
        <div className="mb-4">
          <label className="text-xs text-foreground-500">Select Lecture Session</label>
          {sessLoading ? (
            <div className="mt-1 h-11 rounded-xl bg-background-100 animate-pulse" />
          ) : sessions.length === 0 ? (
            <p className="mt-1 text-sm text-foreground-400">No sessions available. Please record or import a lecture session first.</p>
          ) : (
            <select
              value={sid}
              disabled={loading}
              onChange={(e) => { setSid(e.target.value); clear(); }}
              className="w-full mt-1 px-3 py-2.5 rounded-xl bg-background-50 border border-background-200 text-sm text-foreground-800 focus:outline-none focus:border-accent-400"
            >
              {sessions.map((s) => (
                <option key={s.sid} value={s.sid}>{s.title} ({s.date})</option>
              ))}
            </select>
          )}
        </div>

        {/* Mode switch */}
        <div className="grid grid-cols-2 gap-3 mb-5">
          <button
            onClick={() => { if (mode !== 'flashcards') { clear(); setMode('flashcards'); } }}
            disabled={!sid || loading}
            className={`flex items-center justify-center gap-2 py-3 rounded-xl text-sm font-medium transition-colors disabled:opacity-50 whitespace-nowrap cursor-pointer ${
              mode === 'flashcards' ? 'bg-accent-500 text-background-50' : 'bg-background-100 text-foreground-600 hover:bg-background-200'
            }`}
          >
            <i className="ri-stack-line"></i>Flashcards
          </button>
          <button
            onClick={() => { if (mode !== 'quiz') { clear(); setMode('quiz'); } }}
            disabled={!sid || loading}
            className={`flex items-center justify-center gap-2 py-3 rounded-xl text-sm font-medium transition-colors disabled:opacity-50 whitespace-nowrap cursor-pointer ${
              mode === 'quiz' ? 'bg-accent-500 text-background-50' : 'bg-background-100 text-foreground-600 hover:bg-background-200'
            }`}
          >
            <i className="ri-question-answer-line"></i>Self-test
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-3 mb-4">
          <button type="button" disabled={!sid || loading} className="text-sm underline disabled:opacity-50"
            onClick={() => void generate(sid, mode)}>{mode === 'flashcards' ? 'Generate flashcards' : 'Generate self-test'}</button>
          {loading && <button type="button" className="text-sm underline" onClick={cancel}>Cancel generation</button>}
          {!!progress?.requested && <span role="status" className="text-xs text-foreground-500">
            {progress.accepted} of {progress.requested} accepted {progress.status === 'partial' ? '(partial result)' : ''}
          </span>}
        </div>

        {/* Loading */}
        {loading && (
          <div className="flex flex-col items-center py-16">
            <i className="ri-loader-4-line animate-spin text-accent-500 text-2xl"></i>
            <p className="text-xs text-foreground-400 mt-2">Preparing study materials…</p>
          </div>
        )}

        {/* Error */}
        {!loading && error && (
          <div className="flex flex-col items-center py-12 text-center">
            <div className="w-12 h-12 flex items-center justify-center bg-red-50 rounded-xl mb-2">
              <i className="ri-error-warning-line text-red-400 text-xl"></i>
            </div>
            <p className="text-sm text-red-500">{error}</p>
          </div>
        )}

        {/* Not-generated notice */}
        {!loading && !error && !data && (
          <div className="flex flex-col items-center py-12 text-center">
            <div className="w-16 h-16 flex items-center justify-center bg-primary-100 rounded-2xl mb-4">
              <i className="ri-brain-line text-primary-600 text-2xl"></i>
            </div>
            <p className="text-sm text-foreground-400 max-w-xs leading-relaxed">
              Select a session and study mode, then choose Generate to create new materials.
            </p>
          </div>
        )}

        {/* Flashcards */}
        {!loading && !error && data && mode === 'flashcards' && (
          <FlashcardDeck cards={data.flashcards} />
        )}

        {/* Self-test questions */}
        {!loading && !error && data && mode === 'quiz' && (
          <QuizList items={data.quiz} />
        )}
      </div>
    </div>
  );
}

function FlashcardDeck({ cards }: { cards: StudyCard[] }) {
  if (!cards || cards.length === 0) {
    return <p className="text-sm text-foreground-400 text-center py-8">This session has not generated flashcards yet.</p>;
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-foreground-400">{cards.length} cards total · Tap to flip</p>
      {cards.map((c, i) => <Flashcard key={c.id ?? i} card={c} />)}
    </div>
  );
}

function Flashcard({ card }: { card: StudyCard }) {
  const [flipped, setFlipped] = useState(false);
  return (
    <button
      onClick={() => setFlipped((v) => !v)}
      className="w-full text-left bg-background-50 rounded-xl p-5 border border-background-200 hover:border-accent-300 transition-colors cursor-pointer"
    >
      <div className="flex items-center gap-1.5 mb-2">
        <i className={`${flipped ? 'ri-lightbulb-flash-line text-accent-500' : 'ri-question-line text-primary-500'}`}></i>
        <span className="text-[11px] text-foreground-400">{flipped ? 'Answer' : 'Question'}</span>
        {card.ts && <span className="text-[11px] text-foreground-300 font-mono ml-auto">{card.ts}</span>}
      </div>
      <p className="text-sm text-foreground-800 leading-relaxed whitespace-pre-wrap">
        {flipped ? card.back : card.front}
      </p>
      {card.topic && <p className="text-xs text-foreground-500 mt-2">{card.topic} · {card.difficulty}</p>}
      {!flipped && <p className="text-[11px] text-foreground-300 mt-2">Tap to reveal answer</p>}
    </button>
  );
}

function QuizList({ items }: { items: QuizItem[] }) {
  if (!items || items.length === 0) {
    return <p className="text-sm text-foreground-400 text-center py-8">This session has not generated a self-test yet.</p>;
  }
  return (
    <div className="space-y-4">
      <p className="text-xs text-foreground-400">{items.length} questions total</p>
      {items.map((q, i) => <QuizItemCard key={q.id ?? i} item={q} index={i} />)}
    </div>
  );
}

function QuizItemCard({ item, index }: { item: QuizItem; index: number }) {
  const [picked, setPicked] = useState<number | null>(null);
  const answered = picked !== null;
  return (
    <div className="bg-background-50 rounded-xl p-5 border border-background-200">
      <p className="text-sm font-medium text-foreground-800 mb-3 leading-relaxed">
        <span className="text-accent-600 mr-1">{index + 1}.</span>{item.question}
      </p>
      <div className="space-y-2">
        {item.options.map((opt, oi) => {
          const isAnswer = oi === item.answer;
          const isPicked = oi === picked;
          let cls = 'border-background-200 bg-background-50 text-foreground-700';
          if (answered && isAnswer) cls = 'border-green-300 bg-green-50 text-green-700';
          else if (answered && isPicked && !isAnswer) cls = 'border-red-300 bg-red-50 text-red-600';
          return (
            <button
              key={oi}
              disabled={answered}
              onClick={() => setPicked(oi)}
              className={`w-full text-left flex items-start gap-2 px-3 py-2.5 rounded-lg border text-sm transition-colors cursor-pointer disabled:cursor-default ${cls}`}
            >
              <span className="font-medium">{String.fromCharCode(65 + oi)}.</span>
              <span className="flex-1">{opt}</span>
              {answered && isAnswer && <i className="ri-check-line text-green-500"></i>}
              {answered && isPicked && !isAnswer && <i className="ri-close-line text-red-400"></i>}
            </button>
          );
        })}
      </div>
      {answered && item.why && (
        <div className="mt-3 flex items-start gap-1.5 px-3 py-2 bg-background-100 rounded-lg">
          <i className="ri-information-line text-accent-500 mt-0.5"></i>
          <p className="text-xs text-foreground-600 leading-relaxed">{item.why}</p>
        </div>
      )}
    </div>
  );
}
