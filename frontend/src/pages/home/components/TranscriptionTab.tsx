import { useEffect, useMemo, useRef, useState } from 'react';
import RecordingControls from '@/pages/home/components/RecordingControls';
import AudioPlayer from '@/components/feature/AudioPlayer';
import type { AudioPlayerHandle } from '@/components/feature/AudioPlayer';
import ShotStrip from '@/components/feature/ShotStrip';
import type { useLiveCaption } from '@/hooks/useLiveCaption';
import type { TranscriptLine } from '@/hooks/useRecords';
import type { Course, Shot } from '@/hooks/useLibrary';
import { audioUrl } from '@/hooks/useLibrary';
import { useT } from '@/lib/i18n';
import ClassFileLibrary, { type ClassFile } from '@/components/feature/ClassFileLibrary';
import DocPanel from '@/components/feature/DocPanel';
import { downloadSubtitle, hasSubtitleTiming, type SubtitleFormat } from '@/lib/exportSubtitle';
import HighlightedCaption from '@/components/feature/HighlightedCaption';

type RecordingStatus = 'idle' | 'recording' | 'paused';

interface TranscriptionTabProps {
  sid: string;
  sessionTitle: string;
  onGenerateSummary: () => void;
  /** End recording: stop + auto-generate the AI summary (implemented at the home layer) */
  onEndRecording?: () => void;
  /** Start recording: clear the previously selected archived session before recording (implemented at the home layer); if not passed, just call live.start */
  onStartRecording?: (o: Parameters<ReturnType<typeof useLiveCaption>['start']>[0]) => void;
  /** Subject tags (syllabus names), checkable in the recording row, used as context for correction */
  subjectTags?: string[];
  /** When arriving via Start Recording: auto-open naming box */
  autoStartNaming?: boolean;
  /** Course name prefilled when arriving from the timetable */
  initialCourseName?: string;
  /** When a saved session is being viewed (not recording), its id -- lets the name box rename that session */
  renameSid?: string;
  onRenameSession?: (title: string) => Promise<void> | void;
  /** Class notes */
  note?: string;
  noteStatus?: '' | 'saving' | 'saved';
  canNote?: boolean;
  onNoteChange?: (text: string) => void;
  isGenerating: boolean;
  /** The connection is held by the page layer: switching tabs unmounts this component, and the connection must not drop with it, or the captions already shown would be lost */
  live: ReturnType<typeof useLiveCaption>;
  historyLines: TranscriptLine[];
  shots: Shot[];
  courses: Course[];
  onEditLine: (lineId: number, text: string) => Promise<void>;
  onRetryTranslation?: (lineId: number) => Promise<{
    status: 'translated' | 'already_target';
    translated_text?: string;
  }>;
  /** Manually mark/unmark a line as a highlight (marked line-by-line in history, persisted) */
  onMarkLine?: (lineId: number, kind: 'key' | 'define' | null) => void;
  /** Post-class one-click supplementary highlighting: DeepSeek marks the definitions/key points the real-time rules missed; resolves to how many were added */
  onAutoHighlight?: () => Promise<{ added: number } | void>;
  /** Rename a speaker after recording (by speaker_id, changing every line from that person) */
  onRenameSpeaker?: (speakerId: number, name: string) => void | Promise<void>;
  onProposeCorrection?: (from: string, to: string) => void;
  onShoot?: (file: File) => Promise<void>;
  onDeleteShot?: (shotId: string) => void;
  onNoteShot?: (shotId: string, note: string) => void;
  canEdit: boolean;
  /** Expose the seek capability to the page; flashcards/search results need it too */
  playerRef: React.RefObject<AudioPlayerHandle | null>;
  /** The line to scroll to and highlight when arriving from a search jump */
  focusLineId?: number | null;
  /** Courseware shown in the page (held by the page so it stays open across tabs) */
  courseware: ClassFile | null;
  onCourseware: (file: ClassFile | null) => void;
}

