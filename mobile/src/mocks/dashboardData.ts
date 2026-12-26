export const dashboardStats = {
  totalCourses: 8,
  totalRecordingMinutes: 642,
  totalSummaries: 35,
  totalSharedStudents: 127,
  weeklyActivity: [
    { day: 'Mon', recordings: 3, summaries: 5 },
    { day: 'Tue', recordings: 5, summaries: 8 },
    { day: 'Wed', recordings: 4, summaries: 6 },
    { day: 'Thu', recordings: 6, summaries: 9 },
    { day: 'Fri', recordings: 4, summaries: 7 },
    { day: 'Sat', recordings: 1, summaries: 2 },
    { day: 'Sun', recordings: 0, summaries: 1 },
  ],
  tagDistribution: [
    { tag: 'Introduction', count: 3, color: 'accent' },
    { tag: 'Linear Lists', count: 8, color: 'accent' },
    { tag: 'Stacks & Queues', count: 7, color: 'accent' },
    { tag: 'Trees & Binary Trees', count: 9, color: 'primary' },
    { tag: 'Graphs', count: 4, color: 'accent' },
    { tag: 'Search Algorithms', count: 3, color: 'secondary' },
    { tag: 'Sorting Algorithms', count: 5, color: 'secondary' },
  ],
  recentSessions: [
    { id: 'session-007', title: 'Lecture 7: Balanced Binary Trees & AVL Trees', date: '2026-10-27', duration: '1h 38m', summary: 'In-depth explanation of self-balancing binary search trees and AVL rotations...', tags: ['Trees & Binary Trees'] },
    { id: 'session-006', title: 'Lecture 6: Binary Tree Traversals & BST', date: '2026-10-20', duration: '1h 45m', summary: 'Pre-order, in-order, post-order traversals and binary search tree properties...', tags: ['Trees & Binary Trees'] },
    { id: 'session-005', title: 'Lecture 5: Queues and Breadth-First Search', date: '2026-10-13', duration: '1h 30m', summary: 'Queue FIFO principles and BFS graph search applications...', tags: ['Stacks & Queues'] },
    { id: 'session-004', title: 'Lecture 4: Stack Definition and Applications', date: '2026-10-06', duration: '1h 20m', summary: 'Stack LIFO principles and parenthesis matching algorithms...', tags: ['Stacks & Queues'] },
  ],
};

export const quickActions = [
  { id: 'record', label: 'Start Recording', icon: 'ri-mic-line', description: 'Record new session', color: 'accent', link: '/course' },
  { id: 'history', label: 'Session History', icon: 'ri-history-line', description: 'View all lectures', color: 'primary', link: '/course' },
  { id: 'summary', label: 'AI Summary', icon: 'ri-magic-line', description: 'Generate smart notes', color: 'accent', link: '/course' },
  { id: 'share', label: 'Share Access', icon: 'ri-share-line', description: 'Manage permissions', color: 'secondary', link: '/course' },
  { id: 'export', label: 'Batch Export', icon: 'ri-file-pdf-2-line', description: 'Export PDF notes', color: 'secondary', link: '/course' },
  { id: 'tags', label: 'Manage Tags', icon: 'ri-price-tag-3-line', description: 'Add/edit course tags', color: 'primary', link: '/tags' },
];
