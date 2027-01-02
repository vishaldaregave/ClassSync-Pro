/**
 * App settings. Tied to the account and stored on the server (/api/settings); localStorage is only a local cache.
 */
import { SERVICE_ORIGIN, getToken } from '@/hooks/useLiveCaption';
import {
  DEFAULT_TRANSLATION_SOURCE,
  DEFAULT_TRANSLATION_TARGET,
  TRANS_SOURCE_LANGS,
  TRANS_TARGET_LANGS,
  type TransLang,
} from '@/lib/translateLangs';

export type ASRModelType =
  | 'auto'
  | 'whisper'
  | 'deepgram';

export interface AppSettings {
  aiCorrect: boolean;                                  // AI real-time correction on by default
  smartSeg: boolean;                                   // AI smart sentence segmentation on by default
  translateFrom: TransLang;                            // Live translation: source language. Off when from === to.
  translateTo: TransLang;                              // Live translation: target language.
  model: ASRModelType;                                 // Default recognition model
  sensitivity: 'std' | 'high' | 'max';                 // Default pickup sensitivity
  device: 'auto' | 'browser' | 'browser-system';       // Default audio source
  toWord: boolean;                                     // Write to Word while recording
  autoSummary: boolean;                                // Auto-generate a summary after recording ends
  materialMode: 'manual' | 'auto';
  calendarColor: 'course' | 'credits';
  importTagSimilar: boolean;
  importTagNew: boolean;
  transOffV2?: boolean;
}

export const DEFAULT_SETTINGS: AppSettings = {
  aiCorrect: false,
  smartSeg: true,
  translateFrom: 'en',
  translateTo: 'en',
  model: 'auto',
  sensitivity: 'high',
  device: 'auto',
  toWord: false,
  autoSummary: true,
  materialMode: 'manual',
  calendarColor: 'course',
  importTagSimilar: true,
  importTagNew: true,
  transOffV2: true,
};

const KEY = 'lc_settings_v1';

function migrateTranslationSettings(settings: AppSettings): AppSettings {
  if (!TRANS_SOURCE_LANGS.some((language) => language.code === settings.translateFrom && language.validated)) {
    settings.translateFrom = DEFAULT_TRANSLATION_SOURCE;
  }
  if (!TRANS_TARGET_LANGS.some((language) => language.code === settings.translateTo && language.validated)) {
    settings.translateTo = DEFAULT_TRANSLATION_TARGET;
  }
  return settings;
}

export function loadSettings(): AppSettings {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return { ...DEFAULT_SETTINGS };
    const s = JSON.parse(raw) as Partial<AppSettings>;
    const merged = { ...DEFAULT_SETTINGS, ...s };
    // Legacy models or uninstalled local models fallback to whisper
    if (!merged.model || !['auto', 'whisper', 'deepgram'].includes(merged.model)) {
      merged.model = 'whisper';
    }
    const migrated = migrateTranslationSettings(merged);
    if (migrated.translateFrom !== s.translateFrom || migrated.translateTo !== s.translateTo) {
      try {
        localStorage.setItem(KEY, JSON.stringify(migrated));
      } catch {}
    }
    return migrated;
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

let lastToken = '';
let saveTimer: ReturnType<typeof setTimeout> | null = null;

function pushSettings() {
  const t = getToken();
  if (!t) return;
  if (saveTimer) clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    fetch(SERVICE_ORIGIN + '/api/settings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Token': t },
      body: JSON.stringify({ settings: loadSettings() }),
    }).catch(() => {});
  }, 400);
}

export function saveSettings(patch: Partial<AppSettings>): AppSettings {
  const next = { ...loadSettings(), ...patch };
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {}
  pushSettings();
  return next;
}

/** Pull settings from the server and merge into localStorage */
export async function syncSettings(): Promise<AppSettings> {
  const t = getToken();
  if (!t) return loadSettings();
  try {
    const r = await fetch(SERVICE_ORIGIN + '/api/settings', {
      headers: { 'X-Token': t },
    });
    if (!r.ok) return loadSettings();
    const j = await r.json();
    const remote = (j.settings || {}) as Partial<AppSettings>;
    const local = loadSettings();
    // Server wins if set, but local defaults fill gaps
    const merged: AppSettings = { ...local, ...remote };
    if (!merged.model || !['auto', 'whisper', 'deepgram'].includes(merged.model)) {
      merged.model = 'whisper';
    }
    migrateTranslationSettings(merged);
    try {
      localStorage.setItem(KEY, JSON.stringify(merged));
    } catch {}
    return merged;
  } catch {
    return loadSettings();
  }
}

export async function hydrateSettingsFromServer() {
  return syncSettings();
}

export function clearSettingsForLogout() {
  lastToken = '';
  localStorage.setItem(KEY, JSON.stringify({ ...DEFAULT_SETTINGS }));
}
