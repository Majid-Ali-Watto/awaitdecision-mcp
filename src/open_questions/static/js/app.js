// Open Questions UI: the page's state, rendering and events. Plain ES modules, no build step.

import { api } from './api.js';
import { markdownEditor } from './md-editor.js';
import { excerpt, renderMarkdown as md } from './markdown.js';
import { questionPicker } from './question-picker.js';
import { $, $$, debounce, esc, plural } from './util.js';

const STATUS_LABEL = { open: 'Open', discussing: 'Discussing', done: 'Done' };
// Each kind of item has its own section in the sidebar.
const KIND = {
  question: { one: 'question', label: 'Question', many: 'Questions', icon: '?', prompt: 'What needs to be decided?' },
  suggestion: { one: 'suggestion', label: 'Suggestion', many: 'Suggestions', icon: '✧', prompt: 'What do you suggest?' },
  improvement: { one: 'improvement', label: 'Improvement', many: 'Improvements', icon: '↑', prompt: 'What should be improved?' },
};
const kindOne = (kind) => KIND[kind]?.one ?? 'item';
// Questions are the default kind, so only the others carry a badge.
const kindBadge = (q) => (q.kind === 'question' ? '' : `<span class="kind-badge ${q.kind}">${KIND[q.kind].icon} ${KIND[q.kind].label}</span>`);
const STATUS_HINT = { open: 'Needs an answer', discussing: 'Being talked about', done: 'Decided' };
const PRIORITY_LABEL = { high: 'High', normal: 'Normal', low: 'Low' };
const COLORS = ['#6366f1', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#ec4899', '#8b5cf6', '#14b8a6', '#64748b'];
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];
// Views from the sidebar; each but 'trash' is a filter on the question list. 'trash' lists deleted questions.
const VIEWS = {
  hybrid: 'Hybrid questions',
  stale: 'Stale questions',
  overdue: 'Overdue questions',
  decided: 'Decision log',
  trash: 'Trash',
};

const state = {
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

// ---------- small helpers ----------

// Marks the search words in already-escaped HTML. Tags and entities are split out first, so a match never lands
// inside one.
function highlightHtml(html) {
  const terms = state.filters.q.split(/\s+/).filter(Boolean).map(esc);
  if (!terms.length) return html;
  const re = new RegExp(`(${terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi');
  return html.split(/(<[^>]+>|&[a-z#0-9]+;)/gi).map((part, i) => (i % 2 ? part : part.replace(re, '<mark>$1</mark>'))).join('');
}
const highlight = (text) => highlightHtml(esc(text));

const ICON = {
  up: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 6.5 4.7 11.8l1.06 1.06L10 8.62l4.24 4.24 1.06-1.06z"/></svg>',
  down: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m10 13.5 5.3-5.3-1.06-1.06L10 11.38 5.76 7.14 4.7 8.2z"/></svg>',
  link: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M8.3 11.7a3 3 0 0 0 4.24 0l2.83-2.83a3 3 0 0 0-4.24-4.24l-1 1 1.06 1.06 1-1a1.5 1.5 0 0 1 2.12 2.12l-2.83 2.83a1.5 1.5 0 0 1-2.12 0zm3.4-3.4a3 3 0 0 0-4.24 0L4.63 11.1a3 3 0 0 0 4.24 4.24l1-1-1.06-1.06-1 1a1.5 1.5 0 0 1-2.12-2.12l2.83-2.83a1.5 1.5 0 0 1 2.12 0z"/></svg>',
  copy: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M7 3h8.5A1.5 1.5 0 0 1 17 4.5V13h-1.5V4.5H7zM4.5 6h8A1.5 1.5 0 0 1 14 7.5v8a1.5 1.5 0 0 1-1.5 1.5h-8A1.5 1.5 0 0 1 3 15.5v-8A1.5 1.5 0 0 1 4.5 6m0 1.5v8h8v-8z"/></svg>',
  download: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M9.25 3h1.5v8.19l2.97-2.97 1.06 1.06L10 14.06 5.22 9.28l1.06-1.06 2.97 2.97zM4 15.5h12V17H4z"/></svg>',
  close: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m10 8.94 4.47-4.47 1.06 1.06L11.06 10l4.47 4.47-1.06 1.06L10 11.06l-4.47 4.47-1.06-1.06L8.94 10 4.47 5.53l1.06-1.06z"/></svg>',
};

const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });
function ago(iso) {
  const s = (new Date(iso) - Date.now()) / 1000;
  for (const [unit, sec] of [['year', 31536000], ['month', 2592000], ['week', 604800], ['day', 86400], ['hour', 3600], ['minute', 60]]) {
    if (Math.abs(s) >= sec) return rtf.format(Math.round(s / sec), unit);
  }
  return 'just now';
}
const fullDate = (iso) => new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

// Due dates are calendar days ("2026-12-20"), read in local time, not as UTC midnight.
const localDay = (iso) => { const [y, m, d] = iso.split('-').map(Number); return new Date(y, m - 1, d); };
function daysFromToday(iso) {
  const t = new Date();
  return Math.round((localDay(iso) - new Date(t.getFullYear(), t.getMonth(), t.getDate())) / 86400000);
}
function dueText(iso) {
  const d = localDay(iso);
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', ...(sameYear ? {} : { year: 'numeric' }) });
}
function toast(message, { error = false, action, onAction, ms = 4000 } = {}) {
  const el = document.createElement('div');
  el.className = `toast${error ? ' error' : ''}`;
  el.innerHTML = `<span>${esc(message)}</span>${action ? `<button>${esc(action)}</button>` : ''}`;
  const close = () => { el.classList.add('leaving'); setTimeout(() => el.remove(), 200); };
  if (action) $('button', el).onclick = () => { close(); onAction(); };
  $('#toasts').append(el);
  setTimeout(close, error ? 7000 : ms);
}

async function run(fn) {
  try { return await fn(); } catch (err) { if (err.name !== 'AbortError') toast(err.message, { error: true }); }
}

function confirmDialog(title, text, okLabel = 'Delete') {
  const dlg = $('#confirm');
  $('#confirm-title').textContent = title;
  $('#confirm-text').textContent = text;
  $('button[value="ok"]', dlg).textContent = okLabel;
  dlg.returnValue = '';
  dlg.showModal();
  return new Promise((resolve) => dlg.addEventListener('close', () => resolve(dlg.returnValue === 'ok'), { once: true }));
}

const projectChip = (p) => `<span class="chip project" style="--c:${esc(p.color)}"><span class="dot" style="background:${esc(p.color)}"></span>${esc(p.name)}</span>`;
const topicChip = (t) => `<button class="chip topic" data-topic="${esc(t)}" title="Filter by topic">${esc(t)}</button>`;

// ---------- theme ----------

const darkQuery = matchMedia('(prefers-color-scheme: dark)');
const themePref = () => localStorage.getItem('oq-theme') || 'system';

function applyTheme() {
  const pref = themePref();
  const dark = pref === 'dark' || (pref === 'system' && darkQuery.matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $$('#theme-switch button').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.themePref === pref)));
}

// ---------- url state ----------

function writeHash() {
  const f = state.filters;
  const p = new URLSearchParams();
  if (f.q) p.set('q', f.q);
  if (f.project) p.set('project', f.project);
  if (f.kind) p.set('kind', f.kind);
  if (f.view) p.set('view', f.view);
  if (f.topic) p.set('topic', f.topic);
  if (f.asked_to) p.set('asked_to', f.asked_to);
  if (f.status) p.set('status', f.status);
  if (f.priority) p.set('priority', f.priority);
  if (f.sort !== 'updated') p.set('sort', f.sort);
  if (state.openId) p.set('id', state.openId);
  const hash = p.toString();
  history.replaceState(null, '', hash ? `#${hash}` : location.pathname);
}

function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  Object.assign(state.filters, {
    q: p.get('q') || '',
    project: p.get('project') ? Number(p.get('project')) : null,
    // Older links carry hybrid=1.
    kind: KIND[p.get('kind')] ? p.get('kind') : '',
    view: VIEWS[p.get('view')] ? p.get('view') : p.get('hybrid') === '1' ? 'hybrid' : '',
    topic: p.get('topic') || '',
    asked_to: p.get('asked_to') || '',
    status: p.get('status') || '',
    priority: p.get('priority') || '',
    sort: p.get('sort') || 'updated',
  });
  state.openId = p.get('id') ? Number(p.get('id')) : null;
}

// ---------- loading ----------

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

const refresh = () => Promise.all([loadQuestions(), loadMeta()]);

function setNavOpen(open) {
  document.body.classList.toggle('nav-open', open);
  $('#scrim').hidden = !open;
  $('#menu').setAttribute('aria-expanded', String(open));
}

function setFilter(changes) {
  setNavOpen(false);
  const kindChanged = 'kind' in changes && changes.kind !== state.filters.kind;
  Object.assign(state.filters, changes);
  writeHash();
  renderSidebar();
  renderScope();
  loadQuestions();
  if (kindChanged) loadMeta(); // the view counts follow the section
}

// ---------- rendering: sidebar, scope, tabs ----------

function renderSidebar() {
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

function renderScope() {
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

function renderTabs() {
  const counts = state.statusCounts;
  const all = (counts.open || 0) + (counts.discussing || 0) + (counts.done || 0);
  $$('#status-tabs button').forEach((b) => {
    const s = b.dataset.status;
    b.setAttribute('aria-selected', String(state.filters.status === s));
    $('.count', b).textContent = s ? counts[s] || 0 : all;
  });
}

// ---------- rendering: list ----------

// Small coloured flags on a card and in the drawer: what needs attention about a question.
function flagsHtml(q) {
  const flags = [];
  if (q.overdue) flags.push(`<span class="flag overdue" title="Due ${esc(dueText(q.due_date))}">Overdue ${plural(-daysFromToday(q.due_date), 'day')}</span>`);
  else if (q.due_date && q.status !== 'done') flags.push(`<span class="flag due" title="Answer needed by ${esc(dueText(q.due_date))}">Due ${esc(dueText(q.due_date))}</span>`);
  if (q.blocked) {
    const waiting = q.blocked_by.filter((b) => b.status !== 'done').map((b) => `#${b.id}`).join(', ');
    flags.push(`<span class="flag blocked" title="Waiting on ${waiting}">Blocked by ${waiting}</span>`);
  }
  if (q.duplicate_of) flags.push(`<span class="flag dup" title="${esc(q.duplicate_of.title)}">Duplicate of #${q.duplicate_of.id}</span>`);
  if (q.stale) flags.push(`<span class="flag stale" title="No change since ${esc(fullDate(q.updated_at))}">Stale</span>`);
  return flags.join('');
}

function cardHtml(q) {
  // A decided question shows its decision; others show the first line of their context.
  const decided = q.decision && (q.status === 'done' || state.filters.view === 'decided');
  const line = excerpt(decided ? q.decision : q.context);
  const prio = q.priority === 'normal' ? '' : `<span class="prio ${q.priority}">${q.priority === 'high' ? '▲' : '▼'} ${PRIORITY_LABEL[q.priority]}</span>`;
  const aside = [
    q.asked_to ? `<span>Asked to <b>${highlight(q.asked_to)}</b></span>` : '',
    q.examples.length ? `<span>${plural(q.examples.length, 'example')}</span>` : '',
    q.notes.length ? `<span>${plural(q.notes.length, 'note')}</span>` : '',
    q.attachments.length ? `<span>${plural(q.attachments.length, 'image')}</span>` : '',
    q.branch ? `<span class="branch" title="Asked from ${esc(q.repo_path || 'this branch')}">${highlight(q.branch)}</span>` : '',
  ].join('');
  const done = q.status === 'done';
  const picked = state.selected.has(q.id);
  return `
    <article class="card${done ? ' is-done' : ''}${q.priority === 'high' && !done ? ' prio-high' : ''}${q.id === state.openId ? ' selected' : ''}${picked ? ' picked' : ''}" data-id="${q.id}" tabindex="0">
      <button class="select-box" role="checkbox" aria-checked="${picked}" data-select aria-label="Select #${q.id}" title="Select (X). Shift-click selects a range."></button>
      <button class="check${done ? ' on' : ''}" data-toggle-done title="${done ? 'Reopen' : 'Mark done'}" aria-label="${done ? 'Reopen' : 'Mark done'}">✓</button>
      <div class="card-main">
        <div class="card-top">
          <span>#${q.id}</span>${kindBadge(q)}<span class="pill ${q.status}">${STATUS_LABEL[q.status]}</span>${prio}
          ${q.source === 'claude' ? '<span class="chip claude" title="Saved by Claude">✦ Claude</span>' : ''}
          ${flagsHtml(q)}
          <span class="card-time" title="Updated ${esc(fullDate(q.updated_at))}">${ago(q.updated_at)}</span>
        </div>
        <h3 class="card-title">${highlight(q.title)}</h3>
        ${line ? `<p class="excerpt${decided ? ' decided' : ''}" dir="auto">${decided ? '<span class="excerpt-tag">Decision</span> ' : ''}${highlightHtml(line)}</p>` : ''}
        <div class="meta">
          ${q.projects.map(projectChip).join('')}
          ${q.hybrid ? '<span class="chip hybrid" title="Belongs to more than one project">⧉ Hybrid</span>' : ''}
          ${q.topics.map(topicChip).join('')}
          ${aside ? `<span class="meta-aside">${aside}</span>` : ''}
        </div>
      </div>
    </article>`;
}

const VIEW_EMPTY = {
  stale: ['✨', 'Nothing stale', 'Every question still open changed recently.'],
  overdue: ['✨', 'Nothing overdue', 'No open question is past its due date.'],
  decided: ['📘', 'No decisions yet', 'Questions show here once a decision is recorded.'],
};

function renderList() {
  const list = $('#list');
  $('#trash-head').hidden = true;
  if (!state.questions.length) {
    const f = state.filters;
    const filtered = Object.entries(f).some(([k, v]) => k !== 'sort' && k !== 'view' && v);
    const viewEmpty = !filtered && VIEW_EMPTY[f.view];
    list.innerHTML = viewEmpty ? `
      <div class="empty-state">
        <div class="big">${viewEmpty[0]}</div><h3>${viewEmpty[1]}</h3><p>${viewEmpty[2]}</p>
        <button class="btn" data-clear="all">Show all questions</button>
      </div>` : `
      <div class="empty-state">
        <div class="big">${filtered || f.view ? '🔍' : '💬'}</div>
        <h3>${filtered || f.view ? 'Nothing matches' : `No ${(KIND[f.kind]?.many ?? 'items').toLowerCase()} yet`}</h3>
        <p>${filtered || f.view ? 'Try other words or clear the filters.' : `Add the first ${kindOne(f.kind || 'question')}.`}</p>
        ${filtered || f.view ? '<button class="btn" data-clear="all">Clear filters</button>' : '<button class="btn primary" data-new>＋ New question</button>'}
      </div>`;
    renderSelection();
    return;
  }
  const firstDone = state.questions.findIndex((q) => q.status === 'done');
  list.innerHTML = state.questions.map((q, i) => (
    !state.filters.status && i === firstDone && firstDone > 0
      ? `<div class="list-divider">Done · ${state.questions.length - firstDone}</div>${cardHtml(q)}`
      : cardHtml(q)
  )).join('');
  renderSelection();
}

function renderTrash() {
  const items = state.trash;
  $('#list-head').hidden = true;
  $('#trash-head').hidden = !items.length;
  $('#trash-count').textContent = plural(items.length, 'question');
  $('#list').innerHTML = items.length ? items.map((q) => `
    <article class="card trashed" data-trash-id="${q.id}">
      <div class="card-main">
        <div class="card-top">
          <span>#${q.id}</span>${kindBadge(q)}<span class="pill ${q.status}">${STATUS_LABEL[q.status]}</span>
          <span class="card-time" title="Deleted ${esc(fullDate(q.deleted_at))}">deleted ${ago(q.deleted_at)}</span>
        </div>
        <h3 class="card-title">${esc(q.title)}</h3>
        <div class="meta">
          ${q.projects.map(projectChip).join('')}
          <span class="meta-aside">
            <button class="btn small" data-restore>Restore</button>
            <button class="btn small danger ghost" data-purge>Delete forever</button>
          </span>
        </div>
      </div>
    </article>`).join('') : `
    <div class="empty-state">
      <div class="big">🗑</div><h3>The trash is empty</h3><p>Deleted questions stay here for 30 days, so a delete can be undone.</p>
    </div>`;
}

async function restoreFromTrash(ids, { open = false } = {}) {
  await run(async () => {
    await api('/trash/restore', { method: 'POST', body: { ids } });
    toast(`${ids.map((id) => `#${id}`).join(', ')} restored`);
    await refresh();
    if (open && ids.length === 1) openQuestion(ids[0]);
  });
}

async function purgeFromTrash(ids) {
  const what = ids ? ids.map((id) => `#${id}`).join(', ') : `All ${plural(state.trash.length, 'question')}`;
  if (!(await confirmDialog(ids ? `Delete ${what} forever?` : 'Empty the trash?', `${what} will be deleted for good, with their notes, images and history. This cannot be undone.`, 'Delete forever'))) return;
  await run(async () => {
    await (ids ? api('/trash/purge', { method: 'POST', body: { ids } }) : api('/trash', { method: 'DELETE' }));
    toast(ids ? `${what} deleted forever` : 'Trash emptied');
    await refresh();
  });
}

// ---------- drawer ----------

async function openQuestion(id) {
  state.openId = id;
  writeHash();
  $$('.card').forEach((c) => c.classList.toggle('selected', Number(c.dataset.id) === id));
  const cached = state.questions.find((q) => q.id === id);
  if (cached) renderDrawer(cached);
  const q = await run(() => api(`/questions/${id}`));
  if (state.openId !== id) return; // another question was opened meanwhile
  if (q) renderDrawer(q);
  else closeDrawer();
}

function closeDrawer() {
  state.openId = null;
  state.current = null;
  writeHash();
  $('#drawer').hidden = true;
  $$('.card.selected').forEach((c) => c.classList.remove('selected'));
}

function renderDrawer(q) {
  // A re-render of the same question (after a status change, a reload…) keeps a note being typed.
  const noteDraft = state.current?.id === q.id ? $('#note-text')?.value ?? '' : '';
  state.current = q;
  const d = $('#drawer');
  const wasHidden = d.hidden;
  d.hidden = false;
  if (wasHidden) { d.style.animation = 'none'; d.offsetHeight; d.style.animation = ''; }
  d.innerHTML = `
    <div class="drawer-head">
      <span class="qid">#${q.id}</span>${kindBadge(q)}
      <div class="menu status-menu">
        <button class="status-trigger ${q.status}" data-menu aria-haspopup="menu" aria-expanded="false" aria-label="Status: ${STATUS_LABEL[q.status]}. Change status">
          <span class="status-dot ${q.status}" aria-hidden="true"></span>${STATUS_LABEL[q.status]}<span class="caret" aria-hidden="true"></span>
        </button>
        <div class="menu-list" role="menu" hidden>
          ${Object.entries(STATUS_LABEL).map(([v, l]) => `
            <button role="menuitemradio" aria-checked="${v === q.status}" data-status-value="${v}">
              <span class="status-dot ${v}" aria-hidden="true"></span>${l}<span class="sub">${STATUS_HINT[v]}</span>
            </button>`).join('')}
        </div>
      </div>
      <span class="spacer"></span>
      <button class="icon-btn" data-nav="-1" title="Previous (K)" aria-label="Previous question">${ICON.up}</button>
      <button class="icon-btn" data-nav="1" title="Next (J)" aria-label="Next question">${ICON.down}</button>
      <button class="icon-btn" data-copy-link title="Copy link" aria-label="Copy link">${ICON.link}</button>
      <div class="menu">
        <button class="icon-btn" data-menu aria-haspopup="menu" aria-expanded="false" title="Export: Markdown or PDF" aria-label="Export">${ICON.download}</button>
        ${exportMenuList('This question')}
      </div>
      <button class="icon-btn" data-close-drawer title="Close (Esc)" aria-label="Close">${ICON.close}</button>
    </div>
    <div class="drawer-body">
      <h2>${esc(q.title)}</h2>
      <div class="meta" style="margin-top:-8px">
        ${q.projects.map(projectChip).join('')}
        ${q.hybrid ? '<span class="chip hybrid">⧉ Hybrid</span>' : ''}
        ${q.topics.map(topicChip).join('')}
      </div>
      ${flagsHtml(q) ? `<div class="flags">${flagsHtml(q)}</div>` : ''}
      ${q.context ? `<div><div class="section-label">Context</div><div class="prose">${md(q.context, q.repo_path)}</div></div>` : ''}
      ${q.links.length ? `
        <div>
          <div class="section-label">Links</div>
          <ul class="links">
            ${q.links.map((l) => `<li><a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" title="${esc(l.url)}">${ICON.link}<span>${esc(l.label || l.url)}</span>${l.label ? `<span class="link-host">${esc(hostOf(l.url))}</span>` : ''}</a></li>`).join('')}
          </ul>
        </div>` : ''}
      ${q.examples.length ? `
        <div>
          <div class="section-label">Examples</div>
          <div class="examples">
            ${q.examples.map((e) => `<div class="example">${e.label ? `<div class="example-label">${esc(e.label)}</div>` : ''}<pre>${esc(e.content)}</pre></div>`).join('')}
          </div>
        </div>` : ''}
      <div>
        <div class="section-label">Decision</div>
        ${q.decision ? `<div class="decision prose">${md(q.decision, q.repo_path)}</div>`
          : q.status === 'done' ? '<div class="decision empty">Done without a recorded decision.</div>'
          : '<button class="decision empty" data-decide>No decision yet. Record one…</button>'}
        ${q.status !== 'done' ? `
          <div class="decide-box" id="decide-box" hidden>
            <div class="field" style="margin-top:10px">
              <textarea id="decide-text" rows="3" data-md placeholder="What was agreed, and by whom">${esc(q.decision)}</textarea>
            </div>
            <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:8px">
              <button class="btn ghost small" data-decide-cancel>Cancel</button>
              <button class="btn success small" data-decide-save>Save and mark done</button>
            </div>
          </div>` : ''}
      </div>
      ${relationsHtml(q)}
      <div>
        <div class="section-label">Images <span class="section-hint">paste a screenshot with Ctrl+V or drop files here</span></div>
        <div class="shots">
          ${q.attachments.map((a) => `
            <figure class="shot">
              <a href="/api/attachments/${a.id}" target="_blank" rel="noopener" title="${esc(a.filename)} · ${Math.ceil(a.size / 1024)} KB">
                <img src="/api/attachments/${a.id}" alt="${esc(a.filename)}" loading="lazy">
              </a>
              <figcaption>${esc(a.filename)}</figcaption>
              <button class="icon-btn" data-delete-attachment="${a.id}" title="Remove image" aria-label="Remove ${esc(a.filename)}">${ICON.close}</button>
            </figure>`).join('')}
          <label class="shot add" title="Add PNG, JPEG, GIF or WebP images, up to 5 MB each">
            <input type="file" id="attach-input" accept="${IMAGE_TYPES.join(',')}" multiple hidden>
            <span aria-hidden="true">＋</span><span>Add image</span>
          </label>
        </div>
      </div>
      <div>
        <div class="section-label">Notes</div>
        ${q.notes.length ? `
          <ol class="notes">
            ${q.notes.map((n) => `
              <li class="note">
                <div class="note-head"><time datetime="${esc(n.created_at)}" title="${esc(fullDate(n.created_at))}">${ago(n.created_at)}</time>
                  <button class="icon-btn" data-delete-note="${n.id}" title="Delete note" aria-label="Delete note">${ICON.close}</button></div>
                <div class="prose">${md(n.body, q.repo_path)}</div>
              </li>`).join('')}
          </ol>` : ''}
        <div class="note-new">
          <textarea id="note-text" rows="2" data-md data-compact placeholder="Add a note: what was said, by whom, what is next"></textarea>
          <button class="btn small" data-add-note title="Ctrl + Enter">Add note</button>
        </div>
      </div>
      <dl class="facts">
        <dt>Priority</dt><dd>${PRIORITY_LABEL[q.priority]}</dd>
        ${q.due_date ? `<dt>Due</dt><dd class="${q.overdue ? 'overdue-text' : ''}">${esc(localDay(q.due_date).toLocaleDateString(undefined, { dateStyle: 'medium' }))} · ${dueRelative(q)}</dd>` : ''}
        ${q.repo_path || q.branch ? `<dt>Asked from</dt><dd>
          ${q.repo_path ? `<code title="${esc(q.repo_path)}">${esc(q.repo_path.split('/').filter(Boolean).pop() || q.repo_path)}</code>` : ''}
          ${q.branch ? `<span class="branch">${esc(q.branch)}</span>` : ''}
          ${q.repo_path ? `<a class="inline-link" href="vscode://file${encodeURI(q.repo_path)}" title="Open ${esc(q.repo_path)} in VS Code">Open in VS Code</a>` : ''}
        </dd>` : ''}
        ${q.asked_to ? `<dt>Asked to</dt><dd>${esc(q.asked_to)}</dd>` : ''}
        <dt>Saved by</dt><dd>${q.source === 'claude' ? 'Claude (approved)' : 'You'}</dd>
        <dt>Created</dt><dd>${fullDate(q.created_at)}</dd>
        <dt>Updated</dt><dd>${fullDate(q.updated_at)} · ${ago(q.updated_at)}</dd>
        ${q.done_at ? `<dt>Done</dt><dd>${fullDate(q.done_at)}</dd>` : ''}
      </dl>
      <details class="history" id="history">
        <summary>History</summary>
        <div class="history-list"><span class="muted">Loading…</span></div>
      </details>
    </div>
    <div class="drawer-foot">
      <button class="btn small" data-edit>✎ Edit <kbd>E</kbd></button>
      <button class="btn small danger ghost" data-delete>Delete</button>
      <span class="spacer"></span>
      <a class="btn small ask" id="ask-claude" aria-disabled="true" title="Open a new Claude chat in VS Code with this question filled in. It opens in the VS Code window you used last, and you send it yourself.">✦ Ask Claude</a>
      ${q.status === 'done'
        ? '<button class="btn small" data-reopen>Reopen</button>'
        : '<button class="btn small success" data-decide>✓ Record decision</button>'}
    </div>`;
  if (noteDraft) $('#note-text').value = noteDraft;
  $$('textarea[data-md]', d).forEach((ta) => markdownEditor(ta, { repo: () => q.repo_path, compact: 'compact' in ta.dataset }).refresh());
  loadMarkdown(q);
  if (historyUi.openFor === q.id) { $('#history').open = true; loadHistory(q); }
}

const hostOf = (url) => { try { return new URL(url).host; } catch { return ''; } };

function dueRelative(q) {
  const days = daysFromToday(q.due_date);
  if (q.status === 'done') return days < 0 ? `${plural(-days, 'day')} ago` : days ? `in ${plural(days, 'day')}` : 'today';
  return days < 0 ? `overdue by ${plural(-days, 'day')}` : days === 0 ? 'due today' : `in ${plural(days, 'day')}`;
}

function relationsHtml(q) {
  const groups = [
    ['Duplicate of', q.duplicate_of ? [q.duplicate_of] : []],
    ['Blocked by', q.blocked_by],
    ['Blocks', q.blocks],
    ['Asked again in', q.duplicates],
  ].filter(([, refs]) => refs.length);
  if (!groups.length) return '';
  return `
    <div>
      <div class="section-label">Related questions</div>
      <dl class="relations">
        ${groups.map(([label, refs]) => `<dt>${label}</dt><dd>${refs.map((r) => `
          <button class="rel" data-open-q="${r.id}" title="Open #${r.id}">
            <span class="pill ${r.status}">${STATUS_LABEL[r.status]}</span><b>#${r.id}</b> <span class="rel-title">${esc(r.title)}</span>
          </button>`).join('')}</dd>`).join('')}
      </dl>
    </div>`;
}

// ---------- history ----------

const historyUi = { openFor: null }; // the question whose history panel is open
const FIELD_LABEL = {
  title: 'Title', status: 'Status', priority: 'Priority', asked_to: 'Asked to', due_date: 'Due date', projects: 'Projects',
  topics: 'Topics', context: 'Context', examples: 'Examples', links: 'Links', blocked_by: 'Blocked by',
  duplicate_of: 'Duplicate of', decision: 'Decision', repo_path: 'Repository', branch: 'Branch',
};
// Long fields only say they changed; short ones show the old and the new value.
const LONG_FIELDS = new Set(['context', 'examples', 'links', 'decision']);
const VALUE_LABEL = { status: STATUS_LABEL, priority: PRIORITY_LABEL };

function changeText(c) {
  if (c.field === 'created') return `Created${c.new === 'claude' ? ' by Claude' : ''}`;
  if (c.field === 'trash') return c.new ? 'Moved to the trash' : 'Restored from the trash';
  if (c.field === 'attachments') return c.new ? `Added image <b>${esc(c.new)}</b>` : `Removed image <b>${esc(c.old)}</b>`;
  const label = FIELD_LABEL[c.field] || c.field;
  const show = (v) => (v ? `<b>${esc(VALUE_LABEL[c.field]?.[v] ?? v)}</b>` : '<i>none</i>');
  if (LONG_FIELDS.has(c.field)) {
    const verb = !c.old ? 'added' : !c.new ? 'cleared' : 'edited';
    const value = c.new ? `<div class="history-value">${esc(c.new.length > 300 ? `${c.new.slice(0, 300)}…` : c.new)}</div>` : '';
    return `${label} ${verb}${value}`;
  }
  return `${label}: ${show(c.old)} → ${show(c.new)}`;
}

async function loadHistory(q) {
  const box = $('#history .history-list');
  const changes = await run(() => api(`/questions/${q.id}/history`));
  if (!changes || state.current?.id !== q.id || !box.isConnected) return;
  box.innerHTML = `<ol>${changes.slice().reverse().map((c) => `
    <li><time title="${esc(fullDate(c.at))}">${ago(c.at)}</time><div>${changeText(c)}</div></li>`).join('')}</ol>`;
}

// ---------- notes and images ----------

async function reloadOpen(id) {
  await refresh();
  if (state.openId === id) await openQuestion(id);
}

async function addNote(q) {
  const box = $('#note-text');
  const body = box.value.trim();
  if (!body) return box.focus();
  await run(async () => {
    await api(`/questions/${q.id}/notes`, { method: 'POST', body: { body } });
    const current = $('#note-text'); // the drawer may have been redrawn while the note was sent
    if (current) current.value = '';
    await reloadOpen(q.id);
    $('#note-text')?.focus();
  });
}

async function deleteNote(q, noteId) {
  const note = q.notes.find((n) => n.id === noteId);
  await run(async () => {
    await api(`/questions/${q.id}/notes/${noteId}`, { method: 'DELETE' });
    await reloadOpen(q.id);
    toast('Note deleted', {
      action: 'Undo',
      onAction: () => run(async () => {
        await api(`/questions/${q.id}/notes`, { method: 'POST', body: { body: note.body } });
        await reloadOpen(q.id);
      }),
    });
  });
}

async function uploadImages(q, files) {
  const images = [...files].filter((f) => IMAGE_TYPES.includes(f.type));
  if (images.length < files.length) toast('Only PNG, JPEG, GIF and WebP images can be added', { error: true });
  if (!images.length) return;
  let added = 0;
  for (const file of images) {
    const name = file.name && file.name !== 'image.png' ? file.name : `screenshot-${new Date().toISOString().slice(0, 19).replace(/[T:]/g, '-')}.${file.type.split('/')[1]}`;
    await run(async () => {
      await api(`/questions/${q.id}/attachments?filename=${encodeURIComponent(name)}`, { method: 'POST', body: file });
      added += 1;
    });
  }
  if (added) {
    toast(`${plural(added, 'image')} added to #${q.id}`);
    await reloadOpen(q.id);
  }
}

async function deleteAttachment(q, attachmentId) {
  const a = q.attachments.find((x) => x.id === attachmentId);
  if (!(await confirmDialog('Remove this image?', `“${a?.filename}” will be deleted from #${q.id}.`, 'Remove'))) return;
  await run(async () => {
    await api(`/attachments/${attachmentId}`, { method: 'DELETE' });
    await reloadOpen(q.id);
  });
}

// The server's Markdown is the single format: Copy uses it, and so does the prompt sent to Claude in VS Code.
const markdownCache = { key: '', text: '' };

async function loadMarkdown(q) {
  const key = `${q.id}@${q.updated_at}`;
  if (markdownCache.key !== key) {
    const text = await run(async () => {
      const res = await fetch(`/api/questions/${q.id}/markdown`);
      if (!res.ok) throw new Error(`Could not load #${q.id} as Markdown (${res.status})`);
      return res.text();
    });
    if (text === undefined) return;
    Object.assign(markdownCache, { key, text });
  }
  if (state.current?.id !== q.id) return;
  const link = $('#ask-claude');
  link.href = `vscode://anthropic.claude-code/open?prompt=${encodeURIComponent(claudePrompt(q, markdownCache.text))}`;
  link.removeAttribute('aria-disabled');
}

const PROMPT_MAX = 8000;

function claudePrompt(q, markdown) {
  const where = q.repo_path ? ` It came up in \`${q.repo_path}\`${q.branch ? ` on branch \`${q.branch}\`` : ''}.` : '';
  const body = markdown.length > PROMPT_MAX
    ? `${markdown.slice(0, PROMPT_MAX)}\n\n[Cut short. The full question: ${location.origin}/api/questions/${q.id}/markdown]`
    : markdown;
  return [
    `Help me find a solution for open question #${q.id} from the Open Questions app.${where}`,
    'Read the code it concerns, then give me the options with their trade-offs and your recommendation. Do not change any code yet.',
    '',
    body,
  ].join('\n');
}

function step(delta) {
  const i = state.questions.findIndex((q) => q.id === state.openId);
  const next = state.questions[Math.max(0, Math.min(state.questions.length - 1, i + delta))];
  if (!next) return;
  openQuestion(next.id);
  $(`.card[data-id="${next.id}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

// ---------- export: Markdown from the server, PDF through the browser's print dialog ----------

const exportMenuList = (note) => `
  <div class="menu-list" role="menu" hidden>
    <div class="menu-note">${esc(note)}</div>
    <button role="menuitem" data-export="copy">${ICON.copy} Copy as Markdown</button>
    <button role="menuitem" data-export="md">${ICON.download} Download Markdown <span class="sub">.md</span></button>
    <button role="menuitem" data-export="pdf"><span class="glyph" aria-hidden="true">⎙</span> Save as PDF… <span class="sub">print</span></button>
  </div>`;

const exportUrl = (qs) => `/api/export/markdown?${new URLSearchParams(qs.map((q) => ['ids', q.id]))}`;
const exportName = (qs) => (qs.length > 1 ? `${qs.length} questions` : `#${qs[0].id}`);

async function exportQuestions(kind, qs) {
  if (!qs.length) return;
  if (kind === 'md') {
    const a = Object.assign(document.createElement('a'), { href: exportUrl(qs), download: '' });
    document.body.append(a);
    a.click();
    a.remove();
    toast(`Downloading ${exportName(qs)} as Markdown`);
  } else if (kind === 'copy') {
    await run(async () => {
      const res = await fetch(exportUrl(qs));
      if (!res.ok) throw new Error(`Could not export ${exportName(qs)} (${res.status})`);
      await navigator.clipboard.writeText(await res.text());
      toast(`Copied ${exportName(qs)} as Markdown`);
    });
  } else if (kind === 'pdf') printQuestions(qs);
}

function printQuestion(q) {
  const facts = [
    ['Projects', q.projects.map((p) => `<span class="p-badge" style="--c:${esc(p.color)}"><i style="background:${esc(p.color)}"></i>${esc(p.name)}</span>`).join(' ')
      + (q.hybrid ? ' <span class="p-badge hybrid">Hybrid</span>' : '')],
    ['Topics', q.topics.map((t) => `<span class="p-badge topic">#${esc(t)}</span>`).join(' ')],
    ['Asked to', esc(q.asked_to)],
    ['Due', q.due_date ? `${esc(localDay(q.due_date).toLocaleDateString(undefined, { dateStyle: 'medium' }))}${q.overdue ? ' (overdue)' : ''}` : ''],
    ['Asked from', [q.repo_path && `<code>${esc(q.repo_path)}</code>`, q.branch && `branch <code>${esc(q.branch)}</code>`].filter(Boolean).join(' on ')],
    ...[['Duplicate of', q.duplicate_of ? [q.duplicate_of] : []], ['Blocked by', q.blocked_by], ['Blocks', q.blocks]]
      .map(([label, refs]) => [label, refs.map((r) => `#${r.id} ${esc(r.title)} (${STATUS_LABEL[r.status]})`).join('<br>')]),
    ['Links', q.links.map((l) => `${esc(l.label || l.url)}${l.label ? ` <span class="p-url">${esc(l.url)}</span>` : ''}`).join('<br>')],
    ['Created', fullDate(q.created_at)],
    ['Updated', fullDate(q.updated_at)],
    ['Done', q.done_at ? fullDate(q.done_at) : ''],
    ['Link', `${esc(location.origin)}/#id=${q.id}`],
  ].filter(([, v]) => v);
  return `
    <article class="p-q">
      <div class="p-top">#${q.id}${q.kind === 'question' ? '' : ` · ${KIND[q.kind].label}`} <span class="p-pill ${q.status}">${STATUS_LABEL[q.status]}</span> <span class="p-prio ${q.priority}">${PRIORITY_LABEL[q.priority]} priority</span></div>
      <h2>${esc(q.title)}</h2>
      <dl class="p-facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>
      ${q.context ? `<h3>Context</h3><div class="p-prose">${md(q.context)}</div>` : ''}
      ${q.examples.length ? `<h3>Examples</h3>${q.examples.map((e) => `<div class="p-example">${e.label ? `<div class="p-example-label">${esc(e.label)}</div>` : ''}<pre>${esc(e.content)}</pre></div>`).join('')}` : ''}
      ${q.attachments.length ? `<h3>Images</h3><div class="p-shots">${q.attachments.map((a) => `<figure><img src="/api/attachments/${a.id}" alt=""><figcaption>${esc(a.filename)}</figcaption></figure>`).join('')}</div>` : ''}
      ${q.notes.length ? `<h3>Notes</h3><ul class="p-notes">${q.notes.map((n) => `<li><b>${esc(fullDate(n.created_at))}</b><div class="p-prose">${md(n.body)}</div></li>`).join('')}</ul>` : ''}
      <h3>Decision</h3>
      ${q.decision ? `<div class="p-decision p-prose">${md(q.decision)}</div>` : '<p class="p-none">No decision yet.</p>'}
    </article>`;
}

async function printQuestions(qs) {
  const root = $('#print-root');
  const cover = qs.length > 1 ? `
    <header class="p-cover">
      <h1>Open questions</h1>
      <p>${qs.length} questions · ${esc($('#scope-title').textContent.trim())} · exported ${fullDate(new Date())}</p>
      <ol>${qs.map((q) => `<li><b>#${q.id}</b> ${esc(q.title)} <span class="p-pill ${q.status}">${STATUS_LABEL[q.status]}</span></li>`).join('')}</ol>
    </header>` : '';
  root.innerHTML = cover + qs.map(printQuestion).join('');
  // Browsers name the saved PDF after the page title.
  const title = document.title;
  document.title = qs.length > 1 ? `open-questions-${new Date().toISOString().slice(0, 10)}` : `question-${qs[0].id} ${qs[0].title}`;
  addEventListener('afterprint', () => { document.title = title; root.innerHTML = ''; }, { once: true });
  // Images must be loaded before the print dialog takes its snapshot of the page.
  await Promise.all($$('img', root).map((img) => img.decode().catch(() => {})));
  window.print();
}

// ---------- dropdown menus ----------

function closeMenus(except = null) {
  $$('.menu-list:not([hidden])').forEach((list) => {
    if (list === except) return;
    list.hidden = true;
    list.previousElementSibling?.setAttribute('aria-expanded', 'false');
  });
}

function toggleMenu(trigger) {
  const list = trigger.nextElementSibling;
  closeMenus(list);
  list.hidden = !list.hidden;
  trigger.setAttribute('aria-expanded', String(!list.hidden));
  if (!list.hidden) ($('[role^="menuitem"][aria-checked="true"]', list) || $('[role^="menuitem"]', list))?.focus();
}

// ---------- selection and bulk actions ----------

const selectedQuestions = () => state.questions.filter((q) => state.selected.has(q.id));
// What the list's Export acts on: the selection, or every question shown.
const exportTargets = () => (state.selected.size ? selectedQuestions() : state.questions);

function renderSelection() {
  const n = state.selected.size;
  const shown = state.questions.length;
  document.body.classList.toggle('selecting', n > 0);
  $$('.card').forEach((card) => {
    const on = state.selected.has(Number(card.dataset.id));
    card.classList.toggle('picked', on);
    $('[data-select]', card).setAttribute('aria-checked', String(on));
  });
  const head = $('#list-head');
  head.hidden = !shown;
  head.classList.toggle('active', n > 0);
  $('#select-all').setAttribute('aria-checked', n === 0 ? 'false' : n === shown ? 'true' : 'mixed');
  $('#list-count').textContent = n ? `${n} of ${shown} selected` : plural(shown, kindOne(state.filters.kind));
  $('#bulk-actions').hidden = !n;
  $('#select-none').hidden = !n;
  $('#bulk-delete').hidden = !n;
  $('#list-export .menu-note').textContent = n ? `${n} selected` : `All ${shown} shown`;
}

function togglePick(id, range = false) {
  const ids = state.questions.map((q) => q.id);
  const on = !state.selected.has(id);
  let targets = [id];
  if (range && ids.includes(state.lastPicked)) {
    const [a, b] = [ids.indexOf(state.lastPicked), ids.indexOf(id)].sort((x, y) => x - y);
    targets = ids.slice(a, b + 1);
  }
  targets.forEach((t) => (on ? state.selected.add(t) : state.selected.delete(t)));
  state.lastPicked = id;
  renderSelection();
}

function selectAll(on) {
  state.selected = new Set(on ? state.questions.map((q) => q.id) : []);
  state.lastPicked = null;
  renderSelection();
}

async function afterBulk(ids) {
  await refresh();
  if (state.openId && ids.includes(state.openId)) openQuestion(state.openId);
}

// One request changes them all; Undo puts back only what really changed on each.
async function bulkUpdate(changes, message) {
  const qs = selectedQuestions();
  if (!qs.length) return;
  const ids = qs.map((q) => q.id);
  const keys = ['status', 'priority', 'topics'].filter((k) => (k === 'topics' ? changes.add_topics || changes.remove_topics : changes[k]));
  await run(async () => {
    const after = await api('/questions/bulk/update', { method: 'POST', body: { ids, ...changes } });
    const undo = after.map((q, i) => [q.id, Object.fromEntries(keys
      .filter((k) => JSON.stringify(q[k]) !== JSON.stringify(qs[i][k])).map((k) => [k, qs[i][k]]))])
      .filter(([, body]) => Object.keys(body).length);
    await afterBulk(ids);
    if (!undo.length) return toast('Nothing to change: they already had that');
    toast(message(undo.length), {
      action: 'Undo',
      onAction: () => run(async () => {
        await Promise.all(undo.map(([id, body]) => api(`/questions/${id}`, { method: 'PATCH', body })));
        await afterBulk(ids);
      }),
    });
  });
}

// Deleting moves questions to the trash, so it asks nothing first and offers Undo instead.
async function trashQuestions(ids) {
  const list = ids.map((id) => `#${id}`).join(', ');
  await run(async () => {
    await api('/questions/bulk/delete', { method: 'POST', body: { ids } });
    if (ids.includes(state.openId)) closeDrawer();
    ids.forEach((id) => state.selected.delete(id));
    toast(`${list} moved to the trash`, { action: 'Undo', ms: 8000, onAction: () => restoreFromTrash(ids, { open: ids.length === 1 }) });
    await refresh();
  });
}

const bulkDelete = () => state.selected.size && trashQuestions(selectedQuestions().map((q) => q.id));

function openBulkTopics() {
  const n = state.selected.size;
  const form = $('#bulk-topics-form');
  form.reset();
  $('#bulk-topics-title').textContent = `Topics on ${n} question${n > 1 ? 's' : ''}`;
  $('#bulk-topics-dialog').showModal();
  form.topic.focus();
}

function bulkTopic(mode) {
  const input = $('#bulk-topics-form').topic;
  const topic = input.value.trim().replace(/^#/, '');
  input.classList.toggle('invalid', !topic);
  if (!topic) return input.focus();
  $('#bulk-topics-dialog').close();
  return mode === 'add'
    ? bulkUpdate({ add_topics: [topic] }, (n) => `#${topic} added to ${n}`)
    : bulkUpdate({ remove_topics: [topic] }, (n) => `#${topic} removed from ${n}`);
}

// ---------- mutations ----------

async function patchQuestion(id, body) {
  const q = await api(`/questions/${id}`, { method: 'PATCH', body });
  if (state.openId === id) renderDrawer(q);
  await refresh();
  return q;
}

async function setStatus(q, status, { undoable = true } = {}) {
  const prev = { status: q.status };
  await run(async () => {
    await patchQuestion(q.id, { status });
    if (undoable) {
      toast(status === 'done' ? `#${q.id} marked done` : `#${q.id} moved to ${STATUS_LABEL[status]}`, {
        action: 'Undo',
        onAction: () => run(() => patchQuestion(q.id, prev)),
      });
    }
  });
}

const deleteQuestion = (q) => trashQuestions([q.id]);

// ---------- question editor ----------

const editor = { id: null, projects: new Set(), topics: [], pickers: null, texts: null, similar: [] };

function renderProjectPicker() {
  $('#project-picker').innerHTML = state.projects.length
    ? state.projects.map((p) => `<button type="button" class="chip project${editor.projects.has(p.name) ? ' active' : ''}" style="--c:${esc(p.color)}" data-pick="${esc(p.name)}" aria-pressed="${editor.projects.has(p.name)}"><span class="dot" style="background:${esc(p.color)}"></span>${esc(p.name)}</button>`).join('')
      + '<button type="button" class="chip" data-new-project>＋ New project</button>'
    : '<button type="button" class="btn small" data-new-project>＋ Create a project first</button>';
  // Label suggestions for examples follow the projects picked: "Mobile app accepts", "Mobile app refuses"…
  const labels = [...[...editor.projects].flatMap((n) => [`${n} accepts`, `${n} refuses`, `${n} returns`]),
    'Accepted', 'Refused', 'Expected', 'Actual', 'Current behaviour', 'Proposed'];
  $('#example-labels').innerHTML = labels.map((l) => `<option value="${esc(l)}">`).join('');
}

function renderTopicTags() {
  const box = $('#topic-input');
  $$('.chip', box).forEach((c) => c.remove());
  const input = $('input', box);
  editor.topics.forEach((t, i) => {
    const chip = document.createElement('span');
    chip.className = 'chip topic';
    chip.innerHTML = `${esc(t)}<button type="button" data-untag="${i}" aria-label="Remove ${esc(t)}">✕</button>`;
    box.insertBefore(chip, input);
  });
}

function addTopic(name) {
  const t = name.trim().replace(/^#/, '').slice(0, 60);
  if (t && !editor.topics.some((x) => x.toLowerCase() === t.toLowerCase())) editor.topics.push(t);
  renderTopicTags();
}

// Plain text boxes (example values) grow with their content, up to a limit.
function grow(ta) {
  ta.style.height = 'auto';
  ta.style.height = `${Math.min(ta.scrollHeight + 2, 320)}px`;
}

function renumberExamples() {
  const cards = $$('.example-card');
  cards.forEach((card, i) => {
    $('.example-num', card).textContent = i + 1;
    $('[data-move-example="-1"]', card).disabled = i === 0;
    $('[data-move-example="1"]', card).disabled = i === cards.length - 1;
  });
  $('#add-example').textContent = cards.length ? '＋ Add another example' : '＋ Add an example';
}

function addExampleRow(e = { label: '', content: '' }, focus = false) {
  const card = document.createElement('div');
  card.className = 'example-card';
  card.innerHTML = `
    <div class="example-card-head">
      <span class="example-num" aria-hidden="true"></span>
      <input class="example-label" placeholder="Label, e.g. Service A accepts" maxlength="120" value="${esc(e.label)}" list="example-labels" aria-label="Example label">
      <div class="example-tools">
        <button type="button" class="icon-btn" data-move-example="-1" title="Move up" aria-label="Move example up">${ICON.up}</button>
        <button type="button" class="icon-btn" data-move-example="1" title="Move down" aria-label="Move example down">${ICON.down}</button>
        <button type="button" class="icon-btn" data-remove-example title="Remove" aria-label="Remove example">${ICON.close}</button>
      </div>
    </div>
    <textarea class="example-content" rows="2" maxlength="20000" spellcheck="false" aria-label="Example value"
              placeholder="The value, request, response or error message">${esc(e.content)}</textarea>`;
  $('#example-rows').append(card);
  renumberExamples();
  if (focus) $('input', card).focus();
}

function addLinkRow(l = { label: '', url: '' }, focus = false) {
  const row = document.createElement('div');
  row.className = 'link-row';
  row.innerHTML = `
    <span class="link-icon" aria-hidden="true">${ICON.link}</span>
    <input class="link-label" placeholder="Label, e.g. TICKET-123" maxlength="120" value="${esc(l.label)}" aria-label="Link label">
    <input class="link-url" type="url" placeholder="https://…" maxlength="2000" value="${esc(l.url)}" spellcheck="false" aria-label="Link address">
    <button type="button" class="icon-btn" data-remove-link title="Remove" aria-label="Remove link">${ICON.close}</button>`;
  $('#link-rows').append(row);
  if (focus) $('input', row).focus();
}

// The rich text boxes and question pickers of the editor, made once.
function editorParts() {
  if (!editor.texts) {
    const repo = () => $('#editor-form').repo_path.value.trim();
    editor.texts = [markdownEditor($('#q-context'), { repo }), markdownEditor($('#q-decision'), { repo })];
    const exclude = () => (editor.id ? [editor.id] : []);
    editor.pickers = {
      blocked: questionPicker($('#blocked-picker'), { multiple: true, exclude }),
      duplicate: questionPicker($('#duplicate-picker'), { exclude }),
    };
  }
  return editor;
}

// While a new question is typed, list existing ones with a similar title, so a duplicate is not saved.
let similarController;
const checkSimilar = debounce(async () => {
  const form = $('#editor-form');
  const box = $('#similar');
  const title = form.title.value.trim();
  similarController?.abort();
  if (editor.id || title.length < 8) { box.hidden = true; return; }
  similarController = new AbortController();
  const found = await run(() => api(`/questions/similar?${new URLSearchParams({ title })}`, { signal: similarController.signal }));
  if (!found || form.title.value.trim() !== title) return;
  editor.similar = found;
  box.hidden = !found.length;
  box.innerHTML = `
    <div class="similar-head">Similar items already exist. Is yours one of these?</div>
    ${found.map((s) => `
      <div class="similar-item">
        <span class="status-dot ${s.status}" title="${STATUS_LABEL[s.status]}"></span>
        <a href="/#id=${s.id}" target="_blank" rel="noopener" title="Open #${s.id} in a new tab"><b>#${s.id}</b> ${esc(s.title)}</a>
        <button type="button" class="link-btn" data-mark-dup="${s.id}" title="Save yours as a duplicate of #${s.id}">Mark as duplicate</button>
        ${s.decision ? `<div class="similar-decision"><span class="excerpt-tag">Decision</span> ${excerpt(s.decision)}</div>` : ''}
      </div>`).join('')}`;
}, 350);

// The editor's title, button and prompt follow the type picked.
function showKind() {
  const form = $('#editor-form');
  const kind = KIND[form.kind.value];
  $('#editor-title').textContent = editor.id ? `Edit #${editor.id}` : `New ${kind.one}`;
  $('#editor-save').textContent = editor.id ? 'Save changes' : `Create ${kind.one}`;
  form.title.placeholder = kind.prompt;
}

function openEditor(q = null) {
  const form = $('#editor-form');
  const { texts, pickers } = editorParts();
  form.reset();
  $$('.invalid', form).forEach((el) => el.classList.remove('invalid'));
  editor.id = q?.id ?? null;
  const preset = state.projects.find((p) => p.id === state.filters.project);
  editor.projects = new Set(q ? q.projects.map((p) => p.name) : preset ? [preset.name] : []);
  editor.topics = q ? [...q.topics] : state.filters.topic ? [state.filters.topic] : [];
  form.kind.value = q?.kind ?? (state.filters.kind || 'question');
  showKind();
  // A new question starts open and undecided; status and decision are set from its panel later.
  $('#status-field').hidden = !q;
  $('#decision-section').hidden = !q;
  form.title.value = q?.title ?? '';
  form.context.value = q?.context ?? '';
  form.status.value = q?.status ?? 'open';
  form.priority.value = q?.priority ?? 'normal';
  form.asked_to.value = q?.asked_to ?? '';
  form.decision.value = q?.decision ?? '';
  form.repo_path.value = q?.repo_path ?? '';
  form.branch.value = q?.branch ?? '';
  form.due_date.value = q?.due_date ?? '';
  $('#source-fields').open = Boolean(q?.repo_path || q?.branch);
  pickers.blocked.set(q?.blocked_by ?? []);
  pickers.duplicate.set(q?.duplicate_of ? [q.duplicate_of] : []);
  $('#example-rows').innerHTML = '';
  (q ? q.examples : [{ label: '', content: '' }]).forEach((e) => addExampleRow(e));
  renumberExamples();
  $('#link-rows').innerHTML = '';
  (q?.links ?? []).forEach((l) => addLinkRow(l));
  $('#similar').hidden = true;
  renderProjectPicker();
  renderTopicTags();
  texts.forEach((t) => t.reset());
  editor.snapshot = editorSnapshot();
  $('#editor').showModal();
  // Sizes depend on layout, which exists only once the dialog is shown.
  texts.forEach((t) => t.refresh());
  $$('.example-content').forEach(grow);
  form.title.focus();
}

function editorBody() {
  const form = $('#editor-form');
  const body = {
    title: form.title.value,
    context: form.context.value,
    kind: form.kind.value,
    priority: form.priority.value,
    asked_to: form.asked_to.value,
    repo_path: form.repo_path.value,
    branch: form.branch.value,
    projects: [...editor.projects],
    topics: editor.topics,
    examples: $$('.example-card').map((c) => ({ label: $('.example-label', c).value, content: $('.example-content', c).value }))
      .filter((e) => e.content.trim() || e.label.trim())
      .map((e) => ({ label: e.label, content: e.content.trim() ? e.content : e.label })),
    links: $$('.link-row').map((r) => ({ label: $('.link-label', r).value, url: $('.link-url', r).value.trim() }))
      .filter((l) => l.url || l.label.trim()),
    due_date: form.due_date.value || null,
    blocked_by: editor.pickers.blocked.get().map((x) => x.id),
    duplicate_of: editor.pickers.duplicate.get()[0]?.id ?? null,
  };
  if (editor.id) Object.assign(body, { status: form.status.value, decision: form.decision.value });
  return body;
}

// What the editor held when it opened, so closing it can tell whether anything would be lost.
const editorSnapshot = () => JSON.stringify([editorBody(), $('#topic-input input').value.trim()]);

async function closeEditor() {
  if (editorSnapshot() !== editor.snapshot
      && !(await confirmDialog('Discard your changes?', 'What you typed in this question will be lost.', 'Discard'))) return;
  $('#editor').close();
}

async function saveEditor() {
  const form = $('#editor-form');
  const pending = $('#topic-input input');
  if (pending.value.trim()) { addTopic(pending.value); pending.value = ''; }

  form.title.classList.toggle('invalid', !form.title.value.trim());
  $('#project-picker').classList.toggle('invalid', editor.projects.size === 0);
  if (!form.title.value.trim()) { form.title.focus(); return toast('Write the question first', { error: true }); }
  if (editor.projects.size === 0) return toast('Pick at least one project', { error: true });
  const badUrls = $$('.link-row').filter((r) => {
    const url = $('.link-url', r);
    const bad = Boolean(url.value.trim() || $('.link-label', r).value.trim()) && !/^https?:\/\/\S+$/.test(url.value.trim());
    url.classList.toggle('invalid', bad);
    return bad;
  });
  if (badUrls.length) { $('.link-url', badUrls[0]).focus(); return toast('A link needs a web address starting with https:// or http://', { error: true }); }

  const body = editorBody();
  const save = $('#editor-save');
  save.disabled = true;
  await run(async () => {
    const q = editor.id
      ? await api(`/questions/${editor.id}`, { method: 'PATCH', body })
      : await api('/questions', { method: 'POST', body });
    $('#editor').close();
    toast(editor.id ? `#${q.id} saved` : `#${q.id} created`);
    await refresh();
    openQuestion(q.id);
  });
  save.disabled = false;
}

// ---------- project dialog ----------

const projectEditor = { id: null, color: COLORS[0], fromEditor: false };

function openProjectDialog(project = null, fromEditor = false) {
  const form = $('#project-form');
  form.reset();
  projectEditor.id = project?.id ?? null;
  projectEditor.fromEditor = fromEditor;
  projectEditor.color = project?.color ?? COLORS[state.projects.length % COLORS.length];
  form.name.value = project?.name ?? '';
  form.name.classList.remove('invalid');
  $('#project-dialog-title').textContent = project ? 'Edit project' : 'New project';
  $('#delete-project').hidden = !project;
  renderSwatches();
  $('#project-dialog').showModal();
  form.name.focus();
}

function renderSwatches() {
  $('#swatches').innerHTML = COLORS.map((c) => `<button type="button" class="swatch${c === projectEditor.color ? ' active' : ''}" style="--c:${c}" data-color="${c}" aria-label="Colour ${c}"></button>`).join('');
}

async function saveProject() {
  const form = $('#project-form');
  const name = form.name.value.trim();
  form.name.classList.toggle('invalid', !name);
  if (!name) return form.name.focus();
  await run(async () => {
    const body = { name, color: projectEditor.color };
    const p = projectEditor.id
      ? await api(`/projects/${projectEditor.id}`, { method: 'PATCH', body })
      : await api('/projects', { method: 'POST', body });
    $('#project-dialog').close();
    toast(projectEditor.id ? 'Project saved' : `Project “${p.name}” created`);
    await refresh();
    if (state.current) openQuestion(state.current.id);
    if (projectEditor.fromEditor) { editor.projects.add(p.name); renderProjectPicker(); }
  });
}

async function deleteProject() {
  const p = state.projects.find((x) => x.id === projectEditor.id);
  if (!p) return;
  $('#project-dialog').close();
  if (!(await confirmDialog(`Delete project “${p.name}”?`, p.total_count ? `It still has ${p.total_count} question(s), so it cannot be deleted until they are moved or deleted.` : 'It has no questions.'))) return;
  await run(async () => {
    await api(`/projects/${p.id}`, { method: 'DELETE' });
    toast(`Project “${p.name}” deleted`);
    if (state.filters.project === p.id) state.filters.project = null;
    writeHash();
    await refresh();
  });
}

// ---------- events ----------

function bindEvents() {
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

  $('#list').addEventListener('click', (e) => {
    const trashed = e.target.closest('[data-trash-id]');
    if (trashed) {
      const id = Number(trashed.dataset.trashId);
      if (e.target.closest('[data-restore]')) restoreFromTrash([id]);
      else if (e.target.closest('[data-purge]')) purgeFromTrash([id]);
      return;
    }
    const card = e.target.closest('.card');
    if (!card) return;
    const q = state.questions.find((x) => x.id === Number(card.dataset.id));
    if (e.target.closest('[data-select]') || e.ctrlKey || e.metaKey || (e.shiftKey && state.selected.size)) {
      return togglePick(q.id, e.shiftKey);
    }
    if (e.target.closest('[data-toggle-done]')) return setStatus(q, q.status === 'done' ? 'open' : 'done');
    openQuestion(q.id);
  });
  // Shift-click picks a range; keep the browser from selecting text across the cards.
  $('#list').addEventListener('mousedown', (e) => { if (e.shiftKey) e.preventDefault(); });

  $('#list-export').innerHTML = `<button class="btn small" data-menu aria-haspopup="menu" aria-expanded="false">${ICON.download} Export <span class="caret" aria-hidden="true"></span></button>${exportMenuList('')}`;
  $('#list-head').addEventListener('click', (e) => {
    const t = e.target;
    if (t.closest('#select-all')) selectAll(state.selected.size !== state.questions.length);
    else if (t.closest('#select-none')) selectAll(false);
    else if (t.closest('[data-bulk-status]')) {
      const s = t.closest('[data-bulk-status]').dataset.bulkStatus;
      bulkUpdate({ status: s }, (n) => `${n} moved to ${STATUS_LABEL[s]}`);
    } else if (t.closest('[data-bulk-priority]')) {
      const p = t.closest('[data-bulk-priority]').dataset.bulkPriority;
      bulkUpdate({ priority: p }, (n) => `${n} set to ${PRIORITY_LABEL[p]} priority`);
    } else if (t.closest('#bulk-topics')) openBulkTopics();
    else if (t.closest('#bulk-delete')) bulkDelete();
    else if (t.closest('[data-export]')) exportQuestions(t.closest('[data-export]').dataset.export, exportTargets());
  });
  $('#empty-trash').addEventListener('click', () => purgeFromTrash(null));
  $('#bulk-topics-form').addEventListener('submit', (e) => { e.preventDefault(); bulkTopic('add'); });
  $('#bulk-topic-remove').addEventListener('click', () => bulkTopic('remove'));

  // Dropdown menus: a trigger toggles its list; picking an item or clicking elsewhere closes it.
  document.addEventListener('click', (e) => {
    const trigger = e.target.closest('[data-menu]');
    if (trigger) return toggleMenu(trigger);
    if (!e.target.closest('.menu-list') || e.target.closest('[role^="menuitem"]')) closeMenus();
  });
  document.addEventListener('keydown', (e) => {
    const list = e.target.closest?.('.menu-list');
    if (!list) return;
    const items = $$('[role^="menuitem"]', list);
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const i = items.indexOf(e.target);
      items[(i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      e.stopImmediatePropagation();
      closeMenus();
      list.previousElementSibling.focus();
    }
  });
  $('#scope-title').addEventListener('click', (e) => {
    const edit = e.target.closest('[data-edit-project]');
    if (edit) openProjectDialog(state.projects.find((p) => p.id === Number(edit.dataset.editProject)));
  });
  $('#list').addEventListener('keydown', (e) => {
    const card = e.target.closest('.card');
    if (card && e.key === 'Enter') openQuestion(Number(card.dataset.id));
  });

  $('#drawer').addEventListener('click', async (e) => {
    const q = state.current;
    if (!q) return;
    const statusBtn = e.target.closest('[data-status-value]');
    const nav = e.target.closest('[data-nav]');
    if (statusBtn) { if (statusBtn.dataset.statusValue !== q.status) setStatus(q, statusBtn.dataset.statusValue); }
    else if (nav) step(Number(nav.dataset.nav));
    else if (e.target.closest('[data-copy-link]')) {
      await run(async () => { await navigator.clipboard.writeText(`${location.origin}/#id=${q.id}`); toast('Link copied'); });
    } else if (e.target.closest('[data-close-drawer]')) closeDrawer();
    else if (e.target.closest('[data-edit]')) openEditor(q);
    else if (e.target.closest('[data-delete]')) deleteQuestion(q);
    else if (e.target.closest('[data-reopen]')) setStatus(q, 'open');
    else if (e.target.closest('[data-export]')) exportQuestions(e.target.closest('[data-export]').dataset.export, [q]);
    else if (e.target.closest('[data-open-q]')) openQuestion(Number(e.target.closest('[data-open-q]').dataset.openQ));
    else if (e.target.closest('[data-add-note]')) addNote(q);
    else if (e.target.closest('[data-delete-note]')) deleteNote(q, Number(e.target.closest('[data-delete-note]').dataset.deleteNote));
    else if (e.target.closest('[data-delete-attachment]')) deleteAttachment(q, Number(e.target.closest('[data-delete-attachment]').dataset.deleteAttachment));
    else if (e.target.closest('[data-decide]')) {
      $('#decide-box').hidden = false;
      $('#decide-text').focus();
    } else if (e.target.closest('[data-decide-cancel]')) $('#decide-box').hidden = true;
    else if (e.target.closest('[data-decide-save]')) {
      const decision = $('#decide-text').value;
      if (!decision.trim()) return toast('Write the decision first', { error: true });
      await run(async () => { await patchQuestion(q.id, { status: 'done', decision }); toast(`#${q.id} decided and done`); });
    }
  });
  $('#drawer').addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' || !(e.ctrlKey || e.metaKey)) return;
    if (e.target.id === 'decide-text') $('[data-decide-save]').click();
    else if (e.target.id === 'note-text') { e.preventDefault(); addNote(state.current); }
  });
  $('#drawer').addEventListener('change', (e) => {
    if (e.target.id === 'attach-input' && state.current) uploadImages(state.current, e.target.files);
  });
  // <details> fires toggle on itself only, so listen in the capture phase.
  $('#drawer').addEventListener('toggle', (e) => {
    if (e.target.id !== 'history' || !state.current) return;
    historyUi.openFor = e.target.open ? state.current.id : null;
    if (e.target.open) loadHistory(state.current);
  }, true);

  // Images: paste a screenshot anywhere while a question is open, or drop files on its panel.
  document.addEventListener('paste', (e) => {
    if (!state.current || document.querySelector('dialog[open]')) return;
    const files = [...(e.clipboardData?.files ?? [])].filter((f) => f.type.startsWith('image/'));
    if (!files.length) return;
    e.preventDefault();
    uploadImages(state.current, files);
  });
  const drawer = $('#drawer');
  drawer.addEventListener('dragover', (e) => {
    if (!e.dataTransfer?.types.includes('Files')) return;
    e.preventDefault();
    drawer.classList.add('dropping');
  });
  drawer.addEventListener('dragleave', (e) => { if (!drawer.contains(e.relatedTarget)) drawer.classList.remove('dropping'); });
  drawer.addEventListener('drop', (e) => {
    drawer.classList.remove('dropping');
    if (!e.dataTransfer?.files.length || !state.current) return;
    e.preventDefault();
    uploadImages(state.current, e.dataTransfer.files);
  });

  // Dialogs. The question editor asks before it throws typed text away (close button, backdrop or Esc).
  const closeDialog = (dlg) => (dlg.id === 'editor' ? closeEditor() : dlg.close());
  $$('dialog [data-close]').forEach((b) => b.addEventListener('click', () => closeDialog(b.closest('dialog'))));
  $$('dialog.modal').forEach((dlg) => dlg.addEventListener('click', (e) => { if (e.target === dlg) closeDialog(dlg); }));
  $('#editor').addEventListener('cancel', (e) => { e.preventDefault(); closeEditor(); });

  // Theme, narrow-screen menu, shortcuts list
  $('#theme-switch').addEventListener('click', (e) => {
    const b = e.target.closest('[data-theme-pref]');
    if (!b) return;
    localStorage.setItem('oq-theme', b.dataset.themePref);
    applyTheme();
  });
  darkQuery.addEventListener('change', applyTheme);
  $('#menu').addEventListener('click', () => setNavOpen(!document.body.classList.contains('nav-open')));
  $('#scrim').addEventListener('click', () => setNavOpen(false));
  document.addEventListener('click', (e) => { if (e.target.closest('[data-shortcuts]')) $('#shortcuts').showModal(); });

  const form = $('#editor-form');
  form.addEventListener('submit', (e) => { e.preventDefault(); saveEditor(); });
  form.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); saveEditor(); }
  });
  $('#project-picker').addEventListener('click', (e) => {
    if (e.target.closest('[data-new-project]')) return openProjectDialog(null, true);
    const chip = e.target.closest('[data-pick]');
    if (!chip) return;
    const name = chip.dataset.pick;
    editor.projects.has(name) ? editor.projects.delete(name) : editor.projects.add(name);
    $('#project-picker').classList.remove('invalid');
    renderProjectPicker();
  });
  const topicInput = $('#topic-input input');
  topicInput.addEventListener('keydown', (e) => {
    if ((e.key === 'Enter' || e.key === ',') && topicInput.value.trim()) {
      e.preventDefault();
      addTopic(topicInput.value);
      topicInput.value = '';
    } else if (e.key === 'Enter') e.preventDefault();
    else if (e.key === 'Backspace' && !topicInput.value && editor.topics.length) {
      editor.topics.pop();
      renderTopicTags();
    }
  });
  // Picking from the datalist fires input without a keypress.
  topicInput.addEventListener('input', (e) => {
    if (!e.inputType && state.topics.some((t) => t.name === topicInput.value)) { addTopic(topicInput.value); topicInput.value = ''; }
  });
  $('#topic-input').addEventListener('click', (e) => {
    const x = e.target.closest('[data-untag]');
    if (x) { editor.topics.splice(Number(x.dataset.untag), 1); renderTopicTags(); }
    topicInput.focus();
  });
  $('#add-example').addEventListener('click', () => addExampleRow(undefined, true));
  $('#example-rows').addEventListener('click', (e) => {
    const card = e.target.closest('.example-card');
    if (!card) return;
    const move = e.target.closest('[data-move-example]');
    if (e.target.closest('[data-remove-example]')) {
      const next = card.nextElementSibling || card.previousElementSibling;
      card.remove();
      renumberExamples();
      (next ? $('.example-label', next) : $('#add-example')).focus();
    } else if (move) {
      const before = move.dataset.moveExample === '-1';
      const sibling = before ? card.previousElementSibling : card.nextElementSibling;
      if (sibling) {
        before ? sibling.before(card) : sibling.after(card);
        renumberExamples();
        move.disabled ? $('.example-label', card).focus() : move.focus();
      }
    }
  });
  $('#example-rows').addEventListener('input', (e) => { if (e.target.matches('.example-content')) grow(e.target); });
  $('#add-link').addEventListener('click', () => addLinkRow(undefined, true));
  $('#link-rows').addEventListener('click', (e) => {
    if (e.target.closest('[data-remove-link]')) e.target.closest('.link-row').remove();
  });
  form.title.addEventListener('input', checkSimilar);
  $$('input[name="kind"]', form).forEach((r) => r.addEventListener('change', showKind));
  $('#similar').addEventListener('click', (e) => {
    const mark = e.target.closest('[data-mark-dup]');
    const original = mark && editor.similar.find((s) => s.id === Number(mark.dataset.markDup));
    if (!original) return;
    editor.pickers.duplicate.set([original]);
    toast(`Will be saved as a duplicate of #${original.id}`);
  });

  $('#project-form').addEventListener('submit', (e) => { e.preventDefault(); saveProject(); });
  $('#swatches').addEventListener('click', (e) => {
    const s = e.target.closest('[data-color]');
    if (s) { projectEditor.color = s.dataset.color; renderSwatches(); }
  });
  $('#delete-project').addEventListener('click', deleteProject);

  // Keyboard shortcuts
  document.addEventListener('keydown', (e) => {
    if (document.querySelector('dialog[open]')) return;
    const typing = e.target.closest('input, textarea, select, [contenteditable]');
    if (e.key === 'Escape' && $('.menu-list:not([hidden])')) return closeMenus();
    if (e.key === 'Escape' && document.body.classList.contains('nav-open')) return setNavOpen(false);
    if (e.key === 'Escape' && state.openId && !typing) return closeDrawer();
    if (e.key === 'Escape' && state.selected.size && !typing) return selectAll(false);
    if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
    const key = e.key.toLowerCase();
    if (e.key === '/') { e.preventDefault(); $('#search').focus(); }
    else if (e.key === '?') { e.preventDefault(); $('#shortcuts').showModal(); }
    else if (key === 'n') { e.preventDefault(); openEditor(); }
    else if (key === 'e' && state.current) { e.preventDefault(); openEditor(state.current); }
    else if (key === 'd' && state.current) { e.preventDefault(); setStatus(state.current, state.current.status === 'done' ? 'open' : 'done'); }
    else if (key === 'j' || key === 'k') step(key === 'j' ? 1 : -1);
    else if (key === 'x') {
      const id = Number(document.activeElement?.closest?.('.card')?.dataset.id) || state.openId;
      if (id && state.questions.some((q) => q.id === id)) togglePick(id, e.shiftKey);
    }
  });
}

// ---------- start ----------

function renderSkeleton() {
  $('#list').innerHTML = '<div class="skeleton"></div>'.repeat(4);
}

applyTheme();
readHash();
renderSkeleton();
bindEvents();
renderScope();
await refresh();
if (state.openId) openQuestion(state.openId);
