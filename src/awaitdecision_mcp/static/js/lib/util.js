// Small helpers shared by every module.

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
// Every value put into HTML goes through esc(): text and attribute values alike.
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ENTITIES[c]);

export function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

export const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** A vscode://file link to an absolute path, escaped for an attribute. The path always starts with "/", so the link
 * can only ever open a file or folder, never another VS Code handler. */
export const vscodeFileHref = (path) => esc(`vscode://file${encodeURI(String(path).replace(/^\/*/, '/')).replace(/[#?]/g, encodeURIComponent)}`);
