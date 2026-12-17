// The page's state: filters, what is loaded, the open question and the selection.

export const state = {
  filters: { q: '', kind: '', project: null, view: '', topic: '', asked_to: '', status: '', priority: '', sort: 'updated' },
  openId: null,
  current: null,
  projects: [],
  topics: [],
  askedTo: [],
  summary: null,
  questions: [],
  trash: [],
  statusCounts: {},
  loaded: false,
  selected: new Set(), // ids picked for a bulk action; always a subset of the questions shown
  lastPicked: null,
};
