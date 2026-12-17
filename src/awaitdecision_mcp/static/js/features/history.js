// A question's history of changes, shown in its panel.

import { PRIORITY_LABEL, STATUS_LABEL } from '../core/constants.js';
import { state } from '../core/state.js';
import { api } from '../lib/api.js';
import { ago, fullDate } from '../lib/format.js';
import { run } from '../lib/ui.js';
import { $, esc } from '../lib/util.js';

export const historyUi = { openFor: null }; // the question whose history panel is open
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

export async function loadHistory(q) {
  const box = $('#history .history-list');
  const changes = await run(() => api(`/questions/${q.id}/history`));
  if (!changes || state.current?.id !== q.id || !box.isConnected) return;
  box.innerHTML = `<ol>${changes.slice().reverse().map((c) => `
    <li><time title="${esc(fullDate(c.at))}">${ago(c.at)}</time><div>${changeText(c)}</div></li>`).join('')}</ol>`;
}
