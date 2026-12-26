/**
 * Glossary and correction table for a course.
 * Glossary = hotwords used during recognition (calculus and physics terms are entirely different and shouldn't share one list).
 * Correction table = fixed errors like 'Greens Company -> Greens Theorem', replaced immediately after recognition.
 */
import { useEffect, useState } from 'react';
import Modal from '@/components/base/Modal';
import type { Correction, Course } from '@/hooks/useLibrary';
import { useT } from '@/lib/i18n';

interface CoursePanelProps {
  course: Course | null;
  isOpen: boolean;
  onClose: () => void;
  onSave: (id: string, patch: { name?: string; hotwords?: string; corrections?: Correction[] }) => Promise<Course>;
}

export default function CoursePanel({ course, isOpen, onClose, onSave }: CoursePanelProps) {
  const t = useT();
  const [name, setName] = useState('');
  const [hotwords, setHotwords] = useState('');
  const [rules, setRules] = useState<Correction[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!course) return;
    setName(course.name);
    setHotwords(course.hotwords || '');
    setRules(course.corrections || []);
    setError('');
  }, [course]);

  const save = async () => {
    if (!course) return;
    setBusy(true);
    setError('');
    try {
      await onSave(course.id, {
        name: name.trim() || course.name,
        hotwords: hotwords.trim(),
        corrections: rules.filter((r) => r.from.trim()),
      });
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} title={t('course_settings')} width="max-w-2xl">
      <div className="space-y-5">
        <label className="block">
          <span className="text-xs font-semibold text-foreground-600">{t('course_name_1')}</span>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            className="mt-1.5 w-full text-sm px-3 py-2 rounded-lg border border-background-200 bg-background-50"
          />
        </label>

        <label className="block">
          <span className="text-xs font-semibold text-foreground-600">{t('glossary')}</span>
          <p className="text-xs text-foreground-400 mt-1">
            {t('space-separated_recognition_will_favor_these_')}
          </p>
          <textarea
            value={hotwords}
            onChange={(e) => setHotwords(e.target.value)}
            rows={3}
            placeholder={t('green_s_formula_gauss_s_formula_divergence_cu')}
            className="mt-1.5 w-full text-sm px-3 py-2 rounded-lg border border-background-200 bg-background-50"
          />
        </label>

        <div>
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-600">{t('common_typo_corrections')}</span>
            <button
              onClick={() => setRules((r) => [...r, { from: '', to: '', enabled: true }])}
              className="text-xs text-accent-600 hover:text-accent-700 cursor-pointer"
            >
              <i className="ri-add-line mr-0.5"></i>{t('add_one')}
            </button>
          </div>
          <p className="text-xs text-foreground-400 mt-1">{t('replaced_right_after_recognition_documents_an')}</p>

          <div className="mt-2 space-y-2">
            {rules.length === 0 && (
              <p className="text-xs text-foreground-300 py-3 text-center">{t('no_correction_rules_yet')}</p>
            )}
            {rules.map((r, i) => (
              <div key={i} className="flex items-center gap-2">
                <input
                  value={r.from}
                  onChange={(e) =>
                    setRules((rs) => rs.map((x, j) => (j === i ? { ...x, from: e.target.value } : x)))
                  }
                  placeholder={t('misheard_as')}
                  className="flex-1 text-sm px-2.5 py-1.5 rounded border border-background-200 bg-background-50"
                />
                <i className="ri-arrow-right-line text-foreground-400"></i>
                <input
                  value={r.to}
                  onChange={(e) =>
                    setRules((rs) => rs.map((x, j) => (j === i ? { ...x, to: e.target.value } : x)))
                  }
                  placeholder={t('should_be')}
                  className="flex-1 text-sm px-2.5 py-1.5 rounded border border-background-200 bg-background-50"
                />
                <label className="flex items-center gap-1 text-xs text-foreground-500 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={r.enabled}
                    onChange={(e) =>
                      setRules((rs) => rs.map((x, j) => (j === i ? { ...x, enabled: e.target.checked } : x)))
                    }
                    className="cursor-pointer"
                  />
                  {t('enabled')}
                </label>
                <button
                  onClick={() => setRules((rs) => rs.filter((_, j) => j !== i))}
                  className="w-7 h-7 flex items-center justify-center rounded hover:bg-background-100 text-foreground-400 cursor-pointer"
                >
                  <i className="ri-delete-bin-line"></i>
                </button>
              </div>
            ))}
          </div>
        </div>

        {error && <p className="text-xs text-red-600">{error}</p>}

        <div className="flex justify-end gap-2 pt-2">
          <button
            onClick={onClose}
            className="px-4 py-2 bg-background-100 text-foreground-600 rounded-full text-sm cursor-pointer"
          >
            {t('common.cancel')}
          </button>
          <button
            onClick={() => void save()}
            disabled={busy}
            className="px-5 py-2 bg-primary-500 text-background-50 rounded-full text-sm font-semibold cursor-pointer disabled:opacity-50"
          >
            {busy ? t('saving') : t('common.save')}
          </button>
        </div>
      </div>
    </Modal>
  );
}
