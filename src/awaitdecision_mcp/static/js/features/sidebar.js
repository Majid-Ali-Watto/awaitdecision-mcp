// The sidebar (sections, views, people asked, projects, topics), the scope title, filter chips and status tabs.

import { KIND, kindOne, PRIORITY_LABEL, VIEWS } from '../core/constants.js';
import { setFilter } from '../core/data.js';
import { state } from '../core/state.js';
import { $, $$, debounce, esc } from '../lib/util.js';
import { openEditor } from './editor.js';
import { openProjectDialog } from './projects.js';

export function renderSidebar() {
  const f = state.filters;
  const s = state.summary;
  const counts = { all: 'open_count', hybrid: 'hybrid_open_count', stale: 'stale_count', overdue: 'overdue_count', decided: 'decided_count', trash: 'trash_count' };
  $$('#kind-nav .nav-item').forEach((b) => {
    const kind = b.dataset.kind;
    const open = s ? (kind ? s.kind_counts[kind] : Object.values(s.kind_counts).reduce((a, n) => a + n, 0)) : 0;
    $('.count', b).textContent = open || '';
    b.classList.toggle('active', f.kind === kind);
  });
  $$('#scope-nav .nav-item').forEach((b) => {
    const scope = b.dataset.scope;
    $('.count', b).textContent = s?.[counts[scope]] || '';
    b.classList.toggle('active', scope === 'all' ? !f.view && !f.project : f.view === scope);
  });
  if (s) $('[data-scope="stale"]').title = `Not done and unchanged for ${s.stale_days} days or more`;

  const current = f.asked_to.toLowerCase();
  const waiting = state.askedTo.filter((a) => a.open_count || a.name.toLowerCase() === current);
  $('#asked-section').hidden = !waiting.length;
  $('#asked-list').innerHTML = waiting.map((a) => `
    <button class="nav-item${a.name.toLowerCase() === current ? ' active' : ''}" data-asked="${esc(a.name)}" title="${a.open_count} still waiting, ${a.total_count} asked in all">
      <span class="nav-icon" aria-hidden="true">@</span><span class="nav-label">${esc(a.name)}</span><span class="count">${a.open_count || ''}</span>
    </button>`).join('');
  $('#asked-to-options').innerHTML = state.askedTo.map((a) => `<option value="${esc(a.name)}">`).join('');

  $('#project-list').innerHTML = state.projects.length
    ? state.projects.map((p) => `
      <button class="nav-item${f.project === p.id ? ' active' : ''}" data-project="${p.id}" title="${p.open_count} open of ${p.total_count}">
        <span class="dot" style="background:${esc(p.color)}"></span>
        <span class="nav-label">${esc(p.name)}</span>
        <span class="count">${p.open_count || ''}</span>
        <span class="edit" role="button" tabindex="0" data-edit-project="${p.id}" title="Edit project" aria-label="Edit ${esc(p.name)}">✎</span>
      </button>`).join('')
    : '<div class="topic-cloud"><span class="empty">No projects yet — add one with ＋</span></div>';

  $('#topic-list').innerHTML = state.topics.length
    ? state.topics.map((t) => `<button class="chip topic${f.topic.toLowerCase() === t.name.toLowerCase() ? ' active' : ''}" data-topic="${esc(t.name)}">${esc(t.name)} <span class="muted">${t.count}</span></button>`).join('')
    : '<span class="empty">Topics appear as you tag questions</span>';

  $('#topic-options').innerHTML = state.topics.map((t) => `<option value="${esc(t.name)}">`).join('');
}

