// The list of question cards.

import { flagsHtml, highlight, highlightHtml, kindBadge, projectChip, topicChip } from '../core/components.js';
import { KIND, kindOne, PRIORITY_LABEL, STATUS_LABEL } from '../core/constants.js';
import { state } from '../core/state.js';
import { ago, fullDate } from '../lib/format.js';
import { excerpt } from '../lib/markdown.js';
import { $, esc, plural } from '../lib/util.js';
import { setStatus } from './actions.js';
import { openQuestion } from './drawer.js';
import { renderSelection, togglePick } from './selection.js';
import { purgeFromTrash, restoreFromTrash } from './trash.js';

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

export function renderList() {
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

// Cards: open, pick for a bulk action, mark done.
export function bindList() {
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
  $('#list').addEventListener('keydown', (e) => {
    const card = e.target.closest('.card');
    if (card && e.key === 'Enter') openQuestion(Number(card.dataset.id));
  });
}
