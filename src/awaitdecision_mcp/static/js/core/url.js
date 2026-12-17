// The filters and the open question live in the URL's hash, so a link or a reload shows the same view.

import { KIND, VIEWS } from './constants.js';
import { state } from './state.js';

export function writeHash() {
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

export function readHash() {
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
