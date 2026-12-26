// Languages available for live translation subtitles (source / target). Labels are English names.
export type TransLang =
  | 'en'
  | 'hi'
  | 'hi-Latn'
  | 'mr'
  | 'bn'
  | 'ta'
  | 'te'
  | 'gu'
  | 'kn'
  | 'ml'
  | 'or'
  | 'pa'
  | 'as'
  | 'ur'
  | 'sa'
  | 'ne'
  | 'sd'
  | 'kok'
  | 'ks'
  | 'doi'
  | 'mai'
  | 'mni'
  | 'sat'
  | 'brx'
  | 'zh';

export const TRANS_LANGS: { code: TransLang; label: string }[] = [
  { code: 'en', label: 'English (India)' },
  { code: 'hi', label: 'Hindi' },
  { code: 'hi-Latn', label: 'Hinglish' },
  { code: 'mr', label: 'Marathi' },
  { code: 'bn', label: 'Bengali' },
  { code: 'ta', label: 'Tamil' },
  { code: 'te', label: 'Telugu' },
  { code: 'gu', label: 'Gujarati' },
  { code: 'kn', label: 'Kannada' },
  { code: 'ml', label: 'Malayalam' },
  { code: 'or', label: 'Odia' },
  { code: 'pa', label: 'Punjabi' },
  { code: 'as', label: 'Assamese' },
  { code: 'ur', label: 'Urdu' },
  { code: 'sa', label: 'Sanskrit' },
  { code: 'ne', label: 'Nepali' },
  { code: 'sd', label: 'Sindhi' },
  { code: 'kok', label: 'Konkani' },
  { code: 'ks', label: 'Kashmiri' },
  { code: 'doi', label: 'Dogri' },
  { code: 'mai', label: 'Maithili' },
  { code: 'mni', label: 'Manipuri' },
  { code: 'sat', label: 'Santali' },
  { code: 'brx', label: 'Bodo' },
  { code: 'zh', label: 'Chinese' },
];
