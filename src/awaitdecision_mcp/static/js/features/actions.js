// Changes to questions that several parts of the page make: status, delete (to the trash), any field.

import { STATUS_LABEL } from '../core/constants.js';
import { refresh } from '../core/data.js';
import { state } from '../core/state.js';
import { api } from '../lib/api.js';
import { run, toast } from '../lib/ui.js';
import { closeDrawer, renderDrawer } from './drawer.js';
import { restoreFromTrash } from './trash.js';

export async function patchQuestion(id, body) {
  const q = await api(`/questions/${id}`, { method: 'PATCH', body });
  if (state.openId === id) renderDrawer(q);
  await refresh();
  return q;
}

export async function setStatus(q, status, { undoable = true } = {}) {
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

// Deleting moves questions to the trash, so it asks nothing first and offers Undo instead.
export async function trashQuestions(ids) {
  const list = ids.map((id) => `#${id}`).join(', ');
  await run(async () => {
    await api('/questions/bulk/delete', { method: 'POST', body: { ids } });
    if (ids.includes(state.openId)) closeDrawer();
    ids.forEach((id) => state.selected.delete(id));
    toast(`${list} moved to the trash`, { action: 'Undo', ms: 8000, onAction: () => restoreFromTrash(ids, { open: ids.length === 1 }) });
    await refresh();
  });
}

export const deleteQuestion = (q) => trashQuestions([q.id]);
