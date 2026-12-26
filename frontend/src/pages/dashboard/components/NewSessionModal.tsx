import { useState, useEffect } from 'react';
import Modal from '@/components/base/Modal';
import Select from '@/components/base/Select';
import { tags as allTags } from '@/mocks/courseData';
import TagBadge from '@/components/base/TagBadge';
import { useT } from '@/lib/i18n';

interface NewSessionModalProps {
  isOpen: boolean;
  onClose: () => void;
  preselectedDate: string;
  dateLocked?: boolean;
  onConfirm: (data: { title: string; date: string; time: string; duration: string; tags: string[]; description: string }) => void;
}

export default function NewSessionModal({ isOpen, onClose, preselectedDate, dateLocked = false, onConfirm }: NewSessionModalProps) {
  const t = useT();
  const [title, setTitle] = useState('');
  const [date, setDate] = useState(preselectedDate);
  const [timeHour, setTimeHour] = useState('08');
  const [timeMinute, setTimeMinute] = useState('30');
  const [durationHours, setDurationHours] = useState('1');
  const [durationMinutes, setDurationMinutes] = useState('30');
  const [description, setDescription] = useState('');
  const [selectedTags, setSelectedTags] = useState<string[]>([]);

  useEffect(() => {
    if (isOpen) {
      setDate(preselectedDate);
      setTitle('');
      setDescription('');
      setSelectedTags([]);
      setTimeHour('08');
      setTimeMinute('30');
      setDurationHours('1');
      setDurationMinutes('30');
    }
  }, [isOpen, preselectedDate]);

  const toggleTag = (tagId: string) => {
    if (selectedTags.includes(tagId)) {
      setSelectedTags(selectedTags.filter((t) => t !== tagId));
    } else {
      setSelectedTags([...selectedTags, tagId]);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !date) return;
    const time = `${timeHour}:${timeMinute}`;
    const duration = `${durationHours}h ${durationMinutes}m`;
    onConfirm({ title: title.trim(), date, time, duration, tags: selectedTags, description: description.trim() });
    onClose();
  };

  const handleClose = () => {
    onClose();
  };

  return (
    <Modal isOpen={isOpen} onClose={handleClose} title={t('new_session_record')} width="max-w-md">
      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('session_title')}</label>
          <input
            type="text"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={t('e_g_lecture_8_graph_traversal_algorithms')}
            className="w-full px-3 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-800 placeholder:text-foreground-300 focus:outline-none focus:border-accent-400 focus:ring-2 focus:ring-accent-100 transition-all"
            required
            autoFocus
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('date')}</label>
          {dateLocked && date ? (
            <div className="w-full px-3 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-700 font-medium flex items-center gap-2">
              <div className="w-4 h-4 flex items-center justify-center">
                <i className="ri-calendar-line text-accent-500 text-sm"></i>
              </div>
              {date}
            </div>
          ) : (
            <input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className="w-full px-3 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-800 focus:outline-none focus:border-accent-400 focus:ring-2 focus:ring-accent-100 transition-all"
              required
            />
          )}
        </div>

        <div>
          <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('class_time')}</label>
          <div className="flex items-center gap-2">
            <Select
              variant="block" className="flex-1"
              value={timeHour} onChange={setTimeHour}
              options={['08', '09', '10', '13', '14', '15', '16', '18', '19'].map((h) => ({ value: h, label: `${h}:00` }))}
            />
            <span className="text-foreground-400 text-sm">—</span>
            <Select
              variant="block" className="flex-1"
              value={timeMinute} onChange={setTimeMinute}
              options={['00', '15', '30', '45'].map((m) => ({ value: m, label: `:${m}` }))}
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('estimated_duration')}</label>
          <div className="flex items-center gap-2">
            <Select
              variant="block" className="flex-1"
              value={durationHours} onChange={setDurationHours}
              options={['0', '1', '2', '3'].map((h) => ({ value: h, label: t('h_h', { h }) }))}
            />
            <Select
              variant="block" className="flex-1"
              value={durationMinutes} onChange={setDurationMinutes}
              options={['00', '15', '30', '45'].map((m) => ({ value: m, label: t('m_min', { m }) }))}
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-foreground-600 mb-1.5">{t('brief_description')}</label>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={t('e_g_dijkstra_s_algorithm_heap_optimization')}
            className="w-full px-3 py-2.5 bg-background-100 border border-background-200 rounded-lg text-sm text-foreground-800 placeholder:text-foreground-300 focus:outline-none focus:border-accent-400 focus:ring-2 focus:ring-accent-100 transition-all"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-foreground-600 mb-2">{t('chapter_tags')}</label>
          <div className="flex flex-wrap gap-2">
            {allTags.map((tag) => (
              <TagBadge
                key={tag.id}
                label={tag.label}
                active={selectedTags.includes(tag.id)}
                onClick={() => toggleTag(tag.id)}
                color="accent"
                size="sm"
              />
            ))}
          </div>
        </div>

        <div className="flex items-center gap-3 pt-2">
          <button
            type="button"
            onClick={handleClose}
            className="flex-1 py-2.5 bg-background-100 text-foreground-600 rounded-lg text-sm font-medium hover:bg-background-200 transition-colors cursor-pointer whitespace-nowrap"
          >
            {t('common.cancel')}
          </button>
          <button
            type="submit"
            className="flex-1 py-2.5 bg-accent-500 text-background-50 rounded-lg text-sm font-semibold hover:bg-accent-600 transition-colors cursor-pointer whitespace-nowrap"
          >
            {t('create_session')}
          </button>
        </div>
      </form>
    </Modal>
  );
}