import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '@/hooks/useAuth';
import { getServerUrl, setServerUrl, apiFetch, getToken } from '@/lib/api';
import {
  getAiDefault, setAiDefault,
  getMicGain, setMicGain, MIC_GAIN_MIN, MIC_GAIN_MAX,
  getTheme, setTheme as saveTheme, type Theme,
} from '@/lib/settings';
import { CHANGELOG } from '@/lib/changelog';

export default function ProfilePage() {
  const navigate = useNavigate();
  const { user, logout, isAdmin, isOffline } = useAuth();
  const [serverUrl, setServerUrlState] = useState(getServerUrl());
  const [testing, setTesting] = useState(false);
  const [testMsg, setTestMsg] = useState('');
  const [showServerEdit, setShowServerEdit] = useState(false);

  // Settings panel toggles
  const [showAiDefaults, setShowAiDefaults] = useState(false);
  const [showTheme, setShowTheme] = useState(false);
  const [showMicGain, setShowMicGain] = useState(false);
  const [showChangelog, setShowChangelog] = useState(false);

  // AI default toggles
  const [aiCorrect, setAiCorrect] = useState(() => getAiDefault('aiCorrect'));
  const [smartSeg, setSmartSeg] = useState(() => getAiDefault('smartSeg'));
  const [autoSummary, setAutoSummary] = useState(() => getAiDefault('autoSummary'));

  // Delete account (irreversible): confirm with password, wipe all data, then sign out.
  const [showDel, setShowDel] = useState(false);
  const [delPw, setDelPw] = useState('');
  const [delBusy, setDelBusy] = useState(false);
  const [delErr, setDelErr] = useState('');
  const doDelete = async () => {
    setDelBusy(true); setDelErr('');
    try {
      const res = await fetch(getServerUrl() + '/api/account/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-Token': getToken() },
        body: JSON.stringify({ password: delPw }),
      });
      const j = await res.json().catch(() => ({}));
      if (!res.ok || !j.ok) throw new Error(j.error || 'Account deletion failed');
      await logout();
      navigate('/login');
    } catch (e) {
      setDelErr(e instanceof Error ? e.message : 'Account deletion failed');
    } finally {
      setDelBusy(false);
    }
  };

  // Theme
  const [theme, setThemeState] = useState<Theme>(() => getTheme());

  // Mic sensitivity
  const [micGain, setMicGainState] = useState<number>(() => getMicGain());

  const handleTest = async () => {
    setTesting(true);
    setTestMsg('');
    try {
      const data = await apiFetch<{ ok?: boolean; error?: string }>('/health');
      setTestMsg(data.error || 'Connection successful');
    } catch (e) {
      setTestMsg(e instanceof Error ? e.message : 'Connection failed');
    } finally {
      setTesting(false);
    }
  };

  const handleSaveServer = () => {
    setServerUrl(serverUrl);
    setShowServerEdit(false);
    setTestMsg('');
  };

  const toggleAiDefault = (
    key: 'aiCorrect' | 'smartSeg' | 'autoSummary',
    cur: boolean,
    set: (v: boolean) => void,
  ) => {
    const next = !cur;
    set(next);
    setAiDefault(key, next);
  };

  const pickTheme = (t: Theme) => {
    setThemeState(t);
    saveTheme(t); // apply immediately to <html data-theme>
  };

  const onMicGainChange = (v: number) => {
    setMicGainState(v);
    setMicGain(v);
  };

  const AiSwitch = ({ on, set, label, desc, icon }: { on: boolean; set: () => void; label: string; desc: string; icon: string }) => (
    <button
      onClick={set}
      className="w-full flex items-center gap-3 p-3 rounded-xl bg-background-100 border border-background-200 text-left"
    >
      <i className={`${icon} text-lg ${on ? 'text-accent-600' : 'text-foreground-300'}`}></i>
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium text-foreground-800">{label}</p>
        <p className="text-xs text-foreground-400 truncate">{desc}</p>
      </div>
      <span className={`relative w-10 h-6 rounded-full transition-colors flex-shrink-0 ${on ? 'bg-accent-500' : 'bg-background-300'}`}>
        <span className={`absolute top-0.5 w-5 h-5 rounded-full bg-white transition-all ${on ? 'left-[18px]' : 'left-0.5'}`}></span>
      </span>
    </button>
  );

  const menuItems = [
    { icon: 'ri-megaphone-line', label: "What's New", action: () => setShowChangelog(true) },
    { icon: 'ri-book-2-line', label: 'User Guide', action: () => navigate('/help') },
    { icon: 'ri-settings-3-line', label: 'AI Feature Defaults', action: () => setShowAiDefaults(true) },
    { icon: 'ri-palette-line', label: 'Theme (Light / Dark)', action: () => setShowTheme(true) },
    { icon: 'ri-mic-line', label: 'Microphone Sensitivity', action: () => setShowMicGain(true) },
    { icon: 'ri-price-tag-3-line', label: 'Tag Management', action: () => navigate('/tags') },
    ...(isAdmin ? [{ icon: 'ri-fingerprint-line', label: 'Voiceprint Library (Admin)', action: () => navigate('/voiceprints') }] : []),
    { icon: 'ri-book-open-line', label: 'Reference Materials', action: () => navigate('/syllabus') },
    { icon: 'ri-server-line', label: 'Server Configuration', action: () => setShowServerEdit(true) },
  ];

  return (
    <div className="min-h-full bg-background-50">
      {/* Header */}
      <div className="px-5 md:px-8 pt-6 md:pt-8 pb-4">
        <h1 className="text-lg md:text-2xl font-bold text-foreground-900">Profile</h1>
      </div>

      {/* Content — two sections on iPad */}
      <div className="px-5 md:px-8 pb-8">
        <div className="flex flex-col md:flex-row gap-4 md:gap-6">
          {/* User Card + Logout */}
          <div className="md:w-[300px] flex-shrink-0 space-y-4">
            <div className="bg-background-50 rounded-xl p-5 border border-background-200">
              <div className="flex items-center gap-4">
                <div className="w-14 h-14 flex items-center justify-center bg-accent-100 rounded-full">
                  <i className={`${user?.role === 'teacher' ? 'ri-user-star-line' : 'ri-user-line'} text-accent-600 text-xl`}></i>
                </div>
                <div className="flex-1">
                  <p className="text-base font-semibold text-foreground-900">{user?.name || 'Guest User'}</p>
                  <p className="text-sm text-foreground-400">{user?.email}</p>
                  <div className="flex items-center gap-2 mt-1.5">
                    {user && (
                      <span className="inline-block px-2 py-0.5 bg-accent-100 text-accent-700 text-[10px] font-medium rounded-full">
                        {user.role === 'teacher' ? 'Faculty' : user.role === 'admin' ? 'Administrator' : 'Student'}
                      </span>
                    )}
                    {isOffline && (
                      <span className="inline-block px-2 py-0.5 bg-amber-100 text-amber-700 text-[10px] font-medium rounded-full">
                        Offline Demo
                      </span>
                    )}
                  </div>
                </div>
              </div>
            </div>

            <button
              onClick={async () => {
                await logout();
                navigate('/login');
              }}
              className="w-full flex items-center gap-3 px-5 py-3.5 bg-background-50 rounded-xl border border-background-200 hover:border-red-200 hover:bg-red-50 transition-colors cursor-pointer text-left"
            >
              <div className="w-5 h-5 flex items-center justify-center">
                <i className="ri-logout-box-line text-red-400"></i>
              </div>
              <span className="text-sm text-red-500 font-medium">
                {isOffline ? 'Exit Demo Mode' : 'Sign Out'}
              </span>
            </button>

            {user && !isOffline && (
              <button
                onClick={() => { setDelErr(''); setDelPw(''); setShowDel(true); }}
                className="w-full flex items-center gap-3 px-5 py-3.5 mt-2 bg-background-50 rounded-xl border border-red-200 hover:bg-red-50 transition-colors cursor-pointer text-left"
              >
                <div className="w-5 h-5 flex items-center justify-center">
                  <i className="ri-delete-bin-line text-red-500"></i>
                </div>
                <span className="text-sm text-red-600 font-semibold">Delete Account</span>
              </button>
            )}
          </div>

          {/* Menu */}
          <div className="flex-1 space-y-1">
            {menuItems.map((item) => (
              <button
                key={item.label}
                onClick={item.action}
                className="w-full flex items-center gap-3 px-5 py-3.5 md:py-4 bg-background-50 rounded-xl border border-background-200 hover:border-accent-200 transition-colors cursor-pointer text-left"
              >
                <div className="w-5 h-5 flex items-center justify-center">
                  <i className={`${item.icon} text-foreground-500`}></i>
                </div>
                <span className="text-sm text-foreground-700 flex-1">{item.label}</span>
                <div className="w-4 h-4 flex items-center justify-center">
                  <i className="ri-arrow-right-s-line text-foreground-300"></i>
                </div>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Server Config Modal */}
      {showServerEdit && (
        <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-black/40">
          <div className="bg-background-50 rounded-t-2xl md:rounded-2xl w-full max-w-sm p-5 m-0 md:m-4">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-foreground-900">Server Configuration</h3>
              <button
                onClick={() => setShowServerEdit(false)}
                className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-background-100 cursor-pointer"
              >
                <i className="ri-close-line text-foreground-400"></i>
              </button>
            </div>
            <div className="space-y-3">
              <input
                type="url"
                value={serverUrl}
                onChange={(e) => { setServerUrlState(e.target.value); setTestMsg(''); }}
                placeholder="https://192.168.1.100:5901"
                className="w-full px-4 py-3 bg-background-100 border border-background-200 rounded-xl text-sm text-foreground-800 placeholder:text-foreground-300 focus:outline-none focus:border-accent-400 focus:ring-2 focus:ring-accent-100 transition-all"
              />
              <button
                onClick={handleTest}
                disabled={testing}
                className="w-full py-2.5 bg-background-100 border border-background-200 rounded-xl text-sm text-foreground-600 hover:bg-background-200 transition-colors cursor-pointer disabled:opacity-50 whitespace-nowrap"
              >
                {testing ? (
                  <span className="flex items-center justify-center gap-2">
                    <i className="ri-loader-4-line animate-spin"></i>
                    Testing connection...
                  </span>
                ) : 'Test Connection'}
              </button>
              {testMsg && (
                <p className={`text-xs ${testMsg.includes('success') || testMsg.includes('Successful') ? 'text-accent-600' : 'text-red-500'}`}>
                  {testMsg}
                </p>
              )}
              <button
                onClick={handleSaveServer}
                className="w-full py-3 bg-accent-500 text-background-50 rounded-xl text-sm font-semibold hover:bg-accent-600 transition-colors cursor-pointer whitespace-nowrap"
              >
                Save URL
              </button>
            </div>
          </div>
        </div>
      )}

      {/* AI processing defaults toggle Modal */}
      {showAiDefaults && (
        <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-black/40">
          <div className="bg-background-50 rounded-t-2xl md:rounded-2xl w-full max-w-sm p-5 m-0 md:m-4">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-foreground-900">AI Feature Defaults</h3>
              <button
                onClick={() => setShowAiDefaults(false)}
                className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-background-100 cursor-pointer"
              >
                <i className="ri-close-line text-foreground-400"></i>
              </button>
            </div>
            <p className="text-xs text-foreground-400 mb-3">New sessions will apply these default AI settings. You can still toggle them during recording.</p>
            <div className="space-y-2">
              <AiSwitch on={aiCorrect} set={() => toggleAiDefault('aiCorrect', aiCorrect, setAiCorrect)}
                icon="ri-sparkling-line" label="AI Real-Time Correction" desc="Asynchronously fix homophone errors in transcripts" />
              <AiSwitch on={smartSeg} set={() => toggleAiDefault('smartSeg', smartSeg, setSmartSeg)}
                icon="ri-scissors-cut-line" label="AI Smart Segmentation" desc="Merge fragmented speech chunks into coherent sentences" />
              <AiSwitch on={autoSummary} set={() => toggleAiDefault('autoSummary', autoSummary, setAutoSummary)}
                icon="ri-file-list-3-line" label="Auto-Generate Summary on Finish" desc="Automatically navigate to Summary page and generate notes on stop" />
            </div>
          </div>
        </div>
      )}

      {/* Light/dark theme Modal */}
      {showTheme && (
        <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-black/40">
          <div className="bg-background-50 rounded-t-2xl md:rounded-2xl w-full max-w-sm p-5 m-0 md:m-4">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-foreground-900">Theme (Light / Dark)</h3>
              <button
                onClick={() => setShowTheme(false)}
                className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-background-100 cursor-pointer"
              >
                <i className="ri-close-line text-foreground-400"></i>
              </button>
            </div>
            <div className="space-y-2">
              {([
                { v: 'light' as Theme, label: 'Light', icon: 'ri-sun-line' },
                { v: 'dark' as Theme, label: 'Dark', icon: 'ri-moon-line' },
                { v: 'auto' as Theme, label: 'System Default', icon: 'ri-contrast-2-line' },
              ]).map((opt) => (
                <button
                  key={opt.v}
                  onClick={() => pickTheme(opt.v)}
                  className={`w-full flex items-center gap-3 p-3 rounded-xl border text-left transition-colors ${
                    theme === opt.v
                      ? 'bg-accent-100 border-accent-300'
                      : 'bg-background-100 border-background-200'
                  }`}
                >
                  <i className={`${opt.icon} text-lg ${theme === opt.v ? 'text-accent-600' : 'text-foreground-400'}`}></i>
                  <span className={`text-sm flex-1 ${theme === opt.v ? 'text-accent-700 font-medium' : 'text-foreground-700'}`}>{opt.label}</span>
                  {theme === opt.v && <i className="ri-check-line text-accent-600"></i>}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Changelog Modal */}
      {showChangelog && (
        <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-black/40">
          <div className="bg-background-50 rounded-t-2xl md:rounded-2xl w-full max-w-md p-5 m-0 md:m-4 max-h-[80vh] overflow-y-auto">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-foreground-900">What's New</h3>
              <button
                onClick={() => setShowChangelog(false)}
                className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-background-100 cursor-pointer"
              >
                <i className="ri-close-line text-foreground-400"></i>
              </button>
            </div>
            <div className="space-y-5">
              {CHANGELOG.map((rel) => (
                <div key={rel.date}>
                  <span className="px-2 py-0.5 bg-accent-100 text-accent-700 rounded-full text-xs font-semibold">{rel.date}</span>
                  <ul className="mt-2 space-y-1.5">
                    {rel.items.map((it, i) => (
                      <li key={i} className="flex gap-2 text-sm text-foreground-700 leading-relaxed">
                        <i className="ri-checkbox-circle-line text-accent-500 mt-0.5 flex-shrink-0"></i>
                        <span>{it}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Mic sensitivity Modal */}
      {showMicGain && (
        <div className="fixed inset-0 z-50 flex items-end md:items-center justify-center bg-black/40">
          <div className="bg-background-50 rounded-t-2xl md:rounded-2xl w-full max-w-sm p-5 m-0 md:m-4">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-base font-semibold text-foreground-900">Microphone Sensitivity</h3>
              <button
                onClick={() => setShowMicGain(false)}
                className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-background-100 cursor-pointer"
              >
                <i className="ri-close-line text-foreground-400"></i>
              </button>
            </div>
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="text-sm text-foreground-700">Sensitivity Gain</span>
                <span className="text-sm font-semibold text-accent-600 font-mono">{micGain.toFixed(1)}×</span>
              </div>
              <input
                type="range"
                min={MIC_GAIN_MIN}
                max={MIC_GAIN_MAX}
                step={0.1}
                value={micGain}
                onChange={(e) => onMicGainChange(parseFloat(e.target.value))}
                className="w-full accent-accent-500"
              />
              <div className="flex justify-between text-[11px] text-foreground-400 font-mono">
                <span>{MIC_GAIN_MIN.toFixed(1)}×</span>
                <span>{MIC_GAIN_MAX.toFixed(1)}×</span>
              </div>
              <p className="text-xs text-foreground-400 leading-relaxed">
                Increase gain if speech is faint; decrease if clipping or in noisy environments. Takes effect upon next microphone activation.
              </p>
            </div>
          </div>
        </div>
      )}

      {showDel && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={() => { if (!delBusy) setShowDel(false); }}
        >
          <div className="bg-background-50 rounded-2xl w-full max-w-sm p-5" onClick={(e) => e.stopPropagation()}>
            <h3 className="text-base font-semibold text-red-600 flex items-center gap-2">
              <i className="ri-error-warning-line"></i>Delete Account
            </h3>
            <p className="text-sm text-foreground-600 mt-3 leading-relaxed">
              This action cannot be undone. Permanently deletes your account, all recordings, transcripts, summaries, tags, voiceprints, and settings.
            </p>
            <p className="text-xs text-red-500 mt-2">After deletion, this email cannot be re-registered for 3 days.</p>
            <input
              type="password"
              value={delPw}
              onChange={(e) => setDelPw(e.target.value)}
              placeholder="Please enter login password to confirm"
              className="mt-4 w-full h-11 px-3 bg-background-100 border border-background-300 rounded-lg text-sm text-foreground-800 focus:outline-none focus:border-red-400"
            />
            {delErr && <p className="text-xs text-red-500 mt-2">{delErr}</p>}
            <div className="flex gap-2 mt-5">
              <button
                disabled={delBusy || !delPw}
                onClick={() => void doDelete()}
                className="flex-1 h-11 bg-red-600 text-white rounded-lg text-sm font-semibold disabled:opacity-50 cursor-pointer"
              >
                {delBusy ? 'Deleting account...' : 'Confirm Account Deletion'}
              </button>
              <button
                disabled={delBusy}
                onClick={() => setShowDel(false)}
                className="flex-1 h-11 bg-background-100 text-foreground-600 rounded-lg text-sm font-semibold cursor-pointer"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
