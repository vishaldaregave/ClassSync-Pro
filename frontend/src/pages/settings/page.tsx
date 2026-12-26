import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import BackButton from '@/components/feature/BackButton';
import { loadSettings, saveSettings, DEFAULT_SETTINGS, type AppSettings } from '@/lib/settings';
import { useAuth } from '@/hooks/useAuth';
import { SERVICE_ORIGIN, getToken } from '@/hooks/useLiveCaption';
import { t, useLang, setLang, LANGS } from '@/lib/i18n';
import { TRANS_LANGS } from '@/lib/translateLangs';
import Select from '@/components/base/Select';

// Labels/hints are stored as their Simplified source string and translated at render via t(),
// so switching language updates them live (don't pre-translate at module load).
const TOGGLES: { k: 'aiCorrect' | 'smartSeg' | 'autoSummary'; label: string; hint: string }[] = [
  { k: 'aiCorrect', label: '✨ AI Real-time Correction', hint: 'Correct phonetic errors and homophones asynchronously in the background via LLM. Minimal API token usage.' },
  { k: 'smartSeg', label: '🧩 AI Smart Segmentation', hint: 'Merge pause-broken speech fragments semantically into complete, well-punctuated sentences.' },
  { k: 'autoSummary', label: '📝 Auto-generate Summary on Stop', hint: 'Automatically synthesize AI lecture notes upon ending a recording session.' },
];

const IMPORT_TAG_TOGGLES: { k: 'importTagSimilar' | 'importTagNew'; label: string; hint: string }[] = [
  { k: 'importTagSimilar', label: 'Map Similar Names to Existing Tags', hint: 'When importing timetable courses, attach similar course names to existing tags without duplicating.' },
  { k: 'importTagNew', label: 'Create New Tag When No Match Exists', hint: 'Automatically create a new tag if an imported course does not match existing tags.' },
];

const SEGS: { k: 'model' | 'sensitivity' | 'device'; label: string; hint: string; options: { value: string; label: string; admin?: boolean }[] }[] = [
  { k: 'model', label: 'Recognition Model', hint: '',
    options: [{ value: 'aliyun', label: 'English / Indic' }, { value: 'aliyun_wu', label: 'Regional Accents' }, { value: 'aliyun_multi', label: 'Multilingual' }, { value: 'sensevoice', label: 'SenseVoice (Local)', admin: true }, { value: 'paraformer', label: 'Paraformer', admin: true }, { value: 'stream', label: 'Streaming', admin: true }, { value: 'shanghainese', label: 'Local Regional', admin: true }] },
  { k: 'sensitivity', label: 'Microphone Sensitivity', hint: 'Increase sensitivity when the instructor speaks from a distance.',
    options: [{ value: 'std', label: 'Standard' }, { value: 'high', label: 'High' }, { value: 'max', label: 'Maximum' }] },
  { k: 'device', label: 'Default Audio Source', hint: 'Use System Audio for online lectures and calls (Chrome/Edge desktop only).',
    options: [{ value: 'auto', label: 'Auto' }, { value: 'browser', label: 'Microphone' }, { value: 'browser-system', label: 'System Audio' }] },
];

type Cat = 'ai' | 'record' | 'account';
const CATS: { id: Cat; label: string; icon: string }[] = [
  { id: 'ai', label: 'AI Processing', icon: 'ri-sparkling-2-line' },
  { id: 'record', label: 'Recording', icon: 'ri-mic-line' },
  { id: 'account', label: 'Account', icon: 'ri-user-line' },
];

type LocalLinks = { email: string; items: { to: string; icon: string; label: string }[] };
const localLinks: LocalLinks | null =
  Object.values(import.meta.glob<{ extraSettingsLinks?: LocalLinks }>("../../localExtras.tsx", { eager: true }))
    .map((m) => m.extraSettingsLinks)
    .find(Boolean) ?? null;

export default function SettingsPage() {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const lang = useLang();   // subscribe so the whole page re-translates on language change
  const isAdmin = user?.role === 'admin';   // Local/technical models are admin-only
  const [s, setS] = useState<AppSettings>(() => loadSettings());
  const [cat, setCat] = useState<Cat>('ai');

  const set = (k: keyof AppSettings, v: AppSettings[keyof AppSettings]) => {
    setS((prev) => ({ ...prev, [k]: v }));
    saveSettings({ [k]: v } as Partial<AppSettings>);
  };

  // Delete account (irreversible): confirm with the password, wipe all data, then sign out.
  const [showDel, setShowDel] = useState(false);
  const [delPw, setDelPw] = useState('');
  const [delBusy, setDelBusy] = useState(false);
  const [delErr, setDelErr] = useState('');
  const doDelete = async () => {
    setDelBusy(true); setDelErr('');
    try {
      const r = await fetch(SERVICE_ORIGIN + '/api/account/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Token': getToken() },
        body: JSON.stringify({ password: delPw }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) throw new Error(j.error || t('account_deletion_failed'));
      logout();
      navigate('/');
    } catch (e) {
      setDelErr(e instanceof Error ? e.message : t('account_deletion_failed'));
    } finally {
      setDelBusy(false);
    }
  };

  const segBtn = (active: boolean) =>
    `flex-1 text-xs sm:text-sm py-2 px-1 rounded-lg cursor-pointer whitespace-nowrap transition-all active:scale-95 ${active ? 'bg-accent-500 text-background-50 font-semibold shadow-sm' : 'text-foreground-500 hover:text-foreground-800'}`;

  return (
    <div className="min-h-screen bg-background-100">
      <nav className="sticky top-0 z-30 bg-background-50/95 backdrop-blur-sm border-b border-background-200">
        <div className="flex items-center gap-3 h-14 px-6 max-w-7xl mx-auto">
          <BackButton className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-background-100 text-foreground-500 cursor-pointer" />
          <h1 className="text-sm font-semibold text-foreground-900 flex items-center gap-2"><i className="ri-settings-3-line"></i>{t('settings.title')}</h1>
        </div>
      </nav>

      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 flex flex-col md:flex-row gap-5 items-start">
        {/* Left: top-level categories */}
        <aside className="w-full md:w-52 flex-shrink-0 flex md:flex-col gap-1.5 overflow-x-auto">
          {CATS.map((c) => (
            <button
              key={c.id}
              data-guide={`set-cat-${c.id}`}
              onClick={() => setCat(c.id)}
              className={`flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-sm whitespace-nowrap cursor-pointer transition-colors flex-shrink-0 md:w-full ${cat === c.id ? 'bg-accent-500 text-background-50 font-semibold shadow-sm' : 'text-foreground-600 hover:bg-background-50'}`}
            >
              <i className={`${c.icon} text-base`}></i>{t(c.label)}
            </button>
          ))}
        </aside>

        {/* Right: sub-categories under this top-level category */}
        <div className="flex-1 min-w-0 w-full">
          {cat === 'ai' && (
            <section className="bg-background-50 border border-background-200 rounded-2xl overflow-hidden">
              <div className="px-5 pt-4 pb-1">
                <h2 className="text-sm font-bold text-foreground-900">{t('ai_processing')}</h2>
                <p className="text-xs text-foreground-400 mt-0.5">{t('choose_which_ai_processing_is_on_by_default_w')}</p>
              </div>
              <div data-guide="set-ai" className="px-3 pb-2 divide-y divide-background-100">
                {TOGGLES.map((tg) => {
                  const on = !!s[tg.k];
                  return (
                    <button
                      key={tg.k}
                      type="button"
                      onClick={() => set(tg.k, !on)}
                      className="w-full flex items-center justify-between gap-4 py-4 px-2 text-left cursor-pointer rounded-xl hover:bg-background-100/60 transition-colors active:bg-background-100"
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-foreground-800">{t(tg.label)}</p>
                        <p className="text-xs text-foreground-400 mt-1 leading-relaxed">{t(tg.hint)}</p>
                      </div>
                      <span className={`relative w-12 h-7 rounded-full flex-shrink-0 transition-colors duration-200 ${on ? 'bg-accent-500' : 'bg-background-300'}`}>
                        <span className={`absolute top-1 left-1 w-5 h-5 rounded-full bg-white shadow-md transition-transform duration-200 ${on ? 'translate-x-5' : ''}`}></span>
                      </span>
                    </button>
                  );
                })}
              </div>
              {/* calendar course-block coloring */}
              <div className="px-5 pb-4 pt-1 border-t border-background-100">
                <p className="text-sm font-medium text-foreground-800">{t('timetable_color_scheme')}</p>
                <p className="text-xs text-foreground-400 mt-1 leading-relaxed">
                  {t('default_unique_color_per_course_by_credits_pu')}
                </p>
                <div className="flex gap-1.5 p-1 bg-background-100 rounded-xl mt-2.5">
                  {([{ v: 'course', label: 'Default (By Course)' }, { v: 'credits', label: 'By Credits / Depth' }] as const).map((o) => (
                    <button
                      key={o.v}
                      type="button"
                      onClick={() => set('calendarColor', o.v)}
                      className={`flex-1 text-xs sm:text-sm py-2 px-1 rounded-lg cursor-pointer whitespace-nowrap transition-all active:scale-95 ${
                        s.calendarColor === o.v ? 'bg-accent-500 text-background-50 font-semibold shadow-sm' : 'text-foreground-500 hover:text-foreground-800'
                      }`}
                    >
                      {t(o.label)}
                    </button>
                  ))}
                </div>
                {s.calendarColor === 'credits' && (
                  <div className="flex flex-wrap items-center gap-2 mt-2.5">
                    {([
                      { c: 'bg-purple-200 border-purple-400', l: '>4' },
                      { c: 'bg-red-200 border-red-400', l: '3–4' },
                      { c: 'bg-yellow-100 border-yellow-300', l: '2–3' },
                      { c: 'bg-green-100 border-green-300', l: '1–2' },
                      { c: 'bg-sky-100 border-sky-300', l: '≤1' },
                      { c: 'bg-background-50 border-background-300', l: 'None' },
                    ]).map((x) => (
                      <span key={x.l} className="flex items-center gap-1 text-[11px] text-foreground-400">
                        <span className={`w-4 h-4 rounded border ${x.c}`}></span>{x.l}
                      </span>
                    ))}
                    <span className="text-[11px] text-foreground-300">{t('credits_1')}</span>
                  </div>
                )}
              </div>
              {/* how course material from the class file library gets folded into the summary */}
              <div className="px-5 pb-4 pt-1 border-t border-background-100">
                <p className="text-sm font-medium text-foreground-800">{t('ground_with_class_library_materials')}</p>
                <p className="text-xs text-foreground-400 mt-1 leading-relaxed">
                  {t('manual_prompts_for_materials_after_lecture_ca')}
                </p>
                <div className="flex gap-1.5 p-1 bg-background-100 rounded-xl mt-2.5">
                  {([{ v: 'manual', label: 'Manual Selection' }, { v: 'auto', label: 'Auto Match' }] as const).map((o) => (
                    <button
                      key={o.v}
                      type="button"
                      onClick={() => set('materialMode', o.v)}
                      className={`flex-1 text-xs sm:text-sm py-2 px-1 rounded-lg cursor-pointer whitespace-nowrap transition-all active:scale-95 ${
                        s.materialMode === o.v ? 'bg-accent-500 text-background-50 font-semibold shadow-sm' : 'text-foreground-500 hover:text-foreground-800'
                      }`}
                    >
                      {t(o.label)}
                    </button>
                  ))}
                </div>
              </div>
            </section>
          )}

          {cat === 'record' && (
            <section className="bg-background-50 border border-background-200 rounded-2xl overflow-hidden">
              <div className="px-5 pt-4 pb-1">
                <h2 className="text-sm font-bold text-foreground-900">{t('recording_1')}</h2>
                <p className="text-xs text-foreground-400 mt-0.5">{t('default_recording_parameters_applied_automati')}</p>
              </div>
              <div data-guide="set-record" className="px-5 pb-3 divide-y divide-background-100">
                {SEGS.map((g) => (
                  <div key={g.k} className="py-4">
                    <p className="text-sm font-medium text-foreground-800">{t(g.label)}</p>
                    {g.hint && <p className="text-xs text-foreground-400 mt-1 mb-2.5 leading-relaxed">{t(g.hint)}</p>}
                    <div className="flex gap-1.5 p-1 bg-background-100 rounded-xl">
                      {g.options.filter((o) => isAdmin || !o.admin).map((o) => (
                        <button
                          key={o.value}
                          type="button"
                          onClick={() => set(g.k, o.value as AppSettings[keyof AppSettings])}
                          className={segBtn(s[g.k] === o.value)}
                        >
                          {t(o.label)}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
                {/* Live translation default: [source] ⇄ [target]; off when equal. Coupled to the UI language switcher. */}
                <div className="py-4">
                  <p className="text-sm font-medium text-foreground-800">{t('translation_subtitles')}</p>
                  <p className="text-xs text-foreground-400 mt-1 mb-2.5 leading-relaxed">{t('add_a_translated_subtitle_line_left_spoken_la')}</p>
                  <div className="flex items-center gap-2">
                    <Select
                      variant="block" className="flex-1 min-w-0"
                      value={s.translateFrom} onChange={(v) => set('translateFrom', v as AppSettings['translateFrom'])}
                      options={TRANS_LANGS.map((l) => ({ value: l.code, label: t(l.label) }))}
                    />
                    <button type="button" onClick={() => { const f = s.translateFrom; set('translateFrom', s.translateTo); set('translateTo', f); }} title={t('swap_source_and_target')} className="w-9 h-9 flex items-center justify-center rounded-full text-foreground-500 hover:bg-background-200 cursor-pointer flex-shrink-0">
                      <i className="ri-arrow-left-right-line"></i>
                    </button>
                    <Select
                      variant="block" className="flex-1 min-w-0"
                      value={s.translateTo} onChange={(v) => set('translateTo', v as AppSettings['translateTo'])}
                      options={TRANS_LANGS.map((l) => ({ value: l.code, label: t(l.label) }))}
                    />
                  </div>
                </div>
              </div>
            </section>
          )}

          {cat === 'record' && (
            <section className="bg-background-50 border border-background-200 rounded-2xl overflow-hidden mt-5">
              <div className="px-5 pt-4 pb-1">
                <h2 className="text-sm font-bold text-foreground-900">{t('auto-tag_courses_on_import')}</h2>
                <p className="text-xs text-foreground-400 mt-0.5">{t('after_a_timetable_screenshot_is_recognized_an')}</p>
              </div>
              <div className="px-3 pb-2 divide-y divide-background-100">
                {IMPORT_TAG_TOGGLES.map((tg) => {
                  const on = !!s[tg.k];
                  return (
                    <button
                      key={tg.k}
                      type="button"
                      onClick={() => set(tg.k, !on)}
                      className="w-full flex items-center justify-between gap-4 py-4 px-2 text-left cursor-pointer rounded-xl hover:bg-background-100/60 transition-colors active:bg-background-100"
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-foreground-800">{t(tg.label)}</p>
                        <p className="text-xs text-foreground-400 mt-1 leading-relaxed">{t(tg.hint)}</p>
                      </div>
                      <span className={`relative w-12 h-7 rounded-full flex-shrink-0 transition-colors duration-200 ${on ? 'bg-accent-500' : 'bg-background-300'}`}>
                        <span className={`absolute top-1 left-1 w-5 h-5 rounded-full bg-white shadow-md transition-transform duration-200 ${on ? 'translate-x-5' : ''}`}></span>
                      </span>
                    </button>
                  );
                })}
              </div>
            </section>
          )}

          {cat === 'account' && (
            <section className="bg-background-50 border border-background-200 rounded-2xl overflow-hidden">
              <div className="px-5 pt-4 pb-1">
                <h2 className="text-sm font-bold text-foreground-900">{t('account')}</h2>
              </div>
              <div className="px-5 py-4 space-y-4">
                {/* Language switcher */}
                <div>
                  <p className="text-sm font-medium text-foreground-800 mb-2">{t('language')}</p>
                  <div className="flex gap-1.5 p-1 bg-background-100 rounded-xl">
                    {LANGS.map((l) => (
                      <button key={l.value} type="button" onClick={() => setLang(l.value)}   /* changing the UI language no longer switches translation on */ className={segBtn(lang === l.value)}>
                        {l.label}
                      </button>
                    ))}
                  </div>
                </div>
                <div className="flex items-center gap-3 border-t border-background-100 pt-4">
                  <div className="w-11 h-11 flex items-center justify-center bg-accent-100 rounded-full">
                    <i className={`${user?.role === 'teacher' ? 'ri-user-star-line' : 'ri-user-line'} text-accent-600 text-lg`}></i>
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-foreground-900">{user?.name || t('user')}</p>
                    <p className="text-xs text-foreground-400">{user?.role === 'teacher' ? t('teacher') : t('student')}{user?.email ? ' · ' + user.email : ''}</p>
                  </div>
                </div>
                <div className="text-xs text-foreground-400 border-t border-background-100 pt-3">
                  {t('server')}<a href={`${SERVICE_ORIGIN}/health`} target="_blank" rel="noreferrer" className="text-primary-500 hover:underline break-all">{SERVICE_ORIGIN}</a>
                </div>
                {/* Optional private extras for this deployment (src/localExtras.tsx is absent in the public repo). */}
                {localLinks && user?.email === localLinks.email && (
                  <div className="flex gap-2">
                    {localLinks.items.map((it) => (
                      <button
                        key={it.to}
                        onClick={() => navigate(it.to)}
                        className="flex items-center gap-2 px-4 py-2 bg-accent-50 text-accent-600 rounded-full text-sm font-medium hover:bg-accent-100 cursor-pointer"
                      >
                        <i className={it.icon}></i>{it.label}
                      </button>
                    ))}
                  </div>
                )}
                <button
                  data-guide="set-logout"
                  onClick={() => { logout(); navigate('/'); }}
                  className="flex items-center gap-2 px-4 py-2 bg-red-50 text-red-600 rounded-full text-sm font-medium hover:bg-red-100 cursor-pointer"
                >
                  <i className="ri-logout-box-line"></i>{t('auth.logout')}
                </button>
                <div className="border-t border-background-100 pt-3 mt-1">
                  <button
                    onClick={() => { setDelErr(''); setDelPw(''); setShowDel(true); }}
                    className="flex items-center gap-2 px-4 py-2 bg-red-600 text-white rounded-full text-sm font-medium hover:bg-red-700 cursor-pointer"
                  >
                    <i className="ri-delete-bin-line"></i>{t('auth.delete_account')}
                  </button>
                  <p className="text-xs text-foreground-400 mt-2">{t('permanently_delete_account_and_all_data_irrev')}</p>
                </div>
              </div>
            </section>
          )}

          <button
            onClick={() => { saveSettings(DEFAULT_SETTINGS); setS({ ...DEFAULT_SETTINGS }); }}
            className="text-xs text-foreground-400 hover:text-foreground-600 cursor-pointer px-2 mt-4 inline-block"
          >
            <i className="ri-refresh-line mr-1"></i>{t('restore_default_settings')}
          </button>
        </div>
      </div>

      {showDel && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={() => { if (!delBusy) setShowDel(false); }}
        >
          <div className="bg-background-50 rounded-2xl shadow-xl max-w-sm w-full p-5" onClick={(e) => e.stopPropagation()}>
            <h3 className="text-base font-semibold text-red-600 flex items-center gap-2">
              <i className="ri-error-warning-line"></i>{t('auth.delete_account')}
            </h3>
            <p className="text-sm text-foreground-600 mt-3 leading-relaxed">
              {t('this_action_cannot_be_undone_permanently_dele')}
            </p>
            <p className="text-xs text-red-500 mt-2">{t('after_deletion_this_email_cannot_be_re-regist')}</p>
            <input
              type="password"
              value={delPw}
              onChange={(e) => setDelPw(e.target.value)}
              onKeyDown={(e) => { if (e.key === 'Enter' && delPw && !delBusy) void doDelete(); }}
              placeholder={t('please_enter_login_password_to_confirm')}
              className="mt-4 w-full h-10 px-3 bg-background-100 border border-background-300 rounded-lg text-sm text-foreground-800 focus:outline-none focus:border-red-400"
            />
            {delErr && <p className="text-xs text-red-500 mt-2">{delErr}</p>}
            <div className="flex gap-2 mt-5">
              <button
                disabled={delBusy || !delPw}
                onClick={() => void doDelete()}
                className="flex-1 h-10 bg-red-600 text-white rounded-lg text-sm font-semibold hover:bg-red-700 disabled:opacity-50 cursor-pointer"
              >
                {delBusy ? t('deleting_account') : t('confirm_account_deletion')}
              </button>
              <button
                disabled={delBusy}
                onClick={() => setShowDel(false)}
                className="flex-1 h-10 bg-background-100 text-foreground-600 rounded-lg text-sm font-semibold hover:bg-background-200 cursor-pointer"
              >
                {t('common.cancel')}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
