// Generic page widgets: toasts, the error wrapper, the confirm dialog and dropdown menus.

import { $, $$, esc } from './util.js';

export function toast(message, { error = false, action, onAction, ms = 4000 } = {}) {
  const el = document.createElement('div');
  el.className = `toast${error ? ' error' : ''}`;
  el.innerHTML = `<span>${esc(message)}</span>${action ? `<button>${esc(action)}</button>` : ''}`;
  const close = () => { el.classList.add('leaving'); setTimeout(() => el.remove(), 200); };
  if (action) $('button', el).onclick = () => { close(); onAction(); };
  $('#toasts').append(el);
  setTimeout(close, error ? 7000 : ms);
}

export async function run(fn) {
  try { return await fn(); } catch (err) { if (err.name !== 'AbortError') toast(err.message, { error: true }); }
}

export function confirmDialog(title, text, okLabel = 'Delete') {
  const dlg = $('#confirm');
  $('#confirm-title').textContent = title;
  $('#confirm-text').textContent = text;
  $('button[value="ok"]', dlg).textContent = okLabel;
  dlg.returnValue = '';
  dlg.showModal();
  return new Promise((resolve) => dlg.addEventListener('close', () => resolve(dlg.returnValue === 'ok'), { once: true }));
}

export function closeMenus(except = null) {
  $$('.menu-list:not([hidden])').forEach((list) => {
    if (list === except) return;
    list.hidden = true;
    list.previousElementSibling?.setAttribute('aria-expanded', 'false');
  });
}

function toggleMenu(trigger) {
  const list = trigger.nextElementSibling;
  closeMenus(list);
  list.hidden = !list.hidden;
  trigger.setAttribute('aria-expanded', String(!list.hidden));
  if (!list.hidden) ($('[role^="menuitem"][aria-checked="true"]', list) || $('[role^="menuitem"]', list))?.focus();
}

// Dropdown menus: a trigger toggles its list; picking an item or clicking elsewhere closes it. Arrow keys move, Escape closes.
export function bindMenus() {
  // Dropdown menus: a trigger toggles its list; picking an item or clicking elsewhere closes it.
  document.addEventListener('click', (e) => {
    const trigger = e.target.closest('[data-menu]');
    if (trigger) return toggleMenu(trigger);
    if (!e.target.closest('.menu-list') || e.target.closest('[role^="menuitem"]')) closeMenus();
  });
  document.addEventListener('keydown', (e) => {
    const list = e.target.closest?.('.menu-list');
    if (!list) return;
    const items = $$('[role^="menuitem"]', list);
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault();
      const i = items.indexOf(e.target);
      items[(i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length].focus();
    } else if (e.key === 'Escape') {
      e.preventDefault();
      e.stopImmediatePropagation();
      closeMenus();
      list.previousElementSibling.focus();
    }
  });
}
