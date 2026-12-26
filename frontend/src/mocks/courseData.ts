// Initial state and default subject tags for Indian universities (AICTE/UGC model curricula).
export interface Tag {
  id: string;
  label: string;
  color: string;
}

export interface MockSession {
  id: string;
  title: string;
  date: string;
  time: string;
  duration: string;
  tags: string[];
  description: string;
  transcription?: string;
  summary?: string;
  keyPoints?: string[];
}

export const courseData = {
  id: '',
  title: '',
  teacher: '',
  semester: '',
  description: '',
};

// Default tags based on Indian model curricula
export const tags: Tag[] = [
  { id: 'tag-nat-1', label: 'Engineering Physics', color: 'accent' },
  { id: 'tag-nat-2', label: 'Physics Laboratory', color: 'primary' },
  { id: 'tag-nat-3', label: 'Programming & Data Structures', color: 'secondary' },
  { id: 'tag-nat-4', label: 'Technical English', color: 'accent' },
  { id: 'tag-nat-5', label: 'Engineering Mathematics I', color: 'primary' },
  { id: 'tag-nat-6', label: 'Engineering Mathematics II', color: 'secondary' },
  { id: 'tag-nat-7', label: 'Basic Electrical Engineering', color: 'accent' },
  { id: 'tag-nat-8', label: 'Constitution of India & Professional Ethics', color: 'primary' },
  { id: 'tag-nat-9', label: 'Environmental Studies', color: 'secondary' },
  { id: 'tag-nat-10', label: 'Digital Electronics', color: 'accent' },
  { id: 'tag-nat-11', label: 'Student Wellness & Life Skills', color: 'primary' },
];

export const sessions: MockSession[] = [];
