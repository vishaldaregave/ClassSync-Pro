import { useEffect, useRef, useState } from 'react';
import Modal from '@/components/base/Modal';
import { useRecords, type VoiceCluster } from '@/hooks/useRecords';
import { audioUrl } from '@/hooks/useLibrary';
import { useT } from '@/lib/i18n';

/** Voice tagging / voiceprint library: lists voices from past recordings (the same person already merged into one entry); preview, then label them;
 *  future recordings of the same voiceprint automatically use that identity. */
export default function VoicePrintModal({ isOpen, onClose }: { isOpen: boolean; onClose: () => void }) {
  const t = useT();
  const records = useRecords();
  const [clusters, setClusters] = useState<VoiceCluster[]>([]);
  const [recognized, setRecognized] = useState<{ name: string; count: number }[]>([]);
  const [library, setLibrary] = useState<{ id: string; name: string }[]>([]);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState('');
  const [names, setNames] = useState<Record<string, string>>({});   // key sid:idx -> entered name
  const [busy, setBusy] = useState('');
  const [playing, setPlaying] = useState('');
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const stopRef = useRef<number | null>(null);

  const load = () => {
    setLoading(true); setErr('');
    records.listVoices()
      .then((r) => { setClusters(r.clusters || []); setRecognized(r.recognized || []); setLibrary(r.library || []); })
      .catch((e) => setErr(e instanceof Error ? e.message : String(e)))
      .finally(() => setLoading(false));
  };
  useEffect(() => { if (isOpen) load(); /* eslint-disable-next-line */ }, [isOpen]);

  const stopAudio = () => {
    if (stopRef.current) window.clearTimeout(stopRef.current);
    audioRef.current?.pause();
    setPlaying('');
  };
  useEffect(() => () => stopAudio(), []);

  const preview = (v: VoiceCluster) => {
    const key = `${v.sid}:${v.idx}`;
    if (playing === key) { stopAudio(); return; }
    if (!audioRef.current) audioRef.current = new Audio();
    const a = audioRef.current;
    stopAudio();
    a.src = audioUrl(v.sid);
    setPlaying(key);
    const onMeta = () => {
      try { a.currentTime = v.sample_start || 0; } catch { /* ignore */ }
      void a.play().catch(() => setPlaying(''));
      stopRef.current = window.setTimeout(stopAudio, 5000);   // Preview 5 seconds
      a.removeEventListener('loadedmetadata', onMeta);
    };
    a.addEventListener('loadedmetadata', onMeta);
  };

  const label = async (v: VoiceCluster) => {
    const key = `${v.sid}:${v.idx}`;
    const name = (names[key] || '').trim();
    if (!name) return;
    setBusy(key);
    try {
      await records.addVoiceprint({ name, embedding: v.embedding });
      setNames((n) => ({ ...n, [key]: '' }));
      stopAudio();
      load();   // Refetch: this one and others with the same voiceprint move to "identified"
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy('');
    }
  };

  const del = async (id: string) => {
    setBusy(id);
    try { await records.deleteVoiceprint(id); load(); }
    finally { setBusy(''); }
  };

  const shortSid = (sid: string) => sid.replace(/^\d{4}-\d{2}-\d{2}_\d{4}_/, '');

  return (
    <Modal isOpen={isOpen} onClose={() => { stopAudio(); onClose(); }} title={t('voice_tagging_voiceprint_library')} width="max-w-lg">
      <div className="space-y-4 max-h-[70vh] overflow-y-auto">
        <p className="text-xs text-foreground-400 leading-relaxed">
          {t('extract_each_person_s_voice_from_your_past_re')}<b>{t('same_voiceprint')}</b>{t('is_recorded_that_name_is_applied_automaticall')}<b>{t('tag_once_is_enough')}</b>{t('the_rest_are_recognized_automatically')}
        </p>

        {/* Voiceprint library */}
        <div>
          <p className="text-xs font-semibold text-foreground-500 mb-1.5">{t('voiceprint_library_n', { n: library.length })}</p>
          {library.length === 0 ? (
            <p className="text-xs text-foreground-300">{t('no_voices_tagged_yet_pick_one_below_to_previe')}</p>
          ) : (
            <div className="flex flex-wrap gap-1.5">
              {library.map((v) => (
                <span key={v.id} className="flex items-center gap-1 pl-2.5 pr-1 py-1 bg-accent-100 text-accent-700 rounded-full text-xs font-medium">
                  <i className="ri-user-voice-line"></i>{v.name}
                  <button onClick={() => void del(v.id)} disabled={busy === v.id} className="w-4 h-4 flex items-center justify-center rounded-full hover:bg-accent-200 cursor-pointer" title={t('remove_from_library')}>
                    <i className="ri-close-line text-[11px]"></i>
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>

        {loading ? (
          <div className="flex flex-col items-center justify-center gap-2 py-10">
            <div className="w-6 h-6 border-2 border-accent-500 border-t-transparent rounded-full animate-spin"></div>
            <p className="text-xs text-foreground-400">{t('extracting_voices_from_recordings_slower_the_')}</p>
          </div>
        ) : err ? (
          <p className="text-xs text-red-600"><i className="ri-error-warning-line mr-1"></i>{err}</p>
        ) : (
          <>
            {/* Pending: the same person already merged into one entry */}
            <div>
              <p className="text-xs font-semibold text-foreground-500 mb-1.5">{t('people_to_tag_n', { n: clusters.length })}</p>
              {clusters.length === 0 ? (
                <p className="text-xs text-foreground-300">{t('no_voices_left_to_tag')}</p>
              ) : (
                <div className="space-y-2">
                  {clusters.map((v) => {
                    const key = `${v.sid}:${v.idx}`;
                    return (
                      <div key={key} className="flex items-center gap-2 p-2.5 bg-background-50 border border-background-200 rounded-xl">
                        <button
                          onClick={() => preview(v)}
                          className={`w-8 h-8 flex-shrink-0 flex items-center justify-center rounded-full cursor-pointer ${playing === key ? 'bg-accent-500 text-background-50' : 'bg-background-100 text-foreground-600 hover:bg-background-200'}`}
                          title={t('preview_5_s')}
                        >
                          <i className={playing === key ? 'ri-stop-fill' : 'ri-play-fill'}></i>
                        </button>
                        <div className="min-w-0 flex-1">
                          <p className="text-xs text-foreground-700 truncate">{v.name || t('someone')} · {t('s_s_total', { s: v.seconds })}</p>
                          <p className="text-[11px] text-foreground-400 truncate">
                            {t('in_sessions_classes_count_clips', { sessions: v.sessions, count: v.count })}
                          </p>
                        </div>
                        <input
                          value={names[key] || ''}
                          onChange={(e) => setNames((n) => ({ ...n, [key]: e.target.value }))}
                          onKeyDown={(e) => { if (e.key === 'Enter') void label(v); }}
                          placeholder={t('who_is_this')}
                          className="w-24 text-xs px-2.5 py-1.5 rounded-lg border border-background-200 bg-background-100 focus:outline-none focus:border-accent-400"
                        />
                        <button
                          onClick={() => void label(v)}
                          disabled={!(names[key] || '').trim() || busy === key}
                          className="px-3 py-1.5 bg-accent-500 text-background-50 rounded-full text-xs font-semibold hover:bg-accent-600 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap"
                        >
                          {busy === key ? '…' : t('tag')}
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Identified */}
            {recognized.length > 0 && (
              <div>
                <p className="text-xs font-semibold text-foreground-500 mb-1.5">{t('identified')}</p>
                <div className="flex flex-wrap gap-1.5">
                  {recognized.map((r) => (
                    <span key={r.name} className="px-2.5 py-1 bg-green-50 text-green-700 rounded-full text-xs">
                      <i className="ri-checkbox-circle-line mr-1"></i>{r.name} · {t('n_clips', { n: r.count })}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </Modal>
  );
}
