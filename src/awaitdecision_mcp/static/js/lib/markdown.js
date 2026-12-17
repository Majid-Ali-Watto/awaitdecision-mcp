// A small, safe Markdown renderer for the text people write in questions, notes and decisions.
//
// Safety: every piece of text is escaped before any tag is added, and links accept only http and https URLs, so
// stored text can never become a script. Supported: paragraphs and line breaks, # headings, - and 1. lists (nested
// by indentation, with [ ] task boxes), > quotes, ``` code blocks, ---, `code`, **bold**, _italic_ or *italic*,
// ~~struck~~, [label](https://…) and bare https:// links.

import { esc, vscodeFileHref } from './util.js';

// `path/to/file.py:42` opens that file and line in VS Code, inside the question's repository.
const CODE_REF = /^((?:\.{0,2}\/)?[\w.-]+(?:\/[\w.-]+)*\.(?:py|js|mjs|cjs|ts|tsx|jsx|java|kt|go|rb|php|cs|rs|swift|c|h|cpp|hpp|sql|json|ya?ml|toml|md|html|css|scss|vue|svelte|sh|xml|properties|gradle|tf))(?::(\d+)(?::(\d+))?)?$/;

function codeSpan(code, repo) {
  const m = repo && code.match(CODE_REF);
  if (!m) return `<code>${esc(code)}</code>`;
  const path = m[1].startsWith('/') ? m[1] : `${repo.replace(/\/+$/, '')}/${m[1].replace(/^\.\//, '')}`;
  const pos = m[2] ? `:${m[2]}${m[3] ? `:${m[3]}` : ''}` : '';
  return `<a class="code-ref" href="${vscodeFileHref(path)}${pos}" title="Open ${esc(path)}${pos} in VS Code"><code>${esc(code)}</code></a>`;
}

const LINK_ATTRS = 'target="_blank" rel="noopener noreferrer"';

// Bold, italic and struck text, on text that is already escaped.
function emphasis(html) {
  return html
    .replace(/\*\*(?=\S)([^*\n]+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^\w*])\*(?=\S)([^*\n]+?)\*(?!\w)/g, '$1<em>$2</em>')
    .replace(/(^|[^\w])_(?=\S)([^_\n]+?)_(?!\w)/g, '$1<em>$2</em>')
    .replace(/~~(?=\S)([^~\n]+?)~~/g, '<del>$1</del>');
}

