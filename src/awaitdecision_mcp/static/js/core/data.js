// Loading from the API and changing the filters.

import { renderList } from '../features/list.js';
import { setNavOpen } from '../features/shell.js';
import { renderScope, renderSidebar, renderTabs } from '../features/sidebar.js';
import { renderTrash } from '../features/trash.js';
import { api } from '../lib/api.js';
import { run } from '../lib/ui.js';
import { $ } from '../lib/util.js';
import { state } from './state.js';
import { writeHash } from './url.js';

let listController;
async function loadQuestions() {
  listController?.abort();
  listController = new AbortController();
  const f = state.filters;
  const p = new URLSearchParams({ sort: f.sort });
  if (f.q) p.set('q', f.q);
  if (f.project) p.set('project', f.project);
  if (f.view && f.view !== 'trash') p.set(f.view, 'true');
  if (f.kind) p.set('kind', f.kind);
  if (f.topic) p.set('topic', f.topic);
  if (f.asked_to) p.set('asked_to', f.asked_to);
  if (f.status) p.set('status', f.status);
  if (f.priority) p.set('priority', f.priority);
  $('#list').style.opacity = state.loaded ? '.6' : '';
  document.body.classList.toggle('in-trash', f.view === 'trash');
  if (f.view === 'trash') {
    await run(async () => {
      state.trash = await api('/trash', { signal: listController.signal });
      state.questions = [];
      state.selected.clear();
      state.loaded = true;
      renderTrash();
    });
    $('#list').style.opacity = '';
    return;
  }
  await run(async () => {
    const data = await api(`/questions?${p}`, { signal: listController.signal });
    // In a list that mixes statuses, done questions go last (in the chosen order) under their own divider.
    state.questions = f.status ? data.items
      : [...data.items.filter((q) => q.status !== 'done'), ...data.items.filter((q) => q.status === 'done')];
    state.statusCounts = data.status_counts;
    state.loaded = true;
    const shown = new Set(state.questions.map((q) => q.id));
    state.selected.forEach((id) => shown.has(id) || state.selected.delete(id));
    renderList();
    renderTabs();
  });
  $('#list').style.opacity = '';
}

async function loadMeta() {
  await run(async () => {
    [state.projects, state.topics, state.summary, state.askedTo] = await Promise.all(
      [api('/projects'), api('/topics'), api(`/summary${state.filters.kind ? `?kind=${state.filters.kind}` : ''}`), api('/asked-to')]);
    if (state.filters.project && !state.projects.some((p) => p.id === state.filters.project)) state.filters.project = null;
    renderSidebar();
    renderScope();
  });
}

export const refresh = () => Promise.all([loadQuestions(), loadMeta()]);

export function setFilter(changes) {
  setNavOpen(false);
  const kindChanged = 'kind' in changes && changes.kind !== state.filters.kind;
  Object.assign(state.filters, changes);
  writeHash();
  renderSidebar();
  renderScope();
  loadQuestions();
  if (kindChanged) loadMeta(); // the view counts follow the section
}
