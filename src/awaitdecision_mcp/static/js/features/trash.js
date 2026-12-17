// The trash: deleted questions, restored or deleted forever.

import { kindBadge, projectChip } from '../core/components.js';
import { STATUS_LABEL } from '../core/constants.js';
import { refresh } from '../core/data.js';
import { state } from '../core/state.js';
import { api } from '../lib/api.js';
import { ago, fullDate } from '../lib/format.js';
import { confirmDialog, run, toast } from '../lib/ui.js';
import { $, esc, plural } from '../lib/util.js';
import { openQuestion } from './drawer.js';

export function renderTrash() {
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

export async function restoreFromTrash(ids, { open = false } = {}) {
  await run(async () => {
    await api('/trash/restore', { method: 'POST', body: { ids } });
    toast(`${ids.map((id) => `#${id}`).join(', ')} restored`);
    await refresh();
    if (open && ids.length === 1) openQuestion(ids[0]);
  });
}

export async function purgeFromTrash(ids) {
  const what = ids ? ids.map((id) => `#${id}`).join(', ') : `All ${plural(state.trash.length, 'question')}`;
  if (!(await confirmDialog(ids ? `Delete ${what} forever?` : 'Empty the trash?', `${what} will be deleted for good, with their notes, images and history. This cannot be undone.`, 'Delete forever'))) return;
  await run(async () => {
    await (ids ? api('/trash/purge', { method: 'POST', body: { ids } }) : api('/trash', { method: 'DELETE' }));
    toast(ids ? `${what} deleted forever` : 'Trash emptied');
    await refresh();
  });
}

// The trash's Empty button.
export function bindTrash() {
  $('#empty-trash').addEventListener('click', () => purgeFromTrash(null));
}
