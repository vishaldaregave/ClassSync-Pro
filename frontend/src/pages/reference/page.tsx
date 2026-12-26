import { useState, useEffect, useMemo } from 'react';
import BackButton from '@/components/feature/BackButton';
import { useRecords, officialPdfUrl, officialPageUrl, type OfficialSchool } from '@/hooks/useRecords';
import { useT } from '@/lib/i18n';

const CATS: { name: string; icon: string; kws: string[] }[] = [
  { name: 'Mathematics', icon: 'ri-functions', kws: ['math', 'mathematics', 'algebra', 'calculus', 'probability', 'statistics', 'discrete'] },
  { name: 'Physics & Mechanics', icon: 'ri-magic-line', kws: ['physics', 'mechanics', 'quantum', 'thermo', 'electromagnetics'] },
  { name: 'Computer Science', icon: 'ri-code-s-slash-line', kws: ['computer', 'programming', 'data structure', 'algorithm', 'software', 'network'] },
  { name: 'Chemistry', icon: 'ri-flask-line', kws: ['chemistry', 'chemical', 'organic', 'inorganic'] },
  { name: 'Languages & Humanities', icon: 'ri-translate-2', kws: ['english', 'language', 'literature', 'communication', 'hindi'] },
  { name: 'Social Sciences & Management', icon: 'ri-government-line', kws: ['economics', 'management', 'history', 'law', 'constitution', 'ethics', 'psychology'] },
  { name: 'Engineering & Other', icon: 'ri-tools-line', kws: [] },
];

function catOf(courseName: string): string {
  const lower = courseName.toLowerCase();
  for (const cat of CATS) {
    if (cat.kws.some((kw) => lower.includes(kw))) return cat.name;
  }
  return 'Engineering & Other';
}

type Item = OfficialSchool['items'][number];

