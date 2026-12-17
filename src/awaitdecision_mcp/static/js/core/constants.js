// Labels, kinds and fixed lists the whole UI shares.

export const STATUS_LABEL = { open: 'Open', discussing: 'Discussing', done: 'Done' };
// Each kind of item has its own section in the sidebar.
export const KIND = {
  question: { one: 'question', label: 'Question', many: 'Questions', icon: '?', prompt: 'What needs to be decided?' },
  suggestion: { one: 'suggestion', label: 'Suggestion', many: 'Suggestions', icon: '✧', prompt: 'What do you suggest?' },
  improvement: { one: 'improvement', label: 'Improvement', many: 'Improvements', icon: '↑', prompt: 'What should be improved?' },
};
export const kindOne = (kind) => KIND[kind]?.one ?? 'item';
// Questions are the default kind, so only the others carry a badge.

export const STATUS_HINT = { open: 'Needs an answer', discussing: 'Being talked about', done: 'Decided' };
export const PRIORITY_LABEL = { high: 'High', normal: 'Normal', low: 'Low' };
export const COLORS = ['#6366f1', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#ec4899', '#8b5cf6', '#14b8a6', '#64748b'];
export const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];
// Views from the sidebar; each but 'trash' is a filter on the question list. 'trash' lists deleted questions.
export const VIEWS = {
  hybrid: 'Hybrid questions',
  stale: 'Stale questions',
  overdue: 'Overdue questions',
  decided: 'Decision log',
  trash: 'Trash',
};

export const ICON = {
  up: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 6.5 4.7 11.8l1.06 1.06L10 8.62l4.24 4.24 1.06-1.06z"/></svg>',
  down: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m10 13.5 5.3-5.3-1.06-1.06L10 11.38 5.76 7.14 4.7 8.2z"/></svg>',
  link: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M8.3 11.7a3 3 0 0 0 4.24 0l2.83-2.83a3 3 0 0 0-4.24-4.24l-1 1 1.06 1.06 1-1a1.5 1.5 0 0 1 2.12 2.12l-2.83 2.83a1.5 1.5 0 0 1-2.12 0zm3.4-3.4a3 3 0 0 0-4.24 0L4.63 11.1a3 3 0 0 0 4.24 4.24l1-1-1.06-1.06-1 1a1.5 1.5 0 0 1-2.12-2.12l2.83-2.83a1.5 1.5 0 0 1 2.12 0z"/></svg>',
  copy: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M7 3h8.5A1.5 1.5 0 0 1 17 4.5V13h-1.5V4.5H7zM4.5 6h8A1.5 1.5 0 0 1 14 7.5v8a1.5 1.5 0 0 1-1.5 1.5h-8A1.5 1.5 0 0 1 3 15.5v-8A1.5 1.5 0 0 1 4.5 6m0 1.5v8h8v-8z"/></svg>',
  download: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M9.25 3h1.5v8.19l2.97-2.97 1.06 1.06L10 14.06 5.22 9.28l1.06-1.06 2.97 2.97zM4 15.5h12V17H4z"/></svg>',
  close: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m10 8.94 4.47-4.47 1.06 1.06L11.06 10l4.47 4.47-1.06 1.06L10 11.06l-4.47 4.47-1.06-1.06L8.94 10 4.47 5.53l1.06-1.06z"/></svg>',
};
