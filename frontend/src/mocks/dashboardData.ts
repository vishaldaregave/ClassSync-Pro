// Dashboard statistics and quick action presets in clean English.
export const dashboardStats = {
  totalCourses: 0,
  totalRecordingMinutes: 0,
  totalSummaries: 0,
  totalSharedStudents: 0,
  weeklyActivity: [
    { day: 'Mon', recordings: 0, summaries: 0 },
    { day: 'Tue', recordings: 0, summaries: 0 },
    { day: 'Wed', recordings: 0, summaries: 0 },
    { day: 'Thu', recordings: 0, summaries: 0 },
    { day: 'Fri', recordings: 0, summaries: 0 },
    { day: 'Sat', recordings: 0, summaries: 0 },
    { day: 'Sun', recordings: 0, summaries: 0 },
  ],
  tagDistribution: [] as { tag: string; count: number; color: string }[],
  recentSessions: [] as { id: string; title: string; date: string; duration: string; summary: string; tags: string[] }[],
};

export const quickActions = [
  { id: 'record', label: 'Start Recording', icon: 'ri-mic-line', description: 'Record a new class', color: 'accent', link: '/course?new=1' },
  { id: 'history', label: 'History Records', icon: 'ri-history-line', description: 'View all lectures', color: 'primary', link: '/course?tab=history' },
  { id: 'summary', label: 'AI Summary', icon: 'ri-magic-line', description: 'Smart summary generation', color: 'accent', link: '/course?tab=summary' },
  { id: 'share', label: 'Share Management', icon: 'ri-share-line', description: 'Access settings', color: 'secondary', link: '/course?tab=history&share=1' },
  { id: 'export', label: 'Batch Export', icon: 'ri-file-pdf-2-line', description: 'Export PDF', color: 'secondary', link: '/course?tab=history' },
  { id: 'tags', label: 'Manage Tags', icon: 'ri-price-tag-3-line', description: 'Add / edit tags', color: 'primary', link: '/tags' },
];
