// A rich text editor on top of a <textarea>: a formatting toolbar, keyboard shortcuts, lists that continue on Enter,
// and a Preview tab. The text stays Markdown, so it exports, searches and reads the same for people and AI tools.

import { $, $$, esc } from './util.js';
import { renderMarkdown } from './markdown.js';

const ICONS = {
  link: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M8.3 11.7a3 3 0 0 0 4.24 0l2.83-2.83a3 3 0 0 0-4.24-4.24l-1 1 1.06 1.06 1-1a1.5 1.5 0 0 1 2.12 2.12l-2.83 2.83a1.5 1.5 0 0 1-2.12 0zm3.4-3.4a3 3 0 0 0-4.24 0L4.63 11.1a3 3 0 0 0 4.24 4.24l1-1-1.06-1.06-1 1a1.5 1.5 0 0 1-2.12-2.12l2.83-2.83a1.5 1.5 0 0 1 2.12 0z"/></svg>',
  bullet: '<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="4" cy="5.5" r="1.4"/><circle cx="4" cy="10" r="1.4"/><circle cx="4" cy="14.5" r="1.4"/><path d="M7.5 4.75h9v1.5h-9zm0 4.5h9v1.5h-9zm0 4.5h9v1.5h-9z"/></svg>',
  numbered: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M7.5 4.75h9v1.5h-9zm0 4.5h9v1.5h-9zm0 4.5h9v1.5h-9zM3 4h1.6v3.6H3.6V5H3zm-.3 6.2c.2-.6.8-.9 1.4-.9.8 0 1.4.5 1.4 1.2 0 .5-.3.8-.8 1.2l-.6.4h1.4v.8H2.7v-.7l1.4-1.1c.3-.2.4-.4.4-.6s-.2-.4-.4-.4-.4.2-.5.4zm.1 4.2h2.6v.7l-.9.8c.6.1 1 .5 1 1.1 0 .7-.6 1.2-1.5 1.2-.6 0-1.2-.3-1.4-.9l.8-.3c.1.3.3.4.6.4s.5-.2.5-.4-.2-.4-.6-.4h-.4v-.6l.8-.7H2.8z"/></svg>',
  task: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 3.5h6v6H3zm1.5 1.5v3h3V5zM3 11h6v6H3zm1.5 1.5v3h3v-3zM11 5.5h6V7h-6zm0 7.5h6v1.5h-6z"/></svg>',
  quote: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 5h1.5v10H4zm4 1h8v1.5H8zm0 3.25h8v1.5H8zm0 3.25h5.5V14H8z"/></svg>',
  code: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="m7.2 5.2 1.06 1.06L4.53 10l3.73 3.74-1.06 1.06L2.4 10zm5.6 0L17.6 10l-4.8 4.8-1.06-1.06L15.47 10l-3.73-3.74z"/></svg>',
  block: '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M3 3h14v14H3zm1.5 1.5v11h11v-11zm2.9 2.7.9.9-1.9 1.9 1.9 1.9-.9.9L4.6 10zm5.2 0 2.8 2.8-2.8 2.8-.9-.9 1.9-1.9-1.9-1.9z"/></svg>',
};

const LIST_MARKER = /^(\s*)([-*+]|\d{1,9}[.)])\s+(\[[ xX]\]\s+)?/;

// Replaces a range of the text the way typing would, so Ctrl+Z undoes it.
function replace(ta, start, end, text, selStart = start + text.length, selEnd = selStart) {
  ta.focus();
  ta.setSelectionRange(start, end);
  if (!document.execCommand?.('insertText', false, text)) {
    ta.setRangeText(text, start, end, 'end');
    ta.dispatchEvent(new Event('input', { bubbles: true }));
  }
  ta.setSelectionRange(selStart, selEnd);
}

function wrap(ta, before, after, placeholder) {
  const { selectionStart: s, selectionEnd: e, value } = ta;
  if (value.slice(s - before.length, s) === before && value.slice(e, e + after.length) === after) {
    replace(ta, s - before.length, e + after.length, value.slice(s, e), s - before.length, e - before.length);
    return;
  }
  const inner = value.slice(s, e) || placeholder;
  replace(ta, s, e, before + inner + after, s + before.length, s + before.length + inner.length);
}

