/**
 * Export a real .docx (Office Open XML) via the `docx` library — opens correctly in Word, Pages,
 * Google Docs, WPS, etc. (The old approach saved HTML as .doc, which non-Word apps show as raw markup.)
 * The library is lazy-loaded so it stays out of the main bundle.
 */
import { latexToPlain } from './mathText';

export interface WordLine {
  ts: string;
  speaker: string;
  text: string;
  kind?: 'key' | 'define' | null;
}

export interface WordQuestion {
  type: string;
  question: string;
  answer: string;
  point?: string;
}

export interface WordDoc {
  title: string;
  subtitle?: string;
  summary?: string;
  keyPoints?: string[];
  corrections?: string[];
  lines?: WordLine[];
  questions?: WordQuestion[];   // mock exam paper
}

const ACCENT = '4F46E5';   // indigo (hex, no '#')

// Render LaTeX-ish math to readable plain text (Word can't run KaTeX), and put each MC choice on its own line.
const plain = latexToPlain;
const splitChoicesText = (s: string) =>
  latexToPlain(s).replace(/\s*([A-D][.)])\s*/g, (_m, g) => `\n${g} `).replace(/^\n/, '');

const parseCorr = (c: string): [string, string] | null => {
  const m = (c || '').match(/(?:misheard|heard)\s*["\'\u201c\u201d]*(.+?)["\'\u201c\u201d]*\s*(?:should be|as)\s*["\'\u201c\u201d]*(.+?)(?:["\'\u201c\u201d]|[;,\.\n]|$)/i);
  if (!m) return null;
  const clean = (x: string) => x.trim().replace(/^[\"'\u201c\u201d\s]+|[\"'\u201c\u201d.,;\s]+$/g, '').trim();
  const a = clean(m[1]), b = clean(m[2]);
  return a && b && a !== b ? [a, b] : null;
};

export async function exportWord(doc: WordDoc): Promise<void> {
  const { Document, Packer, Paragraph, TextRun, BorderStyle, AlignmentType } = await import('docx');

  const heading = (title: string) =>
    new Paragraph({
      spacing: { before: 340, after: 120 },
      border: { left: { style: BorderStyle.SINGLE, size: 24, space: 8, color: ACCENT } },
      children: [new TextRun({ text: title, bold: true, size: 26, color: '1F2937' })],
    });

  const children = [] as InstanceType<typeof Paragraph>[];

  // cover: title + subtitle with an accent underline
  children.push(new Paragraph({
    spacing: { after: 80 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 18, space: 6, color: ACCENT } },
    children: [new TextRun({ text: doc.title || 'Course', bold: true, size: 40, color: '111827' })],
  }));
  if (doc.subtitle) {
    children.push(new Paragraph({ spacing: { after: 120 }, children: [new TextRun({ text: doc.subtitle, size: 18, color: '6B7280' })] }));
  }

  if (doc.summary && doc.summary.trim()) {
    children.push(heading('Lecture Summary'));
    children.push(new Paragraph({
      spacing: { after: 120, line: 340, lineRule: 'auto' },
      shading: { type: 'clear', fill: 'F5F6FF', color: 'auto' },
      children: [new TextRun({ text: doc.summary, size: 23, color: '374151' })],
    }));
  }

  const pts = (doc.keyPoints ?? []).map((s) => (s ?? '').trim()).filter((s, i, a) => s && a.indexOf(s) === i);
  if (pts.length) {
    children.push(heading('Key Concepts'));
    pts.forEach((p, i) => children.push(new Paragraph({
      spacing: { after: 70, line: 300, lineRule: 'auto' },
      children: [
        new TextRun({ text: `${i + 1}.  `, bold: true, size: 22, color: ACCENT }),
        new TextRun({ text: p, size: 22, color: '374151' }),
      ],
    })));
  }

  const corr = (doc.corrections ?? []).map(parseCorr).filter(Boolean) as [string, string][];
  if (corr.length) {
    children.push(heading('Phonetic Corrections (Reference)'));
    corr.forEach(([a, b]) => children.push(new Paragraph({
      spacing: { after: 40 },
      children: [
        new TextRun({ text: a, strike: true, size: 21, color: 'B45309' }),
        new TextRun({ text: '  →  ', size: 21, color: '92400E' }),
        new TextRun({ text: b, bold: true, size: 21, color: '92400E' }),
      ],
    })));
  }

  const questions = doc.questions ?? [];
  if (questions.length) {
    // The exam paper: numbered questions first...
    children.push(heading('Practice Quiz'));
    questions.forEach((q, i) => {
      const qLines = splitChoicesText(q.question).split('\n');
      const runs = [
        new TextRun({ text: `${i + 1}.  `, bold: true, size: 22, color: ACCENT }),
        new TextRun({ text: q.type ? `[${q.type}] ` : '', size: 18, color: '9CA3AF' }),
        new TextRun({ text: qLines[0] ?? '', size: 22, color: '1F2937' }),
        ...qLines.slice(1).map((ln) => new TextRun({ text: ln, size: 22, color: '374151', break: 1 })),
      ];
      children.push(new Paragraph({ spacing: { after: 220, line: 340, lineRule: 'auto' }, children: runs }));
    });
    // ...then the answer key, so the paper can actually be attempted before checking.
    children.push(heading('Answer Key'));
    questions.forEach((q, i) => children.push(new Paragraph({
      spacing: { after: 90, line: 300, lineRule: 'auto' },
      children: [
        new TextRun({ text: `${i + 1}.  `, bold: true, size: 21, color: ACCENT }),
        new TextRun({ text: plain(q.answer), size: 21, color: '374151' }),
        ...(q.point ? [new TextRun({ text: `  (Exam Point:${plain(q.point)})`, size: 18, color: '9CA3AF' })] : []),
      ],
    })));
  }

  const lines = doc.lines ?? [];
  if (lines.length) {
    children.push(heading('Full Lecture Transcript'));
    lines.forEach((l) => {
      const runs = [
        new TextRun({ text: `${l.ts} `, size: 17, color: '9CA3AF' }),
        new TextRun({ text: `${l.speaker}  `, bold: true, size: 18, color: ACCENT }),
        new TextRun({
          text: l.text,
          size: 21,
          color: '1F2937',
          highlight: l.kind === 'key' ? 'yellow' : l.kind === 'define' ? 'green' : undefined,
        }),
      ];
      children.push(new Paragraph({ spacing: { after: 80, line: 300, lineRule: 'auto' }, children: runs }));
    });
  }

  children.push(new Paragraph({
    spacing: { before: 280 },
    alignment: AlignmentType.CENTER,
    border: { top: { style: BorderStyle.SINGLE, size: 6, space: 6, color: 'E5E7EB' } },
    children: [new TextRun({ text: 'Generated automatically by ClassSync', size: 16, color: '9CA3AF' })],
  }));

  const file = new Document({
    sections: [{
      properties: { page: { margin: { top: 1247, bottom: 1247, left: 1134, right: 1134 } } },
      children,
    }],
  });

  const blob = await Packer.toBlob(file);
  const name = (doc.title || 'Course').replace(/[\\/:*?"<>|]/g, '_');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = `${name}.docx`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
