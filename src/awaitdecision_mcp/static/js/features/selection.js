// Picking questions in the list for a bulk action.

import { kindOne } from '../core/constants.js';
import { state } from '../core/state.js';
import { $, $$, plural } from '../lib/util.js';

// ---------- selection and bulk actions ----------

export const selectedQuestions = () => state.questions.filter((q) => state.selected.has(q.id));
// What the list's Export acts on: the selection, or every question shown.
export const exportTargets = () => (state.selected.size ? selectedQuestions() : state.questions);

export function renderSelection() {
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

export function togglePick(id, range = false) {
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

export function selectAll(on) {
  state.selected = new Set(on ? state.questions.map((q) => q.id) : []);
  state.lastPicked = null;
  renderSelection();
}
