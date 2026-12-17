// Images on a question.

import { IMAGE_TYPES } from '../core/constants.js';
import { api } from '../lib/api.js';
import { confirmDialog, run, toast } from '../lib/ui.js';
import { plural } from '../lib/util.js';
import { reloadOpen } from './drawer.js';

export async function uploadImages(q, files) {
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

export async function deleteAttachment(q, attachmentId) {
  const a = q.attachments.find((x) => x.id === attachmentId);
  if (!(await confirmDialog('Remove this image?', `“${a?.filename}” will be deleted from #${q.id}.`, 'Remove'))) return;
  await run(async () => {
    await api(`/attachments/${attachmentId}`, { method: 'DELETE' });
    await reloadOpen(q.id);
  });
}
