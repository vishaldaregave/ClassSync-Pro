import { useEffect, useMemo, useRef, useState } from 'react';
import type { AudioDevice, LiveStatus } from '@/hooks/useLiveCaption';
import { SERVICE_ORIGIN, getToken, setToken, MAX_GAIN } from '@/hooks/useLiveCaption';
import { loadSettings, type ASRModelType } from '@/lib/settings';
import { useT, t } from '@/lib/i18n';
import {
  TRANS_SOURCE_LANGS,
  TRANS_TARGET_LANGS,
  type TransLang,
} from '@/lib/translateLangs';
import Select from '@/components/base/Select';
import asrLanguageCatalog from '../../../../../shared/asr_languages.json';

function defaultCourseName(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, '0');
  return `${t('nav.courses')} ${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

type RecordingStatus = 'idle' | 'recording' | 'paused';

interface RecordingControlsProps {
  onStatusChange?: (status: RecordingStatus) => void;
  connected: boolean;
  running: boolean;
  paused: boolean;
  starting: boolean;
  devices: AudioDevice[];
  defaultDevice: string | null;
  status: LiveStatus;
  error: string;
  notice: string;
  sessionTitle: string;
  micActive: boolean;
  /** Capture was suspended (page backgrounded / screen locked) while the socket stayed open */
  audioStalled?: boolean;
  /** recording through the browser mic, but the mic isn't open (e.g. after a reload in the background) */
  micLost?: boolean;
  micMuted?: boolean;
  micSilent?: boolean;
  localLevel?: number;
  onReopenMic?: () => void;
  gain: number;
  onGainChange: (v: number) => void;
  courses: { id: string; name: string }[];
  /** Subject tags (syllabus names), checkable, providing subject context for correction */
  subjectTags?: string[];
  /** Photograph board notes while recording. Returns a Promise for showing success/failure */
  onShoot?: (file: File) => Promise<void>;
  onStart: (opts: {
    device: string | null;
    sensitivity: 'std' | 'high' | 'max';
    toWord: boolean;
    courseId: string | null;
    model: ASRModelType | string;
    cloudAuthorized: boolean;
    title: string;
    aiCorrect: boolean;
    smartSeg: boolean;
    separateMulti: boolean;
    translateFrom: TransLang;
    recognitionLanguage: string;
    translateTo: TransLang;
    subjects: string[];
  }) => void;
  onStop: () => void;
  onPause: (v: boolean) => void;
  onMark: () => void;
  autoStartNaming?: boolean;
  initialCourseName?: string;
  /** When viewing a saved session (not recording): its id + a rename callback, so the name box renames it. */
  renameSid?: string;
  onRenameSession?: (title: string) => Promise<void> | void;
}

const formatTime = (seconds: number) => {
  const s = Math.floor(seconds);
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const pad = (n: number) => n.toString().padStart(2, '0');
  return h > 0 ? `${pad(h)}:${pad(m)}:${pad(sec)}` : `${pad(m)}:${pad(sec)}`;
};

export default function RecordingControls({
  onStatusChange,
  connected,
  running,
  paused,
  starting,
  devices,
  defaultDevice,
  status,
  error,
  notice,
  micActive,
  audioStalled,
  micLost,
  micMuted,
  micSilent,
  localLevel = 0,
  onReopenMic,
  gain,
  onGainChange,
  courses,
  subjectTags,
  onShoot,
  onStart,
  onStop,
  onPause,
  onMark,
  autoStartNaming,
  initialCourseName,
  renameSid,
  onRenameSession,
}: RecordingControlsProps) {
  const t = useT();
  const [defaults] = useState(loadSettings);   // Defaults from settings (remembered on this device)
  const [device, setDevice] = useState<string | null>(null);
  const [sensitivity, setSensitivity] = useState<'std' | 'high' | 'max'>(defaults.sensitivity);
  const [model, setModel] = useState<ASRModelType>(defaults.model);
  const [cloudAuthorized, setCloudAuthorized] = useState(false);
  const [toWord] = useState(defaults.toWord);   // No more inline toggle, use the settings default (off by default)
  const [courseId] = useState<string>('');   // Inline course binding is now handled by subject tags, so this stays empty
  const [shotState, setShotState] = useState<'' | 'busy' | 'ok' | 'err'>('');
  const [confirm, setConfirm] = useState<'' | 'pause' | 'stop'>('');   // Confirmation: pause / stop
  const [courseName, setCourseName] = useState(() => initialCourseName?.trim() || defaultCourseName());   // Inline course name, prefilled and editable
  const nameRef = useRef<HTMLInputElement>(null);
  const [renamed, setRenamed] = useState(false);
  // Viewing a saved session -> show its title in the box so it can be renamed in place.
  useEffect(() => {
    if (renameSid) setCourseName(initialCourseName?.trim() || '');
  }, [renameSid, initialCourseName]);
  const doRename = async () => {
    const name = courseName.trim();
    if (!renameSid || !name || !onRenameSession) return;
    await onRenameSession(name);
    setRenamed(true);
    window.setTimeout(() => setRenamed(false), 1600);
  };
  const [aiCorrect, setAiCorrect] = useState(defaults.aiCorrect);  // AI real-time correction toggle (defaults from settings)
  const [smartSeg, setSmartSeg] = useState(defaults.smartSeg);     // AI smart sentence splitting (defaults from settings)
  const [separateMulti, setSeparateMulti] = useState(false);       // experimental: split simultaneous speakers (GPU separation)
  const [translateFrom, setTranslateFrom] = useState(defaults.translateFrom);   // source language; off when from === to
  const [recognitionLanguage, setRecognitionLanguage] = useState(asrLanguageCatalog.defaultSelection);
  const [translateTo, setTranslateTo] = useState(defaults.translateTo);         // target language; default follows the UI language
  const [subjects, setSubjects] = useState<string[]>([]);         // Checked subject tags
  const [subjOpen, setSubjOpen] = useState(false);                // Whether the subject-tag dropdown is expanded
  const toggleSubject = (name: string) =>
    setSubjects((prev) => (prev.includes(name) ? prev.filter((x) => x !== name) : [...prev, name]));

  // Opened somewhere other than the machine running the service (phone/tablet/another computer),
  // so picking the server's sound card is pointless; default to this device's microphone.
  const isRemote =
    typeof window !== 'undefined' &&
    !['localhost', '127.0.0.1'].includes(window.location.hostname);

  useEffect(() => {
    if (device !== null) return;
    // Use the default audio source if one is set in settings; otherwise automatic (browser mic when remote or when no sound card, sound card when local)
    if (defaults.device && defaults.device !== 'auto') {
      setDevice(defaults.device);
      return;
    }
    setDevice(isRemote || !defaultDevice ? 'browser' : defaultDevice);
  }, [defaultDevice, device, isRemote, defaults.device]);

  const effectiveDevice = device || (isRemote || !defaultDevice ? 'browser' : defaultDevice) || 'browser';

  // Arriving via Start Recording button: auto-focus the course-name input so you can rename directly / press Enter to start
  const didAutoName = useRef(false);
  useEffect(() => {
    if (autoStartNaming && !didAutoName.current) {
      didAutoName.current = true;
      nameRef.current?.focus();
      nameRef.current?.select();
    }
  }, [autoStartNaming]);

// Model selection available to users

  const uiStatus: RecordingStatus = running ? (paused ? 'paused' : 'recording') : 'idle';
  useEffect(() => {
    onStatusChange?.(uiStatus);
  }, [uiStatus, onStatusChange]);

  const backlogWarn = status.backlog > 3;
  const levelPct = useMemo(() => Math.min(100, Math.max(status.level, localLevel) * 180), [status.level, localLevel]);

  const [tokenInput, setTokenInput] = useState('');

  // Dropdowns use the custom <Select> (native <select> can't be styled and its popup covers content); toggles are filled/outlined pills.
  const pillCls = (on: boolean) =>
    `inline-flex items-center gap-1.5 text-xs px-3.5 py-2 rounded-full border cursor-pointer transition-colors whitespace-nowrap ${on ? 'bg-accent-500 text-background-50 border-accent-500 font-medium' : 'bg-background-100 text-foreground-500 border-background-200 hover:bg-background-200'}`;

  return (
    <div className="bg-background-50 border-b border-background-200 shadow-sm sticky top-16 z-30">
      <div className="flex flex-wrap items-center gap-4 p-4">
        <div className="flex items-center gap-2">
          {uiStatus === 'idle' && (
            <>
              <input
                ref={nameRef}
                data-guide="rec-name"
                type="text"
                value={courseName}
                onChange={(e) => setCourseName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key !== 'Enter' || starting) return;   // allow while the socket is still connecting; start() waits for it
                  // Viewing a saved session: Enter renames it (don't accidentally start a new recording).
                  if (renameSid) { void doRename(); return; }
                  onStart({ device: effectiveDevice, sensitivity, toWord, courseId: courseId || null, model, cloudAuthorized, title: courseName.trim() || defaultCourseName(), aiCorrect, smartSeg, separateMulti, recognitionLanguage, translateFrom, translateTo, subjects });
                }}
                placeholder={t('course_name_e_g_calculus_lecture_3')}
                title={renameSid ? t('rename_this_session_press_enter_to_save') : t('this_class_s_name_edit_it_directly')}
                className="px-3 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-800 focus:outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100 w-[190px] sm:w-[240px] md:w-[280px] lg:w-[320px] transition-all"
              />
              {renameSid && (
                <button
                  type="button"
                  onClick={() => void doRename()}
                  disabled={!courseName.trim()}
                  className="flex items-center gap-1.5 px-3.5 py-2.5 bg-background-100 text-foreground-700 border border-background-200 rounded-full text-sm font-medium hover:bg-background-200 transition-colors cursor-pointer whitespace-nowrap disabled:opacity-40"
                  title={t('save_the_new_name_for_this_session')}
                >
                  <i className={renamed ? 'ri-check-line text-green-600' : 'ri-edit-line'}></i>
                  {renamed ? t('renamed') : t('rename')}
                </button>
              )}
              <button
                data-guide="rec-start"
                onClick={() => onStart({ device: effectiveDevice, sensitivity, toWord, courseId: courseId || null, model, cloudAuthorized, title: courseName.trim() || defaultCourseName(), aiCorrect, smartSeg, separateMulti, recognitionLanguage, translateFrom, translateTo, subjects })}
                disabled={starting}
                className="flex items-center gap-2 px-5 py-2.5 bg-primary-500 text-background-50 rounded-full text-sm font-semibold hover:bg-primary-600 transition-colors cursor-pointer whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed"
              >
                <i className={`${starting ? 'ri-loader-4-line animate-spin' : 'ri-mic-line'} text-lg`}></i>
                {starting ? t('starting') : renameSid ? t('recording.resume') : t('recording.start')}
              </button>
            </>
          )}

          {uiStatus !== 'idle' && confirm !== '' && (
            <div className="flex items-center gap-2 flex-wrap">
              <span className="text-sm text-foreground-700">
                {confirm === 'pause' ? t('pause_recording_1') : t('end_recording_an_ai_summary_is_generated_auto')}
              </span>
              <button
                onClick={() => { const c = confirm; setConfirm(''); if (c === 'pause') onPause(true); else onStop(); }}
                className={`px-4 py-2 rounded-full text-sm font-semibold text-background-50 cursor-pointer whitespace-nowrap ${
                  confirm === 'pause' ? 'bg-accent-500 hover:bg-accent-600' : 'bg-red-500 hover:bg-red-600'
                }`}
              >
                {t('common.confirm')}{confirm === 'pause' ? t('pause') : t('stop')}
              </button>
              <button
                onClick={() => setConfirm('')}
                className="px-4 py-2 rounded-full text-sm font-medium bg-background-100 text-foreground-600 hover:bg-background-200 cursor-pointer whitespace-nowrap"
              >
                {t('common.cancel')}
              </button>
            </div>
          )}

          {uiStatus !== 'idle' && confirm === '' && (
            <>
              {uiStatus === 'recording' ? (
                <button
                  onClick={() => setConfirm('pause')}
                  className="flex items-center gap-2 px-4 py-2.5 bg-accent-500 text-background-50 rounded-full text-sm font-semibold hover:bg-accent-600 transition-colors cursor-pointer whitespace-nowrap"
                  title={t('pause_recording_click_resume_to_continue')}
                >
                  <i className="ri-pause-circle-line text-lg"></i>
                  {t('recording.pause')}
                </button>
              ) : (
                <button
                  onClick={() => onPause(false)}
                  className="flex items-center gap-2 px-4 py-2.5 bg-primary-500 text-background-50 rounded-full text-sm font-semibold hover:bg-primary-600 transition-colors cursor-pointer whitespace-nowrap"
                  title={t('resume_recording_captions_continue_under_the')}
                >
                  <i className="ri-play-circle-line text-lg"></i>
                  {t('recording.resume')}
                </button>
              )}
              <button
                onClick={() => setConfirm('stop')}
                className="flex items-center gap-2 px-4 py-2.5 bg-red-500 text-background-50 rounded-full text-sm font-semibold hover:bg-red-600 transition-colors cursor-pointer whitespace-nowrap"
                title={t('end_this_class_and_generate_the_ai_summary')}
              >
                <i className="ri-stop-circle-line text-lg"></i>
                {t('recording.stop')}
              </button>
              <button
                onClick={onMark}
                className="flex items-center gap-1.5 px-3 py-2.5 bg-background-100 text-foreground-700 border border-background-200 rounded-full text-xs font-medium hover:bg-background-200 transition-colors cursor-pointer whitespace-nowrap"
                title={t('mark_the_line_the_teacher_just_spoke_or_pre')}
              >
                <i className="ri-bookmark-3-line text-sm text-accent-500"></i>
                {t('recording.mark_key')}
              </button>
              {onShoot && (
                <label
                  className={`flex items-center gap-1.5 px-3 py-2.5 border rounded-full text-xs font-medium transition-colors cursor-pointer whitespace-nowrap ${
                    shotState === 'ok'
                      ? 'bg-green-500 text-background-50 border-green-500'
                      : shotState === 'err'
                      ? 'bg-red-500 text-background-50 border-red-500'
                      : 'bg-background-100 text-foreground-700 border-background-200 hover:bg-background-200'
                  }`}
                  title={t('snap_a_blackboard_slide_and_ocr_formulas_c')}
                >
                  <i className={`${shotState === 'busy' ? 'ri-loader-4-line animate-spin' : shotState === 'ok' ? 'ri-check-line' : 'ri-camera-3-line'} text-sm`}></i>
                  {shotState === 'busy' ? t('uploading') : shotState === 'ok' ? t('inserted') : shotState === 'err' ? t('upload_failed') : t('blackboard_shot')}
                  <input
                    type="file"
                    accept="image/*"
                    capture="environment"
                    className="hidden"
                    disabled={shotState === 'busy'}
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      setShotState('busy');
                      try {
                        await onShoot(f);
                        setShotState('ok');
                        window.setTimeout(() => setShotState(''), 2000);
                      } catch {
                        setShotState('err');
                        window.setTimeout(() => setShotState(''), 3000);
                      }
                      e.target.value = '';
                    }}
                  />
                </label>
              )}
            </>
          )}

          {uiStatus !== 'idle' && (
            <div className="flex items-center gap-3 pl-2">
              <span className="flex items-center gap-1.5 text-xs text-foreground-600 font-medium whitespace-nowrap">
                <span className={`w-2 h-2 rounded-full ${uiStatus === 'paused' ? 'bg-amber-400' : 'bg-red-500 animate-pulse'}`}></span>
                {formatTime(status.elapsed)}
              </span>
              <span className="text-xs text-foreground-400 font-mono">
                {status.lines} {t('lines')}
              </span>
              {status.active_provider && (
                <span className="text-xs text-foreground-500">
                  {status.asr_mode ? `${status.asr_mode} · ` : ''}{status.active_provider}
                  {status.connection_health ? ` · ${status.connection_health}` : ''}
                </span>
              )}
              {status.speakers.length > 1 && (
                <span className="text-xs text-primary-500 font-mono">
                  {status.speakers.length} {t('speakers')}
                </span>
              )}
            </div>
          )}
        </div>

        {uiStatus !== 'idle' && status.fallback_notice && (
          <div className="px-4 pb-2 text-xs text-blue-800">{status.fallback_notice}</div>
        )}
        {uiStatus !== 'idle' && status.provider_error && (
          <div className="px-4 pb-2 text-xs text-amber-700">{status.provider_error}</div>
        )}

        {uiStatus === 'idle' && (
          <div className="flex flex-wrap items-center gap-2">
            <Select
              value={device ?? effectiveDevice}
              onChange={setDevice}
              icon="ri-mic-line"
              maxTrigger="max-w-[150px] sm:max-w-[220px] lg:max-w-[320px]"
              title={t('audio_source_this_device_s_mic_computer_sound')}
              options={[
                { value: 'browser', label: t('this_device_s_mic') },
                { value: 'browser-system', label: t('this_device_s_system_audio') },
                ...devices.map((d) => ({ value: d.id, label: (d.shaky ? '⚠ ' : '') + d.name })),
              ]}
            />

            {(model === 'auto' || model === 'deepgram') && (
              <label className="basis-full inline-flex items-start gap-2 text-xs text-foreground-600">
                <input type="checkbox" checked={cloudAuthorized} onChange={(event) => setCloudAuthorized(event.target.checked)} />
                <span>Allow Automatic mode to use Deepgram, or authorize Cloud mode. Audio is sent only when this is checked and required account consent is present.</span>
              </label>
            )}

            <Select
              value={model}
              onChange={(v) => setModel(v as ASRModelType)}
              icon="ri-speak-line"
              maxTrigger="max-w-[180px] sm:max-w-[240px] lg:max-w-none"
              title={t('nav.settings')}
              options={[
                { value: 'auto', label: 'Automatic (Deepgram first, local fallback)' },
                { value: 'deepgram', label: 'Cloud — Deepgram Nova-3' },
                { value: 'whisper', label: 'Offline — Faster-Whisper' },
              ]}
            />

            <label className="inline-flex items-center gap-1 text-xs">
              Spoken language
              <select value={recognitionLanguage} onChange={(event) => setRecognitionLanguage(event.target.value)}
                className="rounded-full border border-background-200 bg-background-100 px-2 py-2 text-xs">
                {asrLanguageCatalog.selectionOptions.map((option) => (
                  <option key={option.id} value={option.id}>{option.label}</option>
                ))}
              </select>
            </label>
            {(model !== 'deepgram'
              && (recognitionLanguage === asrLanguageCatalog.mixedProfile
                || (recognitionLanguage === asrLanguageCatalog.followTranslationSource && translateFrom === 'hi-Latn'))) && (
              <p className="basis-full text-xs text-foreground-500">
                {asrLanguageCatalog.mixedOfflineNote}
              </p>
            )}
            {/* Live translation: [source] ⇄ [target]. Off when source === target. */}
            <div className="inline-flex items-center gap-1" title={t('add_a_translated_caption_line_left_spoken_lan')}>
              <Select
                value={translateFrom}
                onChange={(v) => setTranslateFrom(v as TransLang)}
                icon="ri-translate-2"
                maxTrigger="max-w-[96px] sm:max-w-[130px]"
                title={t('source_language_what_is_spoken')}
                options={TRANS_SOURCE_LANGS.map((l) => ({ value: l.code, label: l.label, disabled: !l.validated }))}
              />
              <button
                type="button"
                onClick={() => { setTranslateFrom(translateTo); setTranslateTo(translateFrom); }}
                title={t('swap_source_and_target')}
                className="w-7 h-7 flex items-center justify-center rounded-full text-foreground-500 hover:bg-background-200 cursor-pointer flex-shrink-0"
              >
                <i className="ri-arrow-left-right-line text-sm"></i>
              </button>
              <Select
                value={translateTo}
                onChange={(v) => setTranslateTo(v as TransLang)}
                maxTrigger="max-w-[96px] sm:max-w-[130px]"
                title={t('target_language_translate_into')}
                options={TRANS_TARGET_LANGS.map((l) => ({ value: l.code, label: l.label, disabled: !l.validated }))}
              />
            </div>
            <p className="mt-1 text-[11px] text-amber-700" role="note">
              <i className="ri-information-line mr-1"></i>{t('translation_quality_notice')}
            </p>

            {/* Subject tags: check the subjects this session covers (syllabus names) to give AI correction/translation context, for better accuracy */}
            <div className="relative inline-flex">
              <button
                type="button"
                onClick={() => setSubjOpen((v) => !v)}
                className={`text-xs pl-3 pr-8 py-2 rounded-full border cursor-pointer transition-colors relative ${subjects.length ? 'bg-accent-500 text-background-50 border-accent-500 font-medium' : 'bg-background-100 text-foreground-600 border-background-200 hover:bg-background-200'}`}
                title={t('check_the_subjects_this_class_covers_correcti')}
              >
                <i className="ri-price-tag-3-line mr-1"></i>{subjects.length ? t('subjects_n', { n: subjects.length }) : t('subject_tags')}
                <i className="ri-arrow-down-s-line absolute right-2.5 top-1/2 -translate-y-1/2 text-sm"></i>
              </button>
              {subjOpen && (
                <>
                  <div className="fixed inset-0 z-40" onClick={() => setSubjOpen(false)}></div>
                  <div className="absolute z-50 top-full mt-1.5 left-0 w-72 max-h-[60vh] overflow-y-auto bg-background-50 border border-background-200 rounded-xl shadow-lg p-2.5">
                    <p className="text-[11px] text-foreground-400 px-1 pb-2 leading-relaxed">{t('check_the_subjects_this_class_covers_ai_corre')}</p>
                    <div className="flex flex-wrap gap-1.5">
                      {(subjectTags ?? []).map((name) => {
                        const on = subjects.includes(name);
                        return (
                          <button
                            key={name}
                            type="button"
                            onClick={() => toggleSubject(name)}
                            className={`text-xs px-2.5 py-1 rounded-full border cursor-pointer transition-colors ${on ? 'bg-accent-500 text-background-50 border-accent-500 font-medium' : 'bg-background-100 text-foreground-600 border-background-200 hover:bg-background-200'}`}
                          >
                            {on ? '✓ ' : ''}{name}
                          </button>
                        );
                      })}
                      {(subjectTags ?? []).length === 0 && (
                        <span className="text-xs text-foreground-400 px-1 py-1">{t('loading_subject_tags')}</span>
                      )}
                    </div>
                    {subjects.length > 0 && (
                      <button type="button" onClick={() => setSubjects([])} className="mt-2.5 text-[11px] text-foreground-400 hover:text-foreground-600 cursor-pointer px-1">
                        <i className="ri-close-circle-line mr-0.5"></i>{t('clear')}
                      </button>
                    )}
                  </div>
                </>
              )}
            </div>

            <label
              className="inline-flex items-center gap-2 text-xs text-foreground-600 bg-background-100 border border-background-200 rounded-full px-3.5 py-2 whitespace-nowrap"
              title={t('turn_up_the_input_gain_when_the_teacher_is_qu')}
            >
              <i className="ri-mic-line text-foreground-500"></i>
              <span>{t('gain')}</span>
              <input
                type="range" min={1} max={MAX_GAIN} step={0.5} value={gain}
                onChange={(e) => onGainChange(Number(e.target.value))}
                className="w-24 cursor-pointer accent-primary-500"
              />
              <span className="tabular-nums w-9 text-foreground-800 font-semibold">{gain.toFixed(1)}×</span>
            </label>

            <button type="button" data-guide="ai-correct" onClick={() => setAiCorrect(!aiCorrect)} className={pillCls(aiCorrect)} title={t('after_text_appears_deepseek_asynchronously_fi_1')}>
              <i className="ri-sparkling-2-line"></i>{t('ai_real-time_correction')}
            </button>
            <button type="button" data-guide="ai-seg" onClick={() => setSmartSeg(!smartSeg)} className={pillCls(smartSeg)} title={t('let_deepseek_merge_pause-fragmented_sentences')}>
              <i className="ri-scissors-cut-line"></i>{t('ai_smart_segmentation')}
            </button>
            <button type="button" onClick={() => setSeparateMulti(!separateMulti)} className={pillCls(separateMulti)} title={t('separates_simultaneous_speakers_into_two_capt')}>
              <i className="ri-group-line"></i>{t('speaker_overlap_separation_experimental')}
            </button>
          </div>
        )}

        <div className="flex items-center gap-3 ml-auto">
          {uiStatus !== 'idle' && (
            <label className="inline-flex items-center gap-1.5 text-xs text-foreground-500 whitespace-nowrap" title={t('adjust_input_gain_live')}>
              <i className="ri-mic-line"></i>
              <input
                type="range" min={1} max={MAX_GAIN} step={0.5} value={gain}
                onChange={(e) => onGainChange(Number(e.target.value))}
                className="w-20 cursor-pointer accent-primary-500"
              />
              <span className="tabular-nums w-9 font-medium text-foreground-700">{gain.toFixed(1)}×</span>
            </label>
          )}
          {uiStatus !== 'idle' && (
            <div className="w-24 h-1.5 bg-background-200 rounded-full overflow-hidden" title={t('input_level')}>
              <div
                className="h-full bg-primary-500 transition-all duration-100"
                style={{ width: `${levelPct}%` }}
              ></div>
            </div>
          )}

          {uiStatus === 'recording' && (
            <div className="flex items-center gap-1.5 text-xs font-semibold text-green-600">
              <span className="w-2 h-2 rounded-full bg-green-500 animate-ping"></span>
              {t('recording.live')}
            </div>
          )}
          {uiStatus === 'paused' && (
            <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-500">
              <span className="w-2 h-2 rounded-full bg-amber-400"></span>
              {t('recording.paused')}
            </div>
          )}
        </div>
      </div>

      {/* Warnings & hints */}
      {audioStalled && (
        <div className="bg-amber-50 dark:bg-amber-950/40 border-t border-amber-200 dark:border-amber-900/60 px-4 py-2 text-xs text-amber-800 dark:text-amber-200 flex items-center justify-between">
          <span className="flex items-center gap-1.5">
            <i className="ri-error-warning-line"></i>
            {t('audio_capture_suspended_page_backgrounded_sc')}
          </span>
          {onReopenMic && (
            <button
              onClick={onReopenMic}
              className="px-2.5 py-1 bg-amber-500 text-white rounded text-[11px] font-medium hover:bg-amber-600 transition-colors cursor-pointer"
            >
              {t('resume_mic')}
            </button>
          )}
        </div>
      )}

      {uiStatus === 'recording' && !audioStalled && (micMuted || micSilent) && (
        <div className="bg-amber-50 dark:bg-amber-950/40 border-t border-amber-200 dark:border-amber-900/60 px-4 py-2 text-xs text-amber-800 dark:text-amber-200 flex items-center justify-between">
          <span className="flex items-center gap-1.5">
            <i className="ri-mic-off-line"></i>
            {micMuted
              ? 'Your microphone is muted by the system or browser. Unmute your microphone to capture voice.'
              : 'No voice signal detected from your microphone (0% input level). Check that your system/hardware microphone is unmuted.'}
          </span>
          {onReopenMic && (
            <button
              onClick={onReopenMic}
              className="px-2.5 py-1 bg-amber-500 text-white rounded text-[11px] font-medium hover:bg-amber-600 transition-colors cursor-pointer"
            >
              {t('resume_mic')}
            </button>
          )}
        </div>
      )}

      {micLost && (
        <div className="bg-red-50 dark:bg-red-950/40 border-t border-red-200 dark:border-red-900/60 px-4 py-2 text-xs text-red-800 dark:text-red-200 flex items-center justify-between">
          <span className="flex items-center gap-1.5">
            <i className="ri-mic-off-line"></i>
            {t('the_microphone_is_closed_and_nothing_is_bein')}
          </span>
          {onReopenMic && (
            <button
              onClick={onReopenMic}
              className="px-2.5 py-1 bg-red-500 text-white rounded text-[11px] font-medium hover:bg-red-600 transition-colors cursor-pointer"
            >
              {t('open_mic')}
            </button>
          )}
        </div>
      )}

      {backlogWarn && (
        <div className="bg-amber-50 dark:bg-amber-950/40 border-t border-amber-200 dark:border-amber-900/60 px-4 py-1.5 text-xs text-amber-800 dark:text-amber-200 flex items-center gap-1.5">
          <i className="ri-time-line"></i>
          {t('captions_are_lagging_speech_backlog_segments_', { backlog: status.backlog })}
        </div>
      )}
      {status.provider_error && (
        <div className="bg-amber-50 border-t border-amber-200 px-4 py-1.5 text-xs text-amber-800">
          {status.provider_error}
        </div>
      )}

      {notice && (
        <div className="bg-primary-50 dark:bg-primary-950/40 border-t border-primary-200 dark:border-primary-900/60 px-4 py-1.5 text-xs text-primary-800 dark:text-primary-200 flex items-center gap-1.5">
          <i className="ri-information-line"></i>
          {notice}
        </div>
      )}

      {error && (
        <div className="bg-red-50 dark:bg-red-950/40 border-t border-red-200 dark:border-red-900/60 px-4 py-1.5 text-xs text-red-800 dark:text-red-200 flex items-center gap-1.5">
          <i className="ri-error-warning-line"></i>
          {error}
        </div>
      )}
    </div>
  );
}