// Adds a marker in front of every selected line, or takes it away when every line has it already.
function prefixLines(ta, kind) {
  const { value } = ta;
  const start = value.lastIndexOf('\n', ta.selectionStart - 1) + 1;
  let end = value.indexOf('\n', Math.max(ta.selectionEnd - (ta.selectionEnd > ta.selectionStart && value[ta.selectionEnd - 1] === '\n' ? 1 : 0), start));
  if (end === -1) end = value.length;
  const lines = value.slice(start, end).split('\n');
  const has = {
    heading: (l) => /^#{1,6}\s/.test(l),
    quote: (l) => /^>\s?/.test(l),
    bullet: (l) => /^\s*[-*+]\s+(?!\[[ xX]\])/.test(l),
    numbered: (l) => /^\s*\d{1,9}[.)]\s+/.test(l),
    task: (l) => /^\s*[-*+]\s+\[[ xX]\]\s+/.test(l),
  }[kind];
  const strip = (l) => (kind === 'heading' ? l.replace(/^#{1,6}\s+/, '') : kind === 'quote' ? l.replace(/^>\s?/, '') : l.replace(LIST_MARKER, '$1'));
  // On an empty line the marker is simply added, ready to type after it.
  const empty = lines.every((l) => !l.trim());
  const all = !empty && lines.every((l) => !l.trim() || has(l));
  let n = 0;
  const next = lines.map((l) => {
    if (!l.trim() && !empty) return l;
    const bare = strip(l);
    if (all) return bare;
    const indent = bare.match(/^\s*/)[0];
    const text = bare.slice(indent.length);
    n += 1;
    return {
      heading: `### ${text}`,
      quote: `> ${bare}`,
      bullet: `${indent}- ${text}`,
      numbered: `${indent}${n}. ${text}`,
      task: `${indent}- [ ] ${text}`,
    }[kind];
  });
  const text = next.join('\n');
  if (empty) replace(ta, start, end, text);
  else replace(ta, start, end, text, start, start + text.length);
}

function codeBlock(ta) {
  const { selectionStart: s, selectionEnd: e, value } = ta;
  const before = `${s > 0 && value[s - 1] !== '\n' ? '\n' : ''}\`\`\`\n`;
  const after = `\n\`\`\`${e < value.length && value[e] !== '\n' ? '\n' : ''}`;
  const inner = value.slice(s, e) || 'code';
  replace(ta, s, e, before + inner + after, s + before.length, s + before.length + inner.length);
}

function link(ta) {
  const { selectionStart: s, selectionEnd: e, value } = ta;
  const selected = value.slice(s, e);
  if (/^https?:\/\/\S+$/.test(selected)) {
    replace(ta, s, e, `[](${selected})`, s + 1, s + 1);
  } else {
    const label = selected || 'link text';
    const urlAt = s + label.length + 3;
    replace(ta, s, e, `[${label}](https://)`, urlAt, urlAt + 8);
  }
}

const ACTIONS = [
  { id: 'heading', title: 'Heading', label: '<b>H</b>', run: (ta) => prefixLines(ta, 'heading') },
  { id: 'bold', title: 'Bold', key: 'b', label: '<b>B</b>', run: (ta) => wrap(ta, '**', '**', 'bold text') },
  { id: 'italic', title: 'Italic', key: 'i', label: '<i>I</i>', run: (ta) => wrap(ta, '_', '_', 'italic text') },
  { id: 'strike', title: 'Strikethrough', label: '<s>S</s>', run: (ta) => wrap(ta, '~~', '~~', 'struck text') },
  { sep: true },
  { id: 'code', title: 'Code', key: 'e', label: ICONS.code, run: (ta) => (ta.value.slice(ta.selectionStart, ta.selectionEnd).includes('\n') ? codeBlock(ta) : wrap(ta, '`', '`', 'code')) },
  { id: 'block', title: 'Code block', label: ICONS.block, run: codeBlock },
  { id: 'link', title: 'Link', key: 'k', label: ICONS.link, run: link },
  { id: 'quote', title: 'Quote', label: ICONS.quote, run: (ta) => prefixLines(ta, 'quote') },
  { sep: true },
  { id: 'bullet', title: 'Bulleted list', label: ICONS.bullet, run: (ta) => prefixLines(ta, 'bullet') },
  { id: 'numbered', title: 'Numbered list', label: ICONS.numbered, run: (ta) => prefixLines(ta, 'numbered') },
  { id: 'task', title: 'Task list', label: ICONS.task, run: (ta) => prefixLines(ta, 'task') },
];
const MOD = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl+';

// Enter at the end of a list item starts the next one; on an empty item it ends the list.
function continueList(ta) {
  const { selectionStart: s, selectionEnd: e, value } = ta;
  if (s !== e) return false;
  const lineStart = value.lastIndexOf('\n', s - 1) + 1;
  const lineEnd = value.indexOf('\n', s) === -1 ? value.length : value.indexOf('\n', s);
  const line = value.slice(lineStart, s);
  const m = line.match(/^(\s*)([-*+]|(\d{1,9})([.)]))(\s+)(\[[ xX]\]\s+)?/) || line.match(/^(\s*>\s?)/);
  if (!m) return false;
  if (line === m[0] && !value.slice(s, lineEnd).trim()) {
    replace(ta, lineStart, lineEnd, '', lineStart);
    return true;
  }
  let next = m[0];
  if (m[3]) next = `${m[1]}${Number(m[3]) + 1}${m[4]}${m[5]}${m[6] ? '[ ] ' : ''}`;
  else if (m[6]) next = `${m[1]}${m[2]}${m[5]}[ ] `;
  replace(ta, s, s, `\n${next}`);
  return true;
}