/** Highlight = yellow, definition = light green, matching the colors written into Word */
// Use a gradient highlight: cover only the lower edge of the text, avoiding the whitespace above PingFang's em box,
// otherwise a solid fill over the whole line box makes the background look "too high" and misaligned with the text. box-decoration-clone makes each wrapped line highlight on its own.
const KIND_STYLE: Record<string, string> = {
  key: 'bg-[linear-gradient(transparent_20%,#fef08a_20%)] box-decoration-clone px-0.5',
  define: 'bg-[linear-gradient(transparent_20%,#bbf7d0_20%)] box-decoration-clone px-0.5',
};

/** Determine whether this edit changed just a single word -- if so, we can suggest adding it to the correction table */
function singleWordDiff(before: string, after: string): [string, string] | null {
  if (!before || !after || before === after) return null;
  let i = 0;
  while (i < before.length && i < after.length && before[i] === after[i]) i++;
  let j = 0;
  while (j < before.length - i && j < after.length - i
         && before[before.length - 1 - j] === after[after.length - 1 - j]) j++;
  const from = before.slice(i, before.length - j);
  const to = after.slice(i, after.length - j);
  if (!from || !to || from.length > 12 || to.length > 12) return null;
  return [from, to];
}

export default function TranscriptionTab({
  sid, sessionTitle, onGenerateSummary, onEndRecording, onStartRecording, autoStartNaming, initialCourseName, renameSid, onRenameSession, isGenerating, live, historyLines, shots, courses, subjectTags,
  note, noteStatus, canNote, onNoteChange,
  onEditLine, onRetryTranslation, onMarkLine, onAutoHighlight, onRenameSpeaker, onProposeCorrection, onShoot, onDeleteShot, onNoteShot, canEdit,
  playerRef, focusLineId, courseware, onCourseware,
}: TranscriptionTabProps) {
  const t = useT();
  const [recordingStatus, setRecordingStatus] = useState<RecordingStatus>('idle');
  const boxRef = useRef<HTMLDivElement>(null);
  const [follow, setFollow] = useState(true);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [draft, setDraft] = useState('');
  const [saveError, setSaveError] = useState('');
  const [curTime, setCurTime] = useState(0);
  const [shotsOnly, setShotsOnly] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  // Courseware shown beside the transcript: slides to follow along with while the class is being recorded.
  const [pickCourseware, setPickCourseware] = useState(false);
  // Caption font size (Word-style zoom), remembered on this device. Applied to the transcript sentences.
  const [fontScale, setFontScale] = useState<number>(() => {
    try { return Math.min(220, Math.max(70, Number(localStorage.getItem('cc_fontscale')) || 100)); } catch { return 100; }
  });
  const bumpFont = (d: number) => setFontScale((v) => {
    const n = Math.min(220, Math.max(70, v + d));
    try { localStorage.setItem('cc_fontscale', String(n)); } catch { /* ignore */ }
    return n;
  });
  const [editSpk, setEditSpk] = useState<number | null>(null);   // id of the speaker being renamed
  const [spkDraft, setSpkDraft] = useState('');
  const [highlighting, setHighlighting] = useState(false);
  const [hlMsg, setHlMsg] = useState('');
  const [captionMode, setCaptionMode] = useState<'bilingual' | 'original' | 'translated'>('bilingual');
  const [retryingTranslations, setRetryingTranslations] = useState<number[]>([]);
  const [retryTranslations, setRetryTranslations] = useState<Record<number, string>>({});
  const [retryTranslationErrors, setRetryTranslationErrors] = useState<Record<number, string>>({});

  const runAutoHighlight = async () => {
    if (!onAutoHighlight || highlighting) return;
    setHighlighting(true);
    setHlMsg('');
    try {
      const r = await onAutoHighlight();
      const n = r && typeof r.added === 'number' ? r.added : 0;
      setHlMsg(n > 0 ? t('annotated_n_additional_highlights', { n }) : t('no_definitions_or_key_points_found_to_annotat'));
    } catch (e) {
      setHlMsg(e instanceof Error ? e.message : t('annotation_failed'));
    } finally {
      setHighlighting(false);
      setTimeout(() => setHlMsg(''), 4000);
    }
  };

  const commitSpeaker = (id: number) => {
    const name = spkDraft.trim();
    if (name) {
      if (live.running) live.rename(id, name);   // While recording: via WS, changed in real time
      else void onRenameSpeaker?.(id, name);     // After recording: via REST, persisted
      // Either way the server stores this person's voiceprint + name in this account's voiceprint library, to recognize them automatically later
    }
    setEditSpk(null);
    setSpkDraft('');
  };

  const isLive = live.lines.length > 0 || live.running;
  const retryTranslation = async (lineId: number) => {
    if (!onRetryTranslation || retryingTranslations.includes(lineId)) return;
    setRetryingTranslations((ids) => [...ids, lineId]);
    setRetryTranslationErrors((errors) => ({ ...errors, [lineId]: '' }));
    try {
      const result = await onRetryTranslation(lineId);
      if (result.status === 'translated' && result.translated_text) {
        setRetryTranslations((translations) => ({ ...translations, [lineId]: result.translated_text! }));
      } else {
        setRetryTranslationErrors((errors) => ({ ...errors, [lineId]: 'This caption is already in the selected language.' }));
      }
    } catch (error) {
      setRetryTranslationErrors((errors) => ({
        ...errors,
        [lineId]: error instanceof Error ? error.message : 'Translation retry failed.',
      }));
    } finally {
      setRetryingTranslations((ids) => ids.filter((id) => id !== lineId));
    }
  };
  const liveMapped: TranscriptLine[] = live.lines.map((l) => ({
    id: l.id, ts: l.ts, speaker: l.speaker, speaker_id: l.speaker_id,
    text: l.text, kind: l.kind, new_para: l.new_para,
    highlight_spans: l.highlight_spans,
    start: l.start, end: l.end, translation: l.translation,
    translation_status: l.translation_status, translation_error: l.translation_error,
  } as TranscriptLine));
  // Continued recording: show the old transcript + what's newly said, joined together (when sid == the session being recorded and history exists);
  // For a fresh session historyLines is empty, so only live remains.
  const lines: TranscriptLine[] = !isLive
    ? historyLines
    : (sid && sid === live.liveSid && historyLines.length
        ? (() => {
            const ids = new Set(liveMapped.map((l) => l.id));
            return [...historyLines.filter((l) => !ids.has(l.id)), ...liveMapped];
          })()
        : liveMapped);

  // Speaker list: during recording from real-time stats; after recording (an editable past session) deduped out of the lines by speaker_id.
  const speakerRows = useMemo(() => {
    if (live.running) {
      return live.status.speakers.map((s) => ({ id: s.id, name: s.name, seconds: s.seconds as number | undefined }));
    }
    if (!canEdit) return [];
    const seen = new Map<number, string>();
    for (const l of lines) {
      if (l.speaker_id != null && !seen.has(l.speaker_id)) seen.set(l.speaker_id, l.speaker || '');
    }
    return Array.from(seen, ([id, name]) => ({ id, name, seconds: undefined as number | undefined }));
  }, [live.running, live.status.speakers, lines, canEdit]);

  const showPlayer = !isLive && !!sid && lines.length > 0;

  /** Which line is currently playing */
  const playingId = useMemo(() => {
    if (!showPlayer || curTime <= 0) return null;
    const hit = lines.find(
      (l) => (l.start ?? 0) <= curTime && curTime < (l.end ?? (l.start ?? 0) + 3)
    );
    return hit?.id ?? null;
  }, [lines, curTime, showPlayer]);

  useEffect(() => {
    if (!follow || !isLive) return;
    boxRef.current?.scrollTo({ top: boxRef.current.scrollHeight });
  }, [live.lines, live.partial, follow, isLive]);

  // Scroll along with playback
  useEffect(() => {
    if (!playingId || isLive) return;
    document.getElementById(`ln-${playingId}`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [playingId, isLive]);

  // Arrived from a search result
  useEffect(() => {
    if (!focusLineId) return;
    const el = document.getElementById(`ln-${focusLineId}`);
    el?.scrollIntoView({ block: 'center', behavior: 'smooth' });
  }, [focusLineId, historyLines]);

  const exportText = () => {
    const text = lines.map((l) => `[${l.ts} ${l.speaker}] ${l.text}`).join('\n');
    const blob = new Blob([text], { type: 'text/plain;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${sessionTitle || 'Transcript'}.txt`;
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const canSubtitle = hasSubtitleTiming(lines);
  const exportSubtitle = (format: SubtitleFormat) => downloadSubtitle(lines, format, sessionTitle || 'Transcript');

  const save = async (id: number, before: string) => {
    setSaveError('');
    try {
      await onEditLine(id, draft);
      const diff = singleWordDiff(before, draft);
      if (diff && onProposeCorrection) onProposeCorrection(diff[0], diff[1]);
      setEditingId(null);
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : String(e));
    }
  };

  /** Insert screenshots into the transcript stream by time: returns which images go before this line */
  const shotsBefore = (l: TranscriptLine, prev: TranscriptLine | undefined) =>
    shots.filter((s) => s.at <= (l.start ?? 0) && s.at > (prev?.start ?? -1));

  return (
    <div className="space-y-5">
      <RecordingControls
        onStatusChange={setRecordingStatus}
        connected={live.connected}
        running={live.running}
        paused={live.paused}
        starting={live.starting}
        devices={live.devices}
        defaultDevice={live.defaultDevice}
        status={live.status}
        error={live.error}
        notice={live.notice}
        sessionTitle={sessionTitle}
        micActive={live.micActive}
        audioStalled={live.audioStalled}
        micLost={live.micLost}
        micMuted={live.micMuted}
        micSilent={live.micSilent}
        localLevel={live.localLevel}
        onReopenMic={live.reopenMic}
        gain={live.gain}
        onGainChange={live.setGain}
        courses={courses}
        subjectTags={subjectTags}
        onShoot={onShoot}
        onStart={onStartRecording ?? ((o) => void live.start({ ...o }))}
        onStop={onEndRecording ?? live.stop}
        onPause={live.setPaused}
        autoStartNaming={autoStartNaming}
        initialCourseName={initialCourseName}
        renameSid={renameSid}
        onRenameSession={onRenameSession}
        onMark={live.mark}
      />

      {recordingStatus === 'recording' && (
        <div className="bg-accent-50 border border-accent-200 rounded-xl p-4 flex items-start gap-3">
          <div className="w-8 h-8 flex items-center justify-center flex-shrink-0 mt-0.5">
            <i className="ri-sound-module-line text-accent-500 text-xl"></i>
          </div>
          <div>
            <p className="text-sm font-medium text-accent-800">{t('transcribing_live')}</p>
            <p className="text-xs text-accent-600 mt-1">
              <span className="bg-yellow-100 px-1 rounded">{t('yellow')}</span>{t('marks_points_the_teacher_stressed')}
              <span className="bg-green-100 px-1 rounded">{t('light_green')}</span>{t('marks_definition_sentences')}
              {t('when_there_s_something_on_the_board_tap_snap_')}
            </p>
          </div>
        </div>
      )}

      {/* Speaker: click the name to rename -- works both during and after recording. Once changed, this person's voiceprint is stored in your own
          voiceprint library, so recording the same person again automatically uses this name. */}
      {speakerRows.length > 0 && (
        <div className="bg-background-50 border border-background-200 rounded-xl px-4 py-3 flex items-center gap-2 flex-wrap">
          <span className="text-xs text-foreground-400 flex items-center gap-1 mr-1">
            <i className="ri-user-voice-line text-accent-500"></i>{t('speakers')}
            <span className="text-foreground-300">{t('tap_a_name_to_change')}</span>
          </span>
          {speakerRows.map((sp) => (
            editSpk === sp.id ? (
              <span key={sp.id} className="inline-flex items-center gap-1">
                <input
                  autoFocus
                  value={spkDraft}
                  onChange={(e) => setSpkDraft(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter') commitSpeaker(sp.id); if (e.key === 'Escape') { setEditSpk(null); setSpkDraft(''); } }}
                  onBlur={() => commitSpeaker(sp.id)}
                  placeholder={t('who_is_this')}
                  className="w-24 text-xs px-2 py-1 rounded-full border border-accent-300 bg-background-100 focus:outline-none focus:border-accent-500"
                />
              </span>
            ) : (
              <button
                key={sp.id}
                onClick={() => { setEditSpk(sp.id); setSpkDraft(/^(Instructor|Teacher|Student\d+|[\u8001\u5e08]|[\u540c\u5b66]\d+)$/.test(sp.name) ? '' : sp.name); }}
                className="group inline-flex items-center gap-1 pl-2.5 pr-2 py-1 bg-accent-100 text-accent-700 rounded-full text-xs font-medium hover:bg-accent-200 cursor-pointer"
                title={t('tap_to_rename_saved_to_the_voiceprint_library')}
              >
                {sp.name || t('someone')}
                {sp.seconds != null && <span className="text-[10px] text-accent-500">{Math.round(sp.seconds)}s</span>}
                <i className="ri-pencil-line text-[11px] opacity-50 group-hover:opacity-100"></i>
              </button>
            )
          ))}
        </div>
      )}

      {pickCourseware && (
        <ClassFileLibrary mode="manage" onClose={() => setPickCourseware(false)} onOpen={onCourseware} />
      )}

      {courseware && (
        <DocPanel file={courseware} onClose={() => onCourseware(null)} storageKey="class_doc_h" className="mb-4" />
      )}

      <div className="flex flex-col lg:flex-row gap-4 items-stretch">
      <div className="bg-background-50 border border-background-200 rounded-xl p-4 sm:p-6 lg:flex-1 min-w-0 w-full">
        {showPlayer && <AudioPlayer ref={playerRef} src={audioUrl(sid)} onTime={setCurTime} />}

        <div className="flex items-center justify-between my-4 gap-2 flex-wrap">
          <div className="flex items-center gap-2">
            <div className="w-8 h-8 flex items-center justify-center">
              <i className="ri-file-text-line text-foreground-500 text-lg"></i>
            </div>
            <h3 className="text-sm font-semibold text-foreground-800">{t('class_transcript')}</h3>
            <span className="text-xs text-foreground-400">
              {t('n_lines', { n: lines.length })}
              {shots.length > 0 && t('n_board_photos', { n: shots.length })}
              {isLive ? t('recording_3') : canEdit ? (showPlayer ? t('tap_a_line_to_jump_to_the_audio_tap_edit_to_c') : t('tap_edit_after_a_line_to_change_the_text')) : ''}
            </span>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <div className="flex items-center gap-0.5" title={t('caption_font_size')}>
              <button onClick={() => bumpFont(-10)} disabled={fontScale <= 70} className="w-6 h-6 flex items-center justify-center rounded bg-background-100 text-foreground-600 hover:bg-background-200 disabled:opacity-40 cursor-pointer" title={t('smaller')}>
                <i className="ri-subtract-line text-xs"></i>
              </button>
              <span className="text-xs tabular-nums text-foreground-500 w-9 text-center">{fontScale}%</span>
              <button onClick={() => bumpFont(10)} disabled={fontScale >= 220} className="w-6 h-6 flex items-center justify-center rounded bg-background-100 text-foreground-600 hover:bg-background-200 disabled:opacity-40 cursor-pointer" title={t('larger')}>
                <i className="ri-add-line text-xs"></i>
              </button>
            </div>
            <div role="group" aria-label="Caption display mode" className="flex rounded-full border border-background-200 p-0.5">
              {([
                ['bilingual', 'Both'],
                ['original', 'Original'],
                ['translated', 'Translation'],
              ] as const).map(([mode, label]) => (
                <button
                  key={mode}
                  type="button"
                  aria-pressed={captionMode === mode}
                  onClick={() => setCaptionMode(mode)}
                  className={`px-2.5 py-1 rounded-full text-[11px] ${captionMode === mode ? 'bg-accent-500 text-white' : 'text-foreground-500 hover:bg-background-100'}`}
                >
                  {label}
                </button>
              ))}
            </div>
            {shots.length > 0 && !isLive && (
              <label className="flex items-center gap-1.5 text-xs text-foreground-500 cursor-pointer">
                <input type="checkbox" checked={shotsOnly} onChange={(e) => setShotsOnly(e.target.checked)} className="cursor-pointer" />
                {t('board_only')}
              </label>
            )}
            {isLive && (
              <label className="flex items-center gap-1.5 text-xs text-foreground-500 cursor-pointer">
                <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} className="cursor-pointer" />
                {t('auto-scroll')}
              </label>
            )}
            <button
              onClick={() => setPickCourseware(true)}
              className="flex items-center gap-1.5 px-3 py-2 bg-background-100 text-foreground-600 rounded-full text-xs font-medium hover:bg-background-200 transition-colors cursor-pointer whitespace-nowrap"
              title={t('open_slides_to_follow_along_while_listening')}
            >
              <i className="ri-slideshow-2-line text-sm"></i>{t('slides_1')}
            </button>
            {/* Export: plain text as before, plus SRT/VTT subtitles timed to the class audio */}
            <div className="relative">
              <button
                onClick={() => setExportOpen((v) => !v)}
                disabled={lines.length === 0}
                className="flex items-center gap-1.5 px-3 py-2 bg-background-100 text-foreground-600 rounded-full text-xs font-medium hover:bg-background-200 transition-colors cursor-pointer whitespace-nowrap disabled:opacity-50"
              >
                <i className="ri-download-line text-sm"></i>{t('export_text')}
                <i className={`ri-arrow-${exportOpen ? 'up' : 'down'}-s-line text-sm`}></i>
              </button>
              {exportOpen && (
                <>
                  <div className="fixed inset-0 z-10" onClick={() => setExportOpen(false)} />
                  <div className="absolute right-0 top-full mt-2 z-20 w-48 bg-background-50 border border-background-200 rounded-xl shadow-lg p-1.5">
                    {([
                      { k: 'txt', label: t('plain_text_txt'), icon: 'ri-file-text-line', run: exportText, ok: true },
                      { k: 'srt', label: t('subtitles_srt'), icon: 'ri-closed-captioning-line', run: () => exportSubtitle('srt'), ok: canSubtitle },
                      { k: 'vtt', label: t('subtitles_vtt'), icon: 'ri-closed-captioning-line', run: () => exportSubtitle('vtt'), ok: canSubtitle },
                    ]).map((it) => (
                      <button
                        key={it.k}
                        onClick={() => { setExportOpen(false); it.run(); }}
                        disabled={!it.ok}
                        title={it.ok ? undefined : t('this_class_has_no_timestamps_so_subtitles_can')}
                        className="w-full flex items-center gap-2 px-2.5 py-2 rounded-lg text-left text-sm text-foreground-700 hover:bg-background-100 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                      >
                        <i className={`${it.icon} text-foreground-400 text-sm`}></i>
                        {it.label}
                      </button>
                    ))}
                    {canSubtitle && (
                      <p className="px-2.5 pt-1 pb-1.5 text-[11px] text-foreground-400">{t('timed_to_the_class_recording_translations_go_')}</p>
                    )}
                  </div>
                </>
              )}
            </div>
            {!isLive && onAutoHighlight && (
              <button
                onClick={runAutoHighlight}
                disabled={highlighting || lines.length === 0}
                className="flex items-center gap-1.5 px-3 py-2 bg-green-100 text-green-700 rounded-full text-xs font-medium hover:bg-green-200 transition-colors cursor-pointer whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed"
                title={t('read_full_transcript_with_ai_to_automatically')}
              >
                <i className={`${highlighting ? 'ri-loader-4-line animate-spin' : 'ri-sparkling-2-line'} text-sm`}></i>
                {highlighting ? t('ai_annotating') : t('auto-annotate')}
              </button>
            )}
            <button
              data-guide="gen-summary"
              onClick={onGenerateSummary}
              disabled={isGenerating || lines.length === 0}
              className="flex items-center gap-1.5 px-4 py-2 bg-accent-500 text-background-50 rounded-full text-xs font-semibold hover:bg-accent-600 transition-colors disabled:opacity-50 disabled:cursor-not-allowed cursor-pointer whitespace-nowrap"
            >
              <i className={`${isGenerating ? 'ri-loader-4-line animate-spin' : 'ri-magic-line'} text-sm`}></i>
              {isGenerating ? t('deepseek_is_compiling') : t('generate_ai_summary')}
            </button>
          </div>
        </div>

        {saveError && <p className="text-xs text-red-600 mb-2">{saveError}</p>}
        {hlMsg && <p className="text-xs text-green-600 mb-2 flex items-center gap-1"><i className="ri-check-line"></i>{hlMsg}</p>}

        {shotsOnly ? (
          <ShotStrip shots={shots} onSeek={(t) => playerRef.current?.seek(t)} onDelete={onDeleteShot} onNote={onNoteShot} />
        ) : (
          <div ref={boxRef} className="min-h-[420px] max-h-[calc(100vh-280px)] overflow-y-auto pr-1" style={{ fontSize: `${(14 * fontScale) / 100}px` }}>
            {lines.length > 0 || shots.length > 0 || !!live.partial ? (
              <div className="space-y-3">
                {lines.map((l, i) => {
                  const before = shotsBefore(l, lines[i - 1]);
                  const translatedText = l.translation || retryTranslations[l.id];
                  const retryable = ['failed', 'unavailable', 'cancelled'].includes(l.translation_status || '');
                  return (
                    <div key={l.id}>
                      {before.length > 0 && (
                        <ShotStrip shots={before} onSeek={(t) => playerRef.current?.seek(t)} onDelete={onDeleteShot} onNote={onNoteShot} />
                      )}
                      <div
                        id={`ln-${l.id}`}
                        className={`${l.new_para ? 'pt-2' : ''} ${
                          playingId === l.id ? 'bg-blue-50 -mx-2 px-2 rounded' : ''
                        } ${focusLineId === l.id ? 'ring-2 ring-accent-300 -mx-2 px-2 rounded' : ''}`}
                      >
                        <button
                          onClick={() => showPlayer && playerRef.current?.seek(l.start ?? 0)}
                          className={`text-xs text-foreground-400 font-mono mr-2 ${
                            showPlayer ? 'hover:text-accent-600 cursor-pointer' : 'cursor-default'
                          }`}
                          title={showPlayer ? t('jump_to_this_line_s_audio') : undefined}
                        >
                          {l.ts}
                        </button>
                        <span className="text-xs font-medium text-accent-600 mr-2">{l.speaker}</span>
                        {!isLive && onMarkLine && (
                          <button
                            onClick={() => onMarkLine(l.id, l.kind === 'key' ? null : 'key')}
                            className={`mr-2 text-xs cursor-pointer align-middle ${
                              l.kind === 'key' ? 'text-yellow-500' : 'text-foreground-300 hover:text-yellow-500'
                            }`}
                            title={l.kind === 'key' ? t('unmark_highlight') : t('mark_as_highlight')}
                          >
                            <i className={l.kind === 'key' ? 'ri-star-fill' : 'ri-star-line'}></i>
                          </button>
                        )}
                        {captionMode !== 'translated' && editingId === l.id ? (
                          <span className="flex flex-wrap items-center gap-2 mt-1">
                            <textarea
                              value={draft}
                              autoFocus
                              onChange={(e) => setDraft(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === 'Escape') { e.preventDefault(); setEditingId(null); }
                                else if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') { e.preventDefault(); void save(l.id, l.text); }
                              }}
                              rows={2}
                              className="text-sm px-2 py-1 rounded border border-accent-300 w-full min-w-[180px]"
                            />
                            <span className="flex items-center gap-2 flex-shrink-0">
                              <button onClick={() => void save(l.id, l.text)} className="text-xs px-3 py-1.5 rounded bg-accent-500 text-background-50 cursor-pointer">{t('common.save')}</button>
                              <button onClick={() => setEditingId(null)} className="text-xs px-3 py-1.5 rounded bg-background-100 text-foreground-600 cursor-pointer">{t('common.cancel')}</button>
                              <span className="text-[11px] text-foreground-300">{t('esc_to_exit')}</span>
                            </span>
                          </span>
                        ) : captionMode !== 'translated' ? (
                          <>
                            {/* Click the text -> seek the recording to this line */}
                            <span
                              onClick={() => { if (showPlayer) playerRef.current?.seek(l.start ?? 0); }}
                              className={`text-[1em] leading-relaxed text-foreground-700 break-words [overflow-wrap:anywhere] ${
                                !l.highlight_spans?.length ? KIND_STYLE[l.kind ?? ''] ?? '' : ''
                              } ${showPlayer ? 'cursor-pointer hover:text-accent-700' : ''}`}
                              title={showPlayer ? t('jump_to_this_line_s_audio') : undefined}
                            >
                              <HighlightedCaption text={l.text} spans={l.highlight_spans} />
                            </span>
                            {/* The Edit button -> enter line-by-line editing */}
                            {canEdit && (
                              <button
                                onClick={() => { setEditingId(l.id); setDraft(l.text); }}
                                className="ml-2 text-xs text-foreground-300 hover:text-accent-600 cursor-pointer align-middle whitespace-nowrap"
                                title={t('edit_this_line')}
                              >
                                <i className="ri-edit-line"></i> {t('edit')}
                              </button>
                            )}
                          </>
                        ) : null}
                        {captionMode !== 'translated' && l.edited && <span className="text-xs text-accent-500 ml-2">{t('edited')}</span>}
                        {captionMode !== 'original' && translatedText && (
                          <div className="mt-1 flex items-start gap-1.5 text-[0.92em] leading-snug text-sky-700 bg-sky-50 border-l-2 border-sky-300 rounded-r px-2 py-1 break-words [overflow-wrap:anywhere]">
                            <i className="ri-translate-2 text-sky-400 mt-0.5 flex-shrink-0"></i>
                            <span className="break-words [overflow-wrap:anywhere]">{translatedText}</span>
                          </div>
                        )}
                        {captionMode !== 'original' && !translatedText && l.translation_status && (
                          <div className="mt-1 text-xs text-foreground-400" role="status">
                            {l.translation_status === 'pending' ? 'Translating…' :
                              l.translation_status === 'not_needed' ? 'Already in the selected language.' :
                                l.translation_status === 'cancelled' ? 'Translation unfinished.' :
                                  l.translation_status === 'unavailable' ? 'Translation unavailable.' :
                                    'Translation failed.'}
                            {l.translation_error && <span className="ml-1">{l.translation_error}</span>}
                            {retryable && !live.running && onRetryTranslation && (
                              <button
                                type="button"
                                onClick={() => void retryTranslation(l.id)}
                                disabled={retryingTranslations.includes(l.id)}
                                className="ml-2 text-accent-600 underline disabled:opacity-50"
                              >
                                {retryingTranslations.includes(l.id) ? 'Retrying…' : 'Retry'}
                              </button>
                            )}
                            {retryTranslationErrors[l.id] && (
                              <span className="ml-1 text-red-600">{retryTranslationErrors[l.id]}</span>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
                {/* Board photos taken after the last line (just taken during the live session) -- shown immediately, no need to wait for the next line */}
                {(() => {
                  const lastStart = lines.length ? (lines[lines.length - 1].start ?? 0) : -1;
                  const trailing = shots.filter((s) => s.at > lastStart);
                  return trailing.length > 0 ? (
                    <ShotStrip shots={trailing} onSeek={(t) => playerRef.current?.seek(t)} onDelete={onDeleteShot} onNote={onNoteShot} />
                  ) : null;
                })()}
                {live.partial && <div className="text-[1em] text-foreground-400 italic break-words [overflow-wrap:anywhere]">{live.partial} …</div>}
              </div>
            ) : (
              <p className="text-foreground-400 italic text-[1em]">
                {live.running
                  ? t('mic_is_on_waiting_for_the_first_sentence')
                  : t('no_transcript_yet_tap_start_recording_above_o')}
              </p>
            )}
          </div>
        )}
      </div>

      {canNote && (
        <div className="bg-background-50 border border-background-200 rounded-xl p-4 w-full lg:w-96 flex-shrink-0 flex flex-col">
          <div className="flex items-center justify-between mb-2">
            <h3 className="text-sm font-semibold text-foreground-800 flex items-center gap-1.5">
              <i className="ri-sticky-note-line text-accent-500"></i>{t('my_notes')}
            </h3>
            <span className="text-xs text-foreground-400">
              {noteStatus === 'saving' ? t('saving') : noteStatus === 'saved' ? t('saved') : t('jot_things_down_saved_automatically')}
            </span>
          </div>
          <textarea
            value={note ?? ''}
            onChange={(e) => onNoteChange?.(e.target.value)}
            placeholder={t('take_notes_here_tied_to_this_class_jot_while_')}
            className="w-full flex-1 min-h-[360px] px-3 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-800 placeholder:text-foreground-300 focus:outline-none focus:border-accent-400 focus:ring-2 focus:ring-accent-100 transition-all resize-none leading-relaxed"
          />
        </div>
      )}
      </div>
    </div>
  );
}
