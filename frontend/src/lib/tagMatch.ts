/**
 * Small utility for auto-tagging courses on import: normalize the course name + find a similar existing tag.
 * The normalization approach matches dashboard's baseName (strip "Lecture/Class/Session N" and "parenthesized numbers"),
 * then additionally strips parenthesized content, trailing A/B/C, Section A/B, Roman numerals, and other section/volume markers.
 */
import type { Tag } from '@/hooks/useTagsStore';

export function normalizeCourse(name: string): string {
  return (name || '')
    .toLowerCase()
    .trim()
    .replace(/\s*[\u7b2c]\s*\d+\s*[\u8bb2\u8bfe\u8282]\s*$/g, '')       // Trailing "Lecture/Class/Session N"
    .replace(/\([^)]*\)/g, '')                 // Parentheses and their content
    .replace(/\s*\(\s*\d+\s*\)\s*$/g, '')        // Trailing parenthesized number (fallback)
    .replace(/\s*[abc\u2170-\u2174]\s*$/g, '')   // Trailing section/volume markers
    .replace(/\s+/g, '')                              // Remove all whitespace
    .trim();
}

/**
 * Returns an existing tag similar to the course name: exactly equal after normalization,
 * or one contains the other and the contained string's length is ≥ 2 (case-insensitive). Returns null if none found.
 */
export function findSimilarTag(courseName: string, tags: Tag[]): Tag | null {
  const c = normalizeCourse(courseName);
  if (!c) return null;
  for (const t of tags) {
    const l = normalizeCourse(t.label);
    if (!l) continue;
    if (l === c) return t;
    if (l.includes(c) && c.length >= 2) return t;
    if (c.includes(l) && l.length >= 2) return t;
  }
  return null;
}
