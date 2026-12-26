export const courseData = {
  id: 'course-001',
  title: 'Data Structures & Algorithms',
  teacher: 'Prof. Vikram Sharma',
  semester: 'Fall 2026 Semester',
  description: 'This course systematically covers fundamental data structures (Linear Lists, Trees, Graphs) and core algorithmic design paradigms, building a solid computational problem-solving foundation.',
};

export const tags = [
  { id: 'ch1', label: 'Chapter 1: Introduction', color: 'accent' },
  { id: 'ch2', label: 'Chapter 2: Linear Lists', color: 'accent' },
  { id: 'ch3', label: 'Chapter 3: Stacks & Queues', color: 'accent' },
  { id: 'ch4', label: 'Chapter 4: Trees & Binary Trees', color: 'accent' },
  { id: 'ch5', label: 'Chapter 5: Graphs', color: 'accent' },
  { id: 'ch6', label: 'Chapter 6: Searching', color: 'accent' },
  { id: 'ch7', label: 'Chapter 7: Sorting', color: 'accent' },
];

export const sessions = [
  {
    id: 'session-001',
    title: 'Lecture 1: Algorithmic Complexity Analysis',
    date: '2026-09-15',
    time: '08:30 - 10:00',
    duration: '1h 28m',
    tags: ['ch1'],
    description: 'Big-O notation, asymptotic time complexity and space complexity',
    transcription: `[Faculty] Good morning everyone. Today we begin Chapter 1 of Data Structures — the Introduction, focusing on asymptotic time complexity and space complexity analysis.

Algorithmic complexity is the primary metric for evaluating algorithm efficiency. Let us consider a basic problem: given an array of length n, how do we determine whether it contains duplicate elements?

The most intuitive approach is a nested loop: compare the first element with every subsequent element, then the second element with all remaining ones, and so on. The total number of comparisons is n(n-1)/2, which gives an O(n²) time complexity.

[Student Question] Professor, is there a faster approach?

[Faculty] Excellent question! If we first sort the array and then only compare adjacent elements, sorting takes O(n log n) in the best case, and the overall check becomes O(n log n). That demonstrates the power of algorithmic optimization — by choosing the right strategy, we achieve orders of magnitude better performance.

Next, let us formalize Big-O notation: asymptotic time complexity does not measure wall-clock execution time in milliseconds, but rather the growth rate of runtime as the input size n increases toward infinity...`,
    summary: 'This session introduces core concepts in algorithm complexity analysis. Topics covered: 1) Definitions and differences between time and space complexity; 2) Using Big-O notation to describe asymptotic upper bounds; 3) Demonstration of optimizing duplicate detection from O(n²) down to O(n log n); 4) Standard complexity hierarchy: O(1) < O(log n) < O(n) < O(n log n) < O(n²) < O(2ⁿ).',
    keyPoints: [
      'Algorithmic complexity measures computational efficiency across time and space dimensions',
      'Big-O notation describes the asymptotic growth rate in worst-case scenarios',
      'Standard complexity order: O(1) < O(log n) < O(n) < O(n log n) < O(n²) < O(2ⁿ)',
      'Trading space for time is a foundational optimization technique',
      'Engineering practice requires selecting algorithms based on expected data scale',
    ],
  },
  {
    id: 'session-002',
    title: 'Lecture 2: Linear Lists — Sequential Storage',
    date: '2026-09-22',
    time: '08:30 - 10:00',
    duration: '1h 35m',
    tags: ['ch2'],
    description: 'Sequential list implementation, random access O(1), insertion and deletion',
    transcription: `[Faculty] Today we move into Chapter 2 — Linear Lists. A linear list is the most fundamental and widely used data structure. As the name suggests, elements maintain a strict one-to-one linear order.

We first examine sequential storage: allocating a contiguous block of memory where elements are stored contiguously. In code, this is implemented as an array.

The greatest advantage of sequential storage is random access: given an index i, we can access any element in O(1) time via base pointer arithmetic. However, the trade-off is clear: insertion and deletion require shifting elements, yielding an average time complexity of O(n).

[Demonstration] Suppose we have an array of length 5: [10, 20, 30, 40, 50]. To insert 25 at index 2, every element from index 2 onward must shift right by one position, resulting in [10, 20, 25, 30, 40, 50]. On average, n/2 shifts are performed.`,
    summary: 'Detailed examination of sequential storage for linear lists. Key highlights: 1) Physical implementation in contiguous memory addresses; 2) O(1) random access advantage; 3) O(n) average insertion and deletion overhead due to element shifting; 4) Concrete step-by-step trace of insertion shifts; 5) Ideal use cases: frequent lookups with infrequent mutations.',
    keyPoints: [
      'Sequential storage uses contiguous memory blocks for array elements',
      'Random access via index takes O(1) time complexity',
      'Insertion and deletion require element shifting, taking O(n) time',
      'The average number of elements shifted on mutation is n/2',
      'Best suited for read-heavy workloads with rare insertions/deletions',
    ],
  },
  {
    id: 'session-003',
    title: 'Lecture 3: Linear Lists — Linked Storage',
    date: '2026-09-29',
    time: '08:30 - 10:00',
    duration: '1h 42m',
    tags: ['ch2'],
    description: 'Singly linked lists, doubly linked lists, pointer operations',
    transcription: `[Faculty] Last lecture we covered sequential arrays. Today we explore linked storage structures: linked lists.

A linked list relaxes the requirement of physical contiguity. Each node contains a data payload and a pointer to the next node. The advantage is highly efficient insertions and deletions: once the position is known, updating pointers takes O(1) time without shifting data.

However, the drawback is the loss of random access. To access the i-th element, we must traverse from the head node step by step, taking O(n) time.

Let us inspect the singly linked list node definition: each node has two members, data and next. To insert a new node after node p, we set newNode.next = p.next, then p.next = newNode. Notice the order of pointer assignments is critical to avoid disconnecting the chain!

[Student Question] What is the difference between a singly and doubly linked list?

[Faculty] In a doubly linked list, each node stores two pointers: prev and next. This allows bidirectional traversal, but each node incurs the memory overhead of an additional pointer. Choosing between them depends on whether backward traversal is required.`,
    summary: 'Comprehensive analysis of linked storage. Topics covered: 1) Node architecture (payload + pointer field); 2) Singly linked list insertion and deletion mechanics in O(1) time; 3) Comparison with sequential arrays: fast mutations vs O(n) traversal; 4) Doubly linked and circular linked list extensions; 5) Real-world applications in memory allocation and dynamic lists.',
    keyPoints: [
      'Linked list nodes do not require contiguous physical memory blocks',
      'Inserting and deleting nodes only requires pointer updates in O(1) time',
      'Lookups require sequential traversal taking O(n) time complexity',
      'Doubly linked lists support bidirectional traversal with extra pointer memory',
      'Head and tail pointer management are essential for list integrity',
    ],
  },
  {
    id: 'session-004',
    title: 'Lecture 4: Stack Definition & Applications',
    date: '2026-10-06',
    time: '08:30 - 10:00',
    duration: '1h 20m',
    tags: ['ch3'],
    description: 'LIFO principle, parenthesis matching, expression evaluation',
    transcription: `[Faculty] A stack is a restricted linear list: insertions and deletions are permitted at only one end, termed the top of the stack. It strictly adheres to the Last-In, First-Out (LIFO) discipline.

Stack operations are remarkably straightforward: push onto the top, and pop from the top. Despite this simplicity, stacks are ubiquitous across computer science.

Consider our first classic application: parenthesis matching. Given a string containing brackets '(', ')', '[', ']', '{', '}', verify whether all delimiters match correctly.

The algorithm: whenever an opening delimiter is encountered, push it onto the stack. When a closing delimiter is found, verify whether the top of the stack matches its complementary pair. If it matches, pop it; otherwise, the string is invalid.

The second classic application: expression evaluation. Converting infix expressions (like 3 + 4 * 2) into postfix Reverse Polish Notation relies directly on operator stacks...`,
    summary: 'Exploration of stack data structures and applications. Core topics: 1) LIFO property and fundamental push/pop operations; 2) Delimiter and parenthesis matching algorithm; 3) Expression evaluation and infix-to-postfix conversion; 4) Relationship between recursive function calls and the execution call stack; 5) Undo/redo operations in software editors.',
    keyPoints: [
      'Stacks enforce a Last-In, First-Out (LIFO) operational constraint',
      'Push and pop operations execute in O(1) constant time',
      'Parenthesis matching naturally leverages the LIFO stack structure',
      'Function call frames and recursion are managed on the hardware call stack',
      'Browser forward/back navigation history is implemented using two stacks',
    ],
  },
  {
    id: 'session-005',
    title: 'Lecture 5: Queues & Breadth-First Search',
    date: '2026-10-13',
    time: '08:30 - 10:00',
    duration: '1h 30m',
    tags: ['ch3'],
    description: 'FIFO principle, circular queues, BFS algorithm implementation',
    transcription: `[Faculty] Like the stack, a queue is a restricted linear list. The key difference is that insertions occur at one end (the rear) while deletions occur at the opposite end (the front). This enforces First-In, First-Out (FIFO) ordering.

Queue operations: enqueue at the rear, dequeue from the front. Queues are fundamental to operating system task scheduling, message brokers, and asynchronous packet buffering.

Today we focus on Breadth-First Search (BFS). BFS is the canonical application of a queue: it explores nodes layer by layer, visiting all immediate neighbors before advancing deeper.

In shortest-path maze solving, starting at the root, enqueue all unvisited neighbors. Dequeue nodes one by one, enqueue their unvisited neighbors, and repeat until the target is discovered. This guarantees finding the shortest unweighted path.`,
    summary: 'Comprehensive lecture on queues and BFS traversal. Main points: 1) FIFO property and core enqueue/dequeue operations; 2) Circular queue array implementation using modulo arithmetic; 3) Breadth-First Search mechanism using queue buffers; 4) Maze shortest path traversal demonstration; 5) Operating system process scheduling queues.',
    keyPoints: [
      'Queues adhere to the First-In, First-Out (FIFO) protocol',
      'Circular queues utilize modulo arithmetic to avoid false-overflow issues',
      'BFS relies directly on queue state to traverse graphs layer by layer',
      'Breadth-First Search guarantees the shortest path in unweighted graphs',
      'Double-ended queues (deque) allow push and pop at both extremities',
    ],
  },
  {
    id: 'session-006',
    title: 'Lecture 6: Binary Tree Traversals & BST',
    date: '2026-10-20',
    time: '08:30 - 10:00',
    duration: '1h 45m',
    tags: ['ch4'],
    description: 'Pre-order, in-order, post-order traversals, Binary Search Tree properties',
    transcription: `[Faculty] Today we begin Chapter 4 — Trees & Binary Trees. A tree is a non-linear hierarchical data structure representing parent-child relationships, such as file directories, DOM hierarchies, and organizational charts.

A binary tree restricts every node to at most two children: left and right. We define three fundamental depth-first traversal orders:
1. Pre-order: Root -> Left -> Right
2. In-order: Left -> Root -> Right
3. Post-order: Left -> Right -> Root

Notice that an In-order traversal of a Binary Search Tree (BST) visits elements in strictly sorted ascending order! A BST enforces that all left subtree keys are smaller than the root, and all right subtree keys are greater. Looking up a key in a balanced BST takes O(log n) average time.`,
    summary: 'In-depth coverage of binary trees and search properties. Key concepts: 1) Binary tree axioms and structural properties; 2) DFS traversals (pre-order, in-order, post-order) recursive implementations; 3) Reconstructing trees from in-order plus pre/post-order sequences; 4) Binary Search Tree definition and invariant properties; 5) O(log n) average search efficiency vs O(n) degenerate skewing.',
    keyPoints: [
      'Binary tree nodes possess at most two children (left and right)',
      'Pre-order (Root-L-R), In-order (L-Root-R), Post-order (L-R-Root)',
      'In-order traversal of a BST yields strictly sorted ascending order',
      'Balanced BST operations achieve O(log n) average time complexity',
      'Unbalanced BSTs degrade into linked lists with O(n) worst-case performance',
    ],
  },
  {
    id: 'session-007',
    title: 'Lecture 7: Balanced Binary Trees & AVL Trees',
    date: '2026-10-27',
    time: '08:30 - 10:00',
    duration: '1h 38m',
    tags: ['ch4'],
    description: 'AVL rotations, LL/RR/LR/RL imbalance handling, tree balancing',
    transcription: `[Faculty] Last lecture we observed that an unbalanced BST can degrade into an O(n) linear chain when keys arrive in sorted order. To guarantee logarithmic time bounds, we introduce self-balancing trees.

An AVL tree enforces that for every node, the height difference between its left and right subtrees (the balance factor) cannot exceed 1. Whenever an insertion violates this invariant, tree rotations restore balance in O(1) time.

The four imbalance cases and their respective rotation fixes:
1. LL (Left-Left): Single Right Rotation
2. RR (Right-Right): Single Left Rotation
3. LR (Left-Right): Left Rotation on left child, then Right Rotation on root
4. RL (Right-Left): Right Rotation on right child, then Left Rotation on root`,
    summary: 'Rigorous exploration of AVL tree self-balancing mechanisms. Core highlights: 1) Balance factor definition: |height(L) - height(R)| <= 1; 2) Four canonical imbalance types (LL, RR, LR, RL) and rotation recipes; 3) Tracing balance restoration following node insertion; 4) Introduction to Red-Black trees and engineering trade-offs; 5) Practical applications in indexing engines.',
    keyPoints: [
      'AVL trees mandate that subtree height differences never exceed 1',
      'Four rotation cases (LL, RR, LR, RL) restore logarithmic balance',
      'Tree rotations preserve BST ordering while adjusting tree heights',
      'AVL search, insert, and delete operations strictly guarantee O(log n)',
      'Red-Black trees require fewer rotations and are widely favored in OS runtimes',
    ],
  },
];