// Links are swapped for placeholders before the rest is escaped, so their URLs are never altered by emphasis.
function textPart(raw) {
  const kept = [];
  const keep = (html) => `\u0000${kept.push(html) - 1}\u0000`;
  const s = raw.replace(/\u0000/g, '')
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label, url) => keep(`<a href="${esc(url)}" ${LINK_ATTRS}>${emphasis(esc(label))}</a>`))
    .replace(/https?:\/\/[^\s<>()]*[^\s<>().,;:!?'"]/g, (url) => keep(`<a href="${esc(url)}" ${LINK_ATTRS}>${esc(url)}</a>`));
  return emphasis(esc(s)).replace(/\u0000(\d+)\u0000/g, (_, n) => kept[n]);
}

/** One line of Markdown as HTML: code spans first, so nothing inside them is formatted. */
export function inline(text, repo = '') {
  return String(text ?? '').split(/(`[^`\n]+`)/).map((part, i) => (i % 2 ? codeSpan(part.slice(1, -1), repo) : textPart(part))).join('');
}

const LIST_ITEM = /^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$/;
const FENCE = /^\s*(```|~~~)\s*([\w+#.-]*)\s*$/;
const HEADING = /^(#{1,6})\s+(.+?)\s*#*\s*$/;
const RULE = /^\s*([-*_])(\s*\1){2,}\s*$/;
const indentOf = (line) => line.match(/^\s*/)[0].replace(/\t/g, '  ').length;
const startsBlock = (line) => FENCE.test(line) || HEADING.test(line) || RULE.test(line) || /^\s*>/.test(line) || LIST_ITEM.test(line);

function listHtml(lines, i, repo) {
  const first = lines[i].match(LIST_ITEM);
  const base = indentOf(lines[i]);
  const ordered = /\d/.test(first[2]);
  const items = [];
  while (i < lines.length) {
    const line = lines[i];
    const m = line.match(LIST_ITEM);
    if (m && indentOf(line) < base + 2 && indentOf(line) >= base && /\d/.test(m[2]) === ordered) {
      items.push({ text: [m[3]], children: '' });
      i += 1;
    } else if (m && indentOf(line) >= base + 2 && items.length) {
      const [html, next] = listHtml(lines, i, repo);
      items[items.length - 1].children += html;
      i = next;
    } else if (line.trim() && !startsBlock(line) && indentOf(line) >= base + 2 && items.length) {
      items[items.length - 1].text.push(line.trim());
      i += 1;
    } else if (!line.trim() && i + 1 < lines.length && LIST_ITEM.test(lines[i + 1]) && indentOf(lines[i + 1]) >= base) {
      i += 1; // a blank line between items keeps the list going
    } else break;
  }
  const start = ordered && parseInt(first[2], 10) !== 1 ? ` start="${parseInt(first[2], 10)}"` : '';
  const body = items.map(({ text, children }) => {
    const task = text[0].match(/^\[([ xX])\]\s+(.*)$/);
    if (task) text[0] = task[2];
    const box = task ? `<span class="task${task[1] === ' ' ? '' : ' done'}" aria-hidden="true">${task[1] === ' ' ? '☐' : '☑'}</span> ` : '';
    return `<li dir="auto"${task ? ' class="task-item"' : ''}>${box}${text.map((t) => inline(t, repo)).join('<br>')}${children}</li>`;
  }).join('');
  return [`<${ordered ? 'ol' : 'ul'}${start}>${body}</${ordered ? 'ol' : 'ul'}>`, i];
}

/** A whole text as HTML blocks. ``repo`` is the question's repository folder, for code links. */
export function renderMarkdown(text, repo = '') {
  const lines = String(text ?? '').replace(/\r\n?/g, '\n').split('\n');
  const out = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i += 1; continue; }
    const fence = line.match(FENCE);
    if (fence) {
      const body = [];
      i += 1;
      while (i < lines.length && !lines[i].trim().startsWith(fence[1])) body.push(lines[i++]);
      i += 1;
      out.push(`<pre class="md-code"><code>${esc(body.join('\n'))}</code></pre>`);
      continue;
    }
    const heading = line.match(HEADING);
    if (heading) {
      const level = Math.min(heading[1].length + 2, 6); // # is a small heading inside a question, never a page title
      out.push(`<h${level} dir="auto">${inline(heading[2], repo)}</h${level}>`);
      i += 1;
      continue;
    }
    if (RULE.test(line)) { out.push('<hr>'); i += 1; continue; }
    if (/^\s*>/.test(line)) {
      const quoted = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) quoted.push(lines[i++].replace(/^\s*>\s?/, ''));
      out.push(`<blockquote>${renderMarkdown(quoted.join('\n'), repo)}</blockquote>`);
      continue;
    }
    if (LIST_ITEM.test(line)) {
      const [html, next] = listHtml(lines, i, repo);
      out.push(html);
      i = next;
      continue;
    }
    const para = [];
    while (i < lines.length && lines[i].trim() && (!para.length || !startsBlock(lines[i]))) para.push(lines[i++]);
    out.push(`<p dir="auto">${para.map((l) => inline(l, repo)).join('<br>')}</p>`);
  }
  return out.join('');
}

/** The first line worth showing of a text, as plain inline HTML for a card: markers dropped, links as their label. */
export function excerpt(text) {
  const line = String(text ?? '').split('\n').find((l) => l.trim() && !FENCE.test(l) && !RULE.test(l)) || '';
  const plain = line
    .replace(/^\s*(#{1,6}\s+|>\s*|[-*+]\s+(\[[ xX]\]\s+)?|\d+[.)]\s+)/, '')
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, '$1');
  return plain.split(/(`[^`\n]+`)/).map((part, i) => (i % 2 ? `<code>${esc(part.slice(1, -1))}</code>`
    : esc(part.replace(/\*\*|~~|(^|\W)[*_](?=\S)|(?<=\S)[*_](?=\W|$)/g, '$1')))).join('');
}