function autosize(ta) {
  if (ta.hidden || !ta.isConnected) return;
  ta.style.height = 'auto';
  ta.style.height = `${Math.min(ta.scrollHeight + 2, Number(ta.dataset.maxHeight) || 480)}px`;
}

/**
 * Turns a textarea into the editor. ``repo()`` gives the repository folder for code links in the preview.
 * Returns {reset, refresh}: reset shows the Write tab again; refresh resizes after the value was set in code.
 */
export function markdownEditor(ta, { repo = () => '', compact = false } = {}) {
  if (ta.mdEditor) return ta.mdEditor;
  const box = document.createElement('div');
  box.className = `md-editor${compact ? ' compact' : ''}`;
  ta.before(box);
  const id = ta.id || `md-${Math.random().toString(36).slice(2)}`;
  ta.id = id;
  box.innerHTML = `
    <div class="md-toolbar">
      <div class="md-tabs" role="tablist" aria-label="Editor mode">
        <button type="button" role="tab" aria-selected="true" data-md-tab="write">Write</button>
        <button type="button" role="tab" aria-selected="false" data-md-tab="preview">Preview</button>
      </div>
      <div class="md-actions" role="toolbar" aria-label="Formatting" aria-controls="${esc(id)}">
        ${ACTIONS.filter((a) => !compact || !['heading', 'strike', 'block', 'task', 'quote'].includes(a.id)).map((a) => (a.sep ? '<span class="md-sep" aria-hidden="true"></span>'
          : `<button type="button" class="md-btn" data-md-action="${a.id}" title="${a.title}${a.key ? ` (${MOD}${a.key.toUpperCase()})` : ''}" aria-label="${a.title}">${a.label}</button>`)).join('')}
      </div>
    </div>
    <div class="md-preview prose" hidden></div>`;
  $('.md-toolbar', box).after(ta);
  const preview = $('.md-preview', box);

  const show = (tab, focus = true) => {
    const previewing = tab === 'preview';
    $$('[data-md-tab]', box).forEach((b) => b.setAttribute('aria-selected', String(b.dataset.mdTab === tab)));
    $('.md-actions', box).classList.toggle('disabled', previewing);
    if (previewing) {
      preview.style.minHeight = `${ta.offsetHeight}px`;
      preview.innerHTML = renderMarkdown(ta.value, repo()) || '<p class="muted">Nothing to preview yet.</p>';
    }
    ta.hidden = previewing;
    preview.hidden = !previewing;
    if (!previewing) { autosize(ta); if (focus) ta.focus(); }
  };

  box.addEventListener('click', (e) => {
    const tab = e.target.closest('[data-md-tab]');
    if (tab) return show(tab.dataset.mdTab);
    const btn = e.target.closest('[data-md-action]');
    if (btn && !ta.hidden) ACTIONS.find((a) => a.id === btn.dataset.mdAction).run(ta);
  });
  ta.addEventListener('keydown', (e) => {
    if (e.isComposing) return;
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey) {
      const action = ACTIONS.find((a) => a.key === e.key.toLowerCase());
      if (action) { e.preventDefault(); action.run(ta); }
    } else if (e.key === 'Enter' && !e.shiftKey && !e.altKey && continueList(ta)) {
      e.preventDefault();
    }
  });
  // Pasting a web address over selected words makes them a link.
  ta.addEventListener('paste', (e) => {
    const text = e.clipboardData?.getData('text/plain')?.trim() ?? '';
    const { selectionStart: s, selectionEnd: end, value } = ta;
    if (s === end || !/^https?:\/\/\S+$/.test(text) || /^https?:\/\//.test(value.slice(s, end))) return;
    e.preventDefault();
    replace(ta, s, end, `[${value.slice(s, end)}](${text})`);
  });
  ta.addEventListener('input', () => autosize(ta));

  ta.mdEditor = { reset: () => show('write', false), refresh: () => autosize(ta) };
  ta.mdEditor.reset();
  return ta.mdEditor;
}