export function renderScope() {
  const f = state.filters;
  const project = state.projects.find((p) => p.id === f.project);
  $('#scope-title').innerHTML = project
    ? `<span class="dot" style="background:${esc(project.color)}"></span>${esc(project.name)}
       <button class="btn small ghost" data-edit-project="${project.id}" title="Rename, recolour or delete this project">✎ Edit project</button>`
    : esc(f.view ? VIEWS[f.view] : `All ${(KIND[f.kind]?.many ?? 'items').toLowerCase()}`);
  if (f.kind && (f.view || project)) $('#scope-title').insertAdjacentHTML('beforeend', `<span class="kind-badge ${f.kind}">${KIND[f.kind].icon} ${KIND[f.kind].many}</span>`);
  const newLabel = `New ${kindOne(f.kind || 'question')}`;
  $('#new-question .btn-label').textContent = newLabel;
  $('#new-question').setAttribute('aria-label', newLabel);
  $('#new-question').title = `${newLabel} (N)`;
  const s = state.summary;
  const note = {
    stale: s && `Not done, and nothing changed for ${s.stale_days} days or more`,
    decided: 'Every question with a recorded decision: the rules agreed so far',
    trash: 'Deleted questions stay here for 30 days',
  }[f.view];
  if (note) $('#scope-title').insertAdjacentHTML('beforeend', `<span class="scope-note">${esc(note)}</span>`);

  const chips = [];
  if (f.q) chips.push(['q', `Search: “${f.q}”`]);
  if (f.topic) chips.push(['topic', `#${f.topic}`]);
  if (f.asked_to) chips.push(['asked_to', `Asked to: ${f.asked_to}`]);
  if (f.priority) chips.push(['priority', `${PRIORITY_LABEL[f.priority]} priority`]);
  $('#active-filters').innerHTML = chips.map(([key, label]) => `<button class="filter-chip" data-clear="${key}">${esc(label)} <span>✕</span></button>`).join('')
    + (chips.length > 1 ? '<button class="filter-chip" data-clear="all">Clear all</button>' : '');

  if (document.activeElement !== $('#search')) $('#search').value = f.q;
  $('#priority-filter').value = f.priority;
  $('#sort').value = f.sort;
}

export function renderTabs() {
  const counts = state.statusCounts;
  const all = (counts.open || 0) + (counts.discussing || 0) + (counts.done || 0);
  $$('#status-tabs button').forEach((b) => {
    const s = b.dataset.status;
    b.setAttribute('aria-selected', String(state.filters.status === s));
    $('.count', b).textContent = s ? counts[s] || 0 : all;
  });
}

// Search, filters, sidebar navigation, topic chips anywhere, and clearing filters.
export function bindSidebar() {
  const search = $('#search');
  const onSearch = debounce(() => setFilter({ q: search.value.trim() }), 180);
  search.addEventListener('input', onSearch);
  search.addEventListener('keydown', (e) => { if (e.key === 'Escape') { search.value = ''; setFilter({ q: '' }); search.blur(); } });

  $('#priority-filter').addEventListener('change', (e) => setFilter({ priority: e.target.value }));
  $('#sort').addEventListener('change', (e) => setFilter({ sort: e.target.value }));
  $('#new-question').addEventListener('click', () => openEditor());
  $('#add-project').addEventListener('click', () => openProjectDialog());
  $('#status-tabs').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (b) setFilter({ status: b.dataset.status });
  });

  // A section keeps the view and project picked, so e.g. "Stale" can be looked at per section.
  $('#kind-nav').addEventListener('click', (e) => {
    const b = e.target.closest('[data-kind]');
    if (b) setFilter({ kind: b.dataset.kind });
  });
  $('#scope-nav').addEventListener('click', (e) => {
    const b = e.target.closest('[data-scope]');
    if (b) setFilter({ view: b.dataset.scope === 'all' ? '' : b.dataset.scope, project: null });
  });
  $('#asked-list').addEventListener('click', (e) => {
    const b = e.target.closest('[data-asked]');
    if (b) setFilter({ asked_to: state.filters.asked_to.toLowerCase() === b.dataset.asked.toLowerCase() ? '' : b.dataset.asked });
  });
  $('#project-list').addEventListener('click', (e) => {
    const edit = e.target.closest('[data-edit-project]');
    if (edit) {
      e.stopPropagation();
      return openProjectDialog(state.projects.find((p) => p.id === Number(edit.dataset.editProject)));
    }
    const b = e.target.closest('[data-project]');
    if (b) setFilter({ project: Number(b.dataset.project), view: '' });
  });
  $('#project-list').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.target.dataset.editProject) { e.preventDefault(); e.target.click(); }
  });

  // Topic chips anywhere (sidebar, cards, drawer) filter by that topic; clicking the active one clears it.
  document.addEventListener('click', (e) => {
    const chip = e.target.closest('[data-topic]');
    if (!chip || chip.closest('#editor')) return;
    e.stopPropagation();
    const t = chip.dataset.topic;
    setFilter({ topic: state.filters.topic.toLowerCase() === t.toLowerCase() ? '' : t });
  }, true);

  document.addEventListener('click', (e) => {
    const clear = e.target.closest('[data-clear]');
    if (clear) {
      const key = clear.dataset.clear;
      if (key === 'all') setFilter({ q: '', topic: '', asked_to: '', priority: '', status: '', project: null, view: '' });
      else setFilter({ [key]: '' });
    }
    if (e.target.closest('[data-new]')) openEditor();
  });
  $('#scope-title').addEventListener('click', (e) => {
    const edit = e.target.closest('[data-edit-project]');
    if (edit) openProjectDialog(state.projects.find((p) => p.id === Number(edit.dataset.editProject)));
  });
}
