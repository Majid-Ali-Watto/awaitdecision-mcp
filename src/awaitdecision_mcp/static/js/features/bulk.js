// Bulk actions on the picked questions: status, priority, topics, delete, export.

import { ICON, PRIORITY_LABEL, STATUS_LABEL } from '../core/constants.js';
import { refresh } from '../core/data.js';
import { state } from '../core/state.js';
import { api } from '../lib/api.js';
import { run, toast } from '../lib/ui.js';
import { $ } from '../lib/util.js';
import { trashQuestions } from './actions.js';
import { openQuestion } from './drawer.js';
import { exportMenuList, exportQuestions } from './export.js';
import { exportTargets, selectAll, selectedQuestions } from './selection.js';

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

// The list head: select all, bulk actions and export.
export function bindBulk() {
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
  $('#bulk-topics-form').addEventListener('submit', (e) => { e.preventDefault(); bulkTopic('add'); });
  $('#bulk-topic-remove').addEventListener('click', () => bulkTopic('remove'));
}
