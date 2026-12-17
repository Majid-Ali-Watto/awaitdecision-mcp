// Keyboard shortcuts.

import { state } from '../core/state.js';
import { closeMenus } from '../lib/ui.js';
import { $ } from '../lib/util.js';
import { setStatus } from './actions.js';
import { closeDrawer, step } from './drawer.js';
import { openEditor } from './editor.js';
import { selectAll, togglePick } from './selection.js';
import { setNavOpen } from './shell.js';

// Single keys work when nothing is being typed and no dialog is open.
export function bindShortcuts() {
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
