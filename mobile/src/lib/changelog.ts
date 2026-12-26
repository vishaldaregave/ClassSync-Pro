// Recent user-facing updates, shown in the profile page's "What's New". Newest first.
export interface Release {
  date: string;
  items: string[];
}

export const CHANGELOG: Release[] = [
  {
    date: '2026-08-11',
    items: [
      'Added Multilingual recognition: support for Indian and international languages with live translation to English, Hindi, and more',
      'Record page added translation "Transcript ⇄ Translation" swap toggle for bi-directional live display',
      'Calendar drilldown: Year → Month → Day view with direct navigation to lecture session details',
    ],
  },
];