export default function ReferencePage() {
  const records = useRecords();
  const [schools, setSchools] = useState<OfficialSchool[]>([]);
  const [schoolId, setSchoolId] = useState('');
  const [course, setCourse] = useState('');
  const [loading, setLoading] = useState(true);
  const [pdfLoading, setPdfLoading] = useState(false);
  const t = useT();

  useEffect(() => {
    void records.listSchools().then((r) => {
      const list = r.schools || [];
      setSchools(list);
      if (list.length) {
        setSchoolId(list[0].id);
        if (list[0].items.length) setCourse(list[0].items[0].course);
      }
    }).catch(() => {}).finally(() => setLoading(false));
    // eslint-disable-next-line
  }, []);

  const school = useMemo(() => schools.find((s) => s.id === schoolId) || null, [schools, schoolId]);
  const item: Item | undefined = useMemo(
    () => school?.items.find((i) => i.course === course),
    [school, course]
  );

  // Switch school: auto-select that school's first course (if the current course doesn't belong to it)
  useEffect(() => {
    if (!school) return;
    if (!school.items.some((i) => i.course === course)) {
      setCourse(school.items[0]?.course || '');
    }
    // eslint-disable-next-line
  }, [schoolId]);

  useEffect(() => { if (item) setPdfLoading(true); }, [schoolId, course]);

  const grouped = useMemo(() => {
    const items = school?.items || [];
    const g = new Map<string, Item[]>();
    CATS.forEach((c) => g.set(c.name, []));
    items.forEach((it) => g.get(catOf(it.course))!.push(it));
    return CATS.map((c) => ({ ...c, list: g.get(c.name) || [] })).filter((c) => c.list.length);
  }, [school]);

  const isPage = item?.kind === 'page';
  const pdfSrc = item ? (isPage ? officialPageUrl(schoolId, course) : officialPdfUrl(schoolId, course)) : '';

  return (
    <div className="min-h-screen bg-background-100">
      <nav className="sticky top-0 z-30 bg-background-50/95 backdrop-blur-sm border-b border-background-200">
        <div className="flex items-center gap-3 h-14 px-6 max-w-7xl mx-auto">
          <BackButton className="w-8 h-8 flex items-center justify-center rounded-lg hover:bg-background-100 text-foreground-500 cursor-pointer">
            <i className="ri-arrow-left-line"></i>
          </BackButton>
          <h1 className="text-sm font-semibold text-foreground-900 flex items-center gap-2">
            <i className="ri-book-read-line text-accent-500"></i>
            {t('reference_material_syllabi_and_official_spec')}
          </h1>
          <span className="text-xs text-foreground-400">
            {t('read-only_official_syllabi_and_exam_topics_fr')}
          </span>
        </div>
      </nav>

      <div className="max-w-7xl mx-auto px-6 py-6 flex gap-6 items-start">
        {/* Left: school list + course list */}
        <aside className="w-80 flex-shrink-0 space-y-4">
          <div className="bg-background-50 border border-background-200 rounded-2xl p-4">
            <div className="text-xs font-semibold text-foreground-500 mb-2">{t('select_institution')}</div>
            <div className="space-y-1">
              {schools.map((s) => (
                <button
                  key={s.id}
                  onClick={() => setSchoolId(s.id)}
                  className={`w-full text-left px-3 py-2 rounded-xl text-xs font-medium transition-colors cursor-pointer flex items-center justify-between ${
                    schoolId === s.id ? 'bg-accent-50 text-accent-700 font-semibold' : 'text-foreground-700 hover:bg-background-100'
                  }`}
                >
                  <span>{s.name}</span>
                  <span className="text-[10px] text-foreground-300 tabular-nums">{s.items?.length || 0}</span>
                </button>
              ))}
            </div>
          </div>

          <div className="bg-background-50 border border-background-200 rounded-2xl p-4">
            <div className="text-xs font-semibold text-foreground-500 mb-2">{t('courses')}</div>
            {loading ? (
              <p className="text-xs text-foreground-400 py-4 text-center">{t('loading')}</p>
            ) : grouped.length ? (
              <div className="space-y-3 max-h-[60vh] overflow-y-auto pr-1">
                {grouped.map((g) => (
                  <div key={g.name}>
                    <div className="flex items-center gap-1.5 text-[11px] font-semibold text-foreground-400 px-2 py-1">
                      <i className={`${g.icon} text-accent-500`}></i>
                      <span>{g.name}</span>
                    </div>
                    <div className="space-y-0.5 mt-0.5">
                      {g.list.map((it) => (
                        <button
                          key={it.course}
                          onClick={() => setCourse(it.course)}
                          className={`w-full text-left px-3 py-1.5 rounded-lg text-xs transition-colors cursor-pointer flex items-center justify-between ${
                            course === it.course ? 'bg-accent-500 text-white font-medium' : 'text-foreground-700 hover:bg-background-100'
                          }`}
                        >
                          <span className="truncate">{it.course}</span>
                          <span className="text-[10px] opacity-70 ml-2 flex-shrink-0">{it.kind === 'page' ? 'HTML' : 'PDF'}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-foreground-400 py-4 text-center">{t('no_courses_available')}</p>
            )}
          </div>
        </aside>

        {/* Right: PDF / Page preview */}
        <div className="flex-1 min-w-0 bg-background-50 border border-background-200 rounded-2xl p-4 min-h-[80vh] flex flex-col">
          {item ? (
            <div className="flex-1 flex flex-col">
              <div className="flex items-center justify-between pb-3 mb-3 border-b border-background-200">
                <div>
                  <h2 className="text-base font-bold text-foreground-900">{item.course}</h2>
                  <p className="text-xs text-foreground-400 mt-0.5">{school?.name} · {item.kind === 'page' ? t('web_syllabus') : t('official_pdf')}</p>
                </div>
                <a
                  href={pdfSrc}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-accent-50 text-accent-700 hover:bg-accent-100 text-xs font-semibold transition-colors"
                >
                  <i className="ri-external-link-line"></i>
                  {isPage ? t('open_original_page') : t('open_in_new_tab')}
                </a>
              </div>
              <div className="flex-1 relative bg-background-100 rounded-xl overflow-hidden min-h-[600px]">
                {pdfLoading && (
                  <div className="absolute inset-0 flex items-center justify-center bg-background-50/80 backdrop-blur-sm z-10 text-xs text-foreground-400">
                    <i className="ri-loader-4-line animate-spin mr-1.5"></i>
                    {t('loading_document')}
                  </div>
                )}
                <iframe
                  title={item.course}
                  src={pdfSrc}
                  onLoad={() => setPdfLoading(false)}
                  className="w-full h-full border-0"
                />
              </div>
              <p className="text-[11px] text-foreground-300 text-center mt-2">{t('if_it_stays_blank_for_a_while_the_school_s_ma')}{isPage ? t('open_original_page') : t('open_in_new_tab')}{t('or_source_page')}</p>
            </div>
          ) : (
            <p className="text-sm text-foreground-400 py-24 text-center">{t('no_course_syllabi_have_been_collected_for_thi')}</p>
          )}
        </div>
      </div>
    </div>
  );
}
