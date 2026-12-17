// Notes on a question.

import { api } from '../lib/api.js';
import { run, toast } from '../lib/ui.js';
import { $ } from '../lib/util.js';
import { reloadOpen } from './drawer.js';

export async function addNote(q) {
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

export async function deleteNote(q, noteId) {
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
