import catalog from '../../../shared/translation_languages.json';

export type TransLang =
  | 'en' | 'hi' | 'hi-Latn' | 'mr' | 'bn' | 'ta' | 'te' | 'gu' | 'kn'
  | 'ml' | 'or' | 'pa' | 'as' | 'ur' | 'sa' | 'ne' | 'sd' | 'kok'
  | 'ks' | 'doi' | 'mai' | 'mni' | 'sat' | 'brx' | 'zh' | 'auto';

export const TRANS_LANGS = catalog.languages.map((language) => ({
  code: language.code as TransLang,
  label: language.validated ? language.label : `${language.label} (not available yet)`,
  validated: language.validated,
}));

export const TRANS_SOURCE_LANGS = [
  {
    code: catalog.mixedSource.code as TransLang,
    label: catalog.mixedSource.label,
    validated: true,
  },
  ...TRANS_LANGS,
];

export const TRANS_TARGET_LANGS = TRANS_LANGS;
export const DEFAULT_TRANSLATION_SOURCE = catalog.defaultSource as TransLang;
export const DEFAULT_TRANSLATION_TARGET = catalog.defaultTarget as TransLang;
