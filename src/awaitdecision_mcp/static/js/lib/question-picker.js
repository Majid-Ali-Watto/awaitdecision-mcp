// Picks other questions by typing words of their title or their number: for "Blocked by" (several) and
// "Duplicate of" (one). Chosen questions show as chips; the list of matches works with the mouse and the keyboard.

import { api } from './api.js';
import { $, $$, debounce, esc } from './util.js';

const STATUS_LABEL = { open: 'Open', discussing: 'Discussing', done: 'Done' };

/**
 * ``exclude()`` gives ids that cannot be picked (the question being edited). ``onChange(selected)`` runs after each
 * change. Returns {get, set}: selected questions as [{id, title, status}].
 */
export function questionPicker(root, { multiple = false, placeholder = 'Search by title or #number', exclude = () => [], onChange = () => {} } = {}) {
  const listId = `${root.id}-results`;
  root.innerHTML = `
    <div class="qpicker-box">
      <input type="text" autocomplete="off" spellcheck="false" placeholder="${esc(placeholder)}" role="combobox"
             aria-expanded="false" aria-controls="${listId}" aria-autocomplete="list">
    </div>
    <div class="qpicker-results" id="${listId}" role="listbox" hidden></div>`;
  const input = $('input', root);
  const list = $('.qpicker-results', root);
  let selected = [];
  let results = [];
  let active = -1;
  let controller;

  const renderChips = () => {
    $$('.qchip', root).forEach((c) => c.remove());
    selected.forEach((q) => input.insertAdjacentHTML('beforebegin', `
      <span class="qchip" title="${esc(q.title)}">
        <span class="status-dot ${esc(q.status)}" aria-hidden="true"></span><b>#${q.id}</b><span class="qchip-title">${esc(q.title)}</span>
        <button type="button" data-unpick="${q.id}" aria-label="Remove #${q.id}">✕</button>
      </span>`));
    input.placeholder = !multiple && selected.length ? '' : placeholder;
    input.hidden = !multiple && selected.length > 0;
  };

  const close = () => { list.hidden = true; input.setAttribute('aria-expanded', 'false'); active = -1; };

  const renderResults = (term) => {
    list.innerHTML = results.length ? results.map((q, i) => `
      <div role="option" id="${listId}-${q.id}" data-pick="${i}" aria-selected="${i === active}" class="qoption${i === active ? ' active' : ''}">
        <span class="pill ${esc(q.status)}">${STATUS_LABEL[q.status]}</span><b>#${q.id}</b> <span>${esc(q.title)}</span>
      </div>`).join('') : `<div class="qempty">No question matches “${esc(term)}”</div>`;
    list.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    input.setAttribute('aria-activedescendant', active >= 0 ? `${listId}-${results[active].id}` : '');
  };

  const search = debounce(async () => {
    const term = input.value.trim();
    controller?.abort();
    if (!term) return close();
    controller = new AbortController();
    const skip = new Set([...exclude(), ...selected.map((q) => q.id)]);
    try {
      const number = term.match(/^#?(\d+)$/);
      const found = number
        ? [await api(`/questions/${number[1]}`, { signal: controller.signal }).catch((err) => { if (err.name === 'AbortError') throw err; return null; })].filter(Boolean)
        : (await api(`/questions?${new URLSearchParams({ q: term, limit: '8' })}`, { signal: controller.signal })).items;
      results = found.filter((q) => !skip.has(q.id)).map(({ id, title, status }) => ({ id, title, status }));
      active = results.length ? 0 : -1;
      renderResults(term);
    } catch (err) {
      if (err.name !== 'AbortError') close();
    }
  }, 200);

  const pick = (q) => {
    selected = multiple ? [...selected, q] : [q];
    input.value = '';
    close();
    renderChips();
    onChange(selected);
    if (multiple) input.focus();
  };

  input.addEventListener('input', search);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      if (list.hidden || !results.length) return;
      e.preventDefault();
      active = (active + (e.key === 'ArrowDown' ? 1 : -1) + results.length) % results.length;
      renderResults(input.value.trim());
    } else if (e.key === 'Enter') {
      e.preventDefault(); // never submit the form from here
      if (!list.hidden && results[active]) pick(results[active]);
    } else if (e.key === 'Escape' && !list.hidden) {
      e.preventDefault();
      e.stopPropagation();
      close();
    } else if (e.key === 'Backspace' && !input.value && selected.length) {
      selected = selected.slice(0, -1);
      renderChips();
      onChange(selected);
    }
  });
  input.addEventListener('blur', () => setTimeout(close, 150));
  list.addEventListener('mousedown', (e) => e.preventDefault()); // keep the focus in the input
  list.addEventListener('click', (e) => {
    const option = e.target.closest('[data-pick]');
    if (option) pick(results[Number(option.dataset.pick)]);
  });
  root.addEventListener('click', (e) => {
    const x = e.target.closest('[data-unpick]');
    if (x) {
      selected = selected.filter((q) => q.id !== Number(x.dataset.unpick));
      renderChips();
      onChange(selected);
      input.focus();
    } else if (e.target === root || e.target.closest('.qpicker-box')) input.focus();
  });

  return {
    get: () => [...selected],
    set: (qs) => { selected = [...qs]; input.value = ''; close(); renderChips(); },
  };
}
