// The page around the content: theme, the narrow-screen menu, dialogs, the shortcuts list, the loading skeleton.

import { $, $$ } from '../lib/util.js';
import { closeEditor } from './editor.js';

const darkQuery = matchMedia('(prefers-color-scheme: dark)');
const themePref = () => localStorage.getItem('awaitdecision-theme') || 'system';

export function applyTheme() {
  const pref = themePref();
  const dark = pref === 'dark' || (pref === 'system' && darkQuery.matches);
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  $$('#theme-switch button').forEach((b) => b.setAttribute('aria-checked', String(b.dataset.themePref === pref)));
}

export function setNavOpen(open) {
  document.body.classList.toggle('nav-open', open);
  $('#scrim').hidden = !open;
  $('#menu').setAttribute('aria-expanded', String(open));
}

export function renderSkeleton() {
  $('#list').innerHTML = '<div class="skeleton"></div>'.repeat(4);
}

// Dialogs, theme switch, narrow-screen menu and the shortcuts list.
export function bindShell() {
  // Dialogs. The question editor asks before it throws typed text away (close button, backdrop or Esc).
  const closeDialog = (dlg) => (dlg.id === 'editor' ? closeEditor() : dlg.close());
  $$('dialog [data-close]').forEach((b) => b.addEventListener('click', () => closeDialog(b.closest('dialog'))));
  $$('dialog.modal').forEach((dlg) => dlg.addEventListener('click', (e) => { if (e.target === dlg) closeDialog(dlg); }));
  $('#editor').addEventListener('cancel', (e) => { e.preventDefault(); closeEditor(); });

  // Theme, narrow-screen menu, shortcuts list
  $('#theme-switch').addEventListener('click', (e) => {
    const b = e.target.closest('[data-theme-pref]');
    if (!b) return;
    localStorage.setItem('awaitdecision-theme', b.dataset.themePref);
    applyTheme();
  });
  darkQuery.addEventListener('change', applyTheme);
  $('#menu').addEventListener('click', () => setNavOpen(!document.body.classList.contains('nav-open')));
  $('#scrim').addEventListener('click', () => setNavOpen(false));
  document.addEventListener('click', (e) => { if (e.target.closest('[data-shortcuts]')) $('#shortcuts').showModal(); });
}
