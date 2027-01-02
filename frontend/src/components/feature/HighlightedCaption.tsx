export interface CaptionSpan {
  start: number;
  end: number;
  text: string;
  reason: string;
  category?: string;
  score?: number;
}

export default function HighlightedCaption({ text, spans }: { text: string; spans?: CaptionSpan[] }) {
  const chars = Array.from(text);
  let offset = 0;
  const fragments = [];
  for (const span of spans ?? []) {
    if (span.start < offset || span.end <= span.start || chars.slice(span.start, span.end).join('') !== span.text) continue;
    const category = span.category?.replaceAll('_', ' ');
    fragments.push(chars.slice(offset, span.start).join(''), (
      <mark key={span.start} title={category} className="bg-amber-100 text-slate-950 underline">{span.text}</mark>
    ));
    offset = span.end;
  }
  return <>{fragments}{chars.slice(offset).join('')}</>;
}