export const editHistory = [
  { id: 'eh-001', sessionId: 'session-001', time: '2026-09-15 15:30', editor: 'Prof. Sharma', action: 'Initial transcription completed', detail: 'Lecture recording transcribed: 1,247 words captured' },
  { id: 'eh-002', sessionId: 'session-001', time: '2026-09-15 16:15', editor: 'Prof. Sharma', action: 'AI Summary Generated', detail: 'Extracted 5 key points and generated summary' },
  { id: 'eh-003', sessionId: 'session-001', time: '2026-09-15 17:00', editor: 'Prof. Sharma', action: 'Corrected transcript', detail: 'Adjusted technical terms (Big-O notation and complexity definitions)' },
  { id: 'eh-004', sessionId: 'session-002', time: '2026-09-22 15:20', editor: 'Prof. Sharma', action: 'Initial transcription completed', detail: 'Lecture recording transcribed: 986 words captured' },
  { id: 'eh-005', sessionId: 'session-002', time: '2026-09-22 16:10', editor: 'Prof. Sharma', action: 'AI Summary Generated', detail: 'Extracted 5 key points and generated summary' },
];

export const shareSettings = {
  isPublic: true,
  allowStudentEdit: false,
  allowComment: true,
  allowDownload: true,
  sharedWith: [
    { name: 'Aarav Patel', role: 'Student', email: 'aarav.patel@iitb.ac.in' },
    { name: 'Priya Iyer', role: 'Student', email: 'priya.iyer@iitb.ac.in' },
    { name: 'Rohan Deshmukh', role: 'Student', email: 'rohan.d@iitb.ac.in' },
    { name: 'Ananya Verma', role: 'Student', email: 'ananya.v@iitb.ac.in' },
  ],
};
