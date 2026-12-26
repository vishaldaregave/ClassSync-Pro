/**
 * UI internationalization for ClassSync.
 * Default language: English ('en').
 *
 * Semantic keys are stored in `locales/en.json`.
 */
import { useSyncExternalStore } from 'react';
import enLocale from '../locales/en.json';
import { EN } from './i18n.en';

export type Lang = 'en';
export const LANGS: { value: Lang; label: string }[] = [
  { value: 'en', label: 'English' },
];

const LANG_KEY = 'ui_lang';

let lang: Lang = 'en';
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

export function getLang(): Lang {
  return lang;
}

export function setLang(l: Lang): void {
  if (l === lang) return;
  lang = 'en';
  try { localStorage.setItem(LANG_KEY, 'en'); } catch { /* ignore */ }
  emit();
}

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  return () => { listeners.delete(cb); };
}

/** Subscribe a component to language changes; returns the current language. */
export function useLang(): Lang {
  return useSyncExternalStore(subscribe, getLang, getLang);
}

function interpolate(str: string, vars?: Record<string, string | number>): string {
  if (!vars) return str;
  return str.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m));
}

const enMap = enLocale as Record<string, string>;

/**
 * Translate a semantic key to the current language.
 */
export function t(key: string, vars?: Record<string, string | number>, ctx?: string): string {
  const direct = enMap[key];
  if (direct !== undefined) return interpolate(direct, vars);
  const contextKey = ctx ? `${key}@@${ctx}` : key;
  const legacy = EN[contextKey] ?? EN[key];
  if (legacy !== undefined) return interpolate(legacy, vars);
  return interpolate(key, vars);
}

/**
 * Hook form for components: subscribes to language changes and returns `t`.
 */
export function useT(): typeof t {
  useLang();
  return t;
}
