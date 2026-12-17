// Export: Markdown from the server, PDF through the browser's print dialog.

import { ICON, KIND, PRIORITY_LABEL, STATUS_LABEL } from '../core/constants.js';
import { fullDate, localDay } from '../lib/format.js';
import { renderMarkdown as md } from '../lib/markdown.js';
import { run, toast } from '../lib/ui.js';
import { $, $$, esc } from '../lib/util.js';

export const exportMenuList = (note) => `
  <div class="menu-list" role="menu" hidden>
    <div class="menu-note">${esc(note)}</div>
    <button role="menuitem" data-export="copy">${ICON.copy} Copy as Markdown</button>
    <button role="menuitem" data-export="md">${ICON.download} Download Markdown <span class="sub">.md</span></button>
    <button role="menuitem" data-export="pdf"><span class="glyph" aria-hidden="true">⎙</span> Save as PDF… <span class="sub">print</span></button>
  </div>`;

const exportUrl = (qs) => `/api/export/markdown?${new URLSearchParams(qs.map((q) => ['ids', q.id]))}`;
const exportName = (qs) => (qs.length > 1 ? `${qs.length} questions` : `#${qs[0].id}`);

export async function exportQuestions(kind, qs) {
  if (!qs.length) return;
  if (kind === 'md') {
    const a = Object.assign(document.createElement('a'), { href: exportUrl(qs), download: '' });
    document.body.append(a);
    a.click();
    a.remove();
    toast(`Downloading ${exportName(qs)} as Markdown`);
  } else if (kind === 'copy') {
    await run(async () => {
      const res = await fetch(exportUrl(qs));
      if (!res.ok) throw new Error(`Could not export ${exportName(qs)} (${res.status})`);
      await navigator.clipboard.writeText(await res.text());
      toast(`Copied ${exportName(qs)} as Markdown`);
    });
  } else if (kind === 'pdf') printQuestions(qs);
}

function printQuestion(q) {
  const facts = [
    ['Projects', q.projects.map((p) => `<span class="p-badge" style="--c:${esc(p.color)}"><i style="background:${esc(p.color)}"></i>${esc(p.name)}</span>`).join(' ')
      + (q.hybrid ? ' <span class="p-badge hybrid">Hybrid</span>' : '')],
    ['Topics', q.topics.map((t) => `<span class="p-badge topic">#${esc(t)}</span>`).join(' ')],
    ['Asked to', esc(q.asked_to)],
    ['Due', q.due_date ? `${esc(localDay(q.due_date).toLocaleDateString(undefined, { dateStyle: 'medium' }))}${q.overdue ? ' (overdue)' : ''}` : ''],
    ['Asked from', [q.repo_path && `<code>${esc(q.repo_path)}</code>`, q.branch && `branch <code>${esc(q.branch)}</code>`].filter(Boolean).join(' on ')],
    ...[['Duplicate of', q.duplicate_of ? [q.duplicate_of] : []], ['Blocked by', q.blocked_by], ['Blocks', q.blocks]]
      .map(([label, refs]) => [label, refs.map((r) => `#${r.id} ${esc(r.title)} (${STATUS_LABEL[r.status]})`).join('<br>')]),
    ['Links', q.links.map((l) => `${esc(l.label || l.url)}${l.label ? ` <span class="p-url">${esc(l.url)}</span>` : ''}`).join('<br>')],
    ['Created', fullDate(q.created_at)],
    ['Updated', fullDate(q.updated_at)],
    ['Done', q.done_at ? fullDate(q.done_at) : ''],
    ['Link', `${esc(location.origin)}/#id=${q.id}`],
  ].filter(([, v]) => v);
  return `
    <article class="p-q">
      <div class="p-top">#${q.id}${q.kind === 'question' ? '' : ` · ${KIND[q.kind].label}`} <span class="p-pill ${q.status}">${STATUS_LABEL[q.status]}</span> <span class="p-prio ${q.priority}">${PRIORITY_LABEL[q.priority]} priority</span></div>
      <h2>${esc(q.title)}</h2>
      <dl class="p-facts">${facts.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>
      ${q.context ? `<h3>Context</h3><div class="p-prose">${md(q.context)}</div>` : ''}
      ${q.examples.length ? `<h3>Examples</h3>${q.examples.map((e) => `<div class="p-example">${e.label ? `<div class="p-example-label">${esc(e.label)}</div>` : ''}<pre>${esc(e.content)}</pre></div>`).join('')}` : ''}
      ${q.attachments.length ? `<h3>Images</h3><div class="p-shots">${q.attachments.map((a) => `<figure><img src="/api/attachments/${a.id}" alt=""><figcaption>${esc(a.filename)}</figcaption></figure>`).join('')}</div>` : ''}
      ${q.notes.length ? `<h3>Notes</h3><ul class="p-notes">${q.notes.map((n) => `<li><b>${esc(fullDate(n.created_at))}</b><div class="p-prose">${md(n.body)}</div></li>`).join('')}</ul>` : ''}
      <h3>Decision</h3>
      ${q.decision ? `<div class="p-decision p-prose">${md(q.decision)}</div>` : '<p class="p-none">No decision yet.</p>'}
    </article>`;
}

async function printQuestions(qs) {
  const root = $('#print-root');
  const cover = qs.length > 1 ? `
    <header class="p-cover">
      <h1>Open questions</h1>
      <p>${qs.length} questions · ${esc($('#scope-title').textContent.trim())} · exported ${fullDate(new Date())}</p>
      <ol>${qs.map((q) => `<li><b>#${q.id}</b> ${esc(q.title)} <span class="p-pill ${q.status}">${STATUS_LABEL[q.status]}</span></li>`).join('')}</ol>
    </header>` : '';
  root.innerHTML = cover + qs.map(printQuestion).join('');
  // Browsers name the saved PDF after the page title.
  const title = document.title;
  document.title = qs.length > 1 ? `awaitdecision-mcp-${new Date().toISOString().slice(0, 10)}` : `question-${qs[0].id} ${qs[0].title}`;
  addEventListener('afterprint', () => { document.title = title; root.innerHTML = ''; }, { once: true });
  // Images must be loaded before the print dialog takes its snapshot of the page.
  await Promise.all($$('img', root).map((img) => img.decode().catch(() => {})));
  window.print();
}
