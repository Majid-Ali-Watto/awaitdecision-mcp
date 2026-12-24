// The panel that shows one question.

import { dueRelative, flagsHtml, kindBadge, projectChip, topicChip } from '../core/components.js';
import { ICON, IMAGE_TYPES, PRIORITY_LABEL, STATUS_HINT, STATUS_LABEL } from '../core/constants.js';
import { refresh } from '../core/data.js';
import { state } from '../core/state.js';
import { writeHash } from '../core/url.js';
import { api } from '../lib/api.js';
import { ago, fullDate, hostOf, localDay } from '../lib/format.js';
import { renderMarkdown as md } from '../lib/markdown.js';
import { markdownEditor } from '../lib/md-editor.js';
import { run, toast } from '../lib/ui.js';
import { $, $$, esc, vscodeFileHref } from '../lib/util.js';
import { deleteQuestion, patchQuestion, setStatus } from './actions.js';
import { loadMarkdown } from './ask-claude.js';
import { deleteAttachment, uploadImages } from './attachments.js';
import { openEditor } from './editor.js';
import { exportMenuList, exportQuestions } from './export.js';
import { historyUi, loadHistory } from './history.js';
import { addNote, deleteNote } from './notes.js';

export async function openQuestion(id) {
  state.openId = id;
  writeHash();
  $$('.card').forEach((c) => c.classList.toggle('selected', Number(c.dataset.id) === id));
  const cached = state.questions.find((q) => q.id === id);
  if (cached) renderDrawer(cached);
  const q = await run(() => api(`/questions/${id}`));
  if (state.openId !== id) return; // another question was opened meanwhile
  if (q) renderDrawer(q);
  else closeDrawer();
}

export function closeDrawer() {
  const drawer = $('#drawer');
  // Hiding the panel drops the focus from its buttons; a keyboard user gets it back on the question's card.
  const back = drawer.contains(document.activeElement) && state.openId ? $(`.card[data-id="${state.openId}"]`) : null;
  state.openId = null;
  state.current = null;
  writeHash();
  drawer.hidden = true;
  $$('.card.selected').forEach((c) => c.classList.remove('selected'));
  back?.focus();
}

export function renderDrawer(q) {
  // A re-render of the same question (after a status change, a reload…) keeps a note being typed.
  const noteDraft = state.current?.id === q.id ? $('#note-text')?.value ?? '' : '';
  state.current = q;
  const d = $('#drawer');
  const wasHidden = d.hidden;
  d.hidden = false;
  if (wasHidden) { d.style.animation = 'none'; d.offsetHeight; d.style.animation = ''; }
  d.innerHTML = `
    <div class="drawer-head">
      <span class="qid">#${q.id}</span>${kindBadge(q)}
      <div class="menu status-menu">
        <button class="status-trigger ${q.status}" data-menu aria-haspopup="menu" aria-expanded="false" aria-label="Status: ${STATUS_LABEL[q.status]}. Change status">
          <span class="status-dot ${q.status}" aria-hidden="true"></span>${STATUS_LABEL[q.status]}<span class="caret" aria-hidden="true"></span>
        </button>
        <div class="menu-list" role="menu" hidden>
          ${Object.entries(STATUS_LABEL).map(([v, l]) => `
            <button role="menuitemradio" aria-checked="${v === q.status}" data-status-value="${v}">
              <span class="status-dot ${v}" aria-hidden="true"></span>${l}<span class="sub">${STATUS_HINT[v]}</span>
            </button>`).join('')}
        </div>
      </div>
      <span class="spacer"></span>
      <button class="icon-btn" data-nav="-1" title="Previous (K)" aria-label="Previous question">${ICON.up}</button>
      <button class="icon-btn" data-nav="1" title="Next (J)" aria-label="Next question">${ICON.down}</button>
      <button class="icon-btn" data-copy-link title="Copy link" aria-label="Copy link">${ICON.link}</button>
      <div class="menu">
        <button class="icon-btn" data-menu aria-haspopup="menu" aria-expanded="false" title="Export: Markdown or PDF" aria-label="Export">${ICON.download}</button>
        ${exportMenuList('This question')}
      </div>
      <button class="icon-btn" data-close-drawer title="Close (Esc)" aria-label="Close">${ICON.close}</button>
    </div>
    <div class="drawer-body">
      <h2>${esc(q.title)}</h2>
      <div class="meta" style="margin-top:-8px">
        ${q.projects.map(projectChip).join('')}
        ${q.hybrid ? '<span class="chip hybrid">⧉ Hybrid</span>' : ''}
        ${q.topics.map(topicChip).join('')}
      </div>
      ${flagsHtml(q) ? `<div class="flags">${flagsHtml(q)}</div>` : ''}
      ${q.context ? `<div><div class="section-label">Context</div><div class="prose">${md(q.context, q.repo_path)}</div></div>` : ''}
      ${q.links.length ? `
        <div>
          <div class="section-label">Links</div>
          <ul class="links">
            ${q.links.map((l) => `<li><a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer" title="${esc(l.url)}">${ICON.link}<span>${esc(l.label || l.url)}</span>${l.label ? `<span class="link-host">${esc(hostOf(l.url))}</span>` : ''}</a></li>`).join('')}
          </ul>
        </div>` : ''}
      ${q.examples.length ? `
        <div>
          <div class="section-label">Examples</div>
          <div class="examples">
            ${q.examples.map((e) => `<div class="example">${e.label ? `<div class="example-label">${esc(e.label)}</div>` : ''}<pre>${esc(e.content)}</pre></div>`).join('')}
          </div>
        </div>` : ''}
      <div>
        <div class="section-label">Decision</div>
        ${q.decision ? `<div class="decision prose">${md(q.decision, q.repo_path)}</div>`
          : q.status === 'done' ? '<div class="decision empty">Done without a recorded decision.</div>'
          : '<button class="decision empty" data-decide>No decision yet. Record one…</button>'}
        ${q.status !== 'done' ? `
          <div class="decide-box" id="decide-box" hidden>
            <div class="field" style="margin-top:10px">
              <textarea id="decide-text" rows="3" data-md placeholder="What was agreed, and by whom">${esc(q.decision)}</textarea>
            </div>
            <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:8px">
              <button class="btn ghost small" data-decide-cancel>Cancel</button>
              <button class="btn success small" data-decide-save>Save and mark done</button>
            </div>
          </div>` : ''}
      </div>
      ${relationsHtml(q)}
      <div>
        <div class="section-label">Images <span class="section-hint">paste a screenshot with Ctrl+V or drop files here</span></div>
        <div class="shots">
          ${q.attachments.map((a) => `
            <figure class="shot">
              <a href="/api/attachments/${a.id}" target="_blank" rel="noopener" title="${esc(a.filename)} · ${Math.ceil(a.size / 1024)} KB">
                <img src="/api/attachments/${a.id}" alt="${esc(a.filename)}" loading="lazy">
              </a>
              <figcaption>${esc(a.filename)}</figcaption>
              <button class="icon-btn" data-delete-attachment="${a.id}" title="Remove image" aria-label="Remove ${esc(a.filename)}">${ICON.close}</button>
            </figure>`).join('')}
          <label class="shot add" title="Add PNG, JPEG, GIF or WebP images, up to 5 MB each">
            <input type="file" id="attach-input" accept="${IMAGE_TYPES.join(',')}" multiple hidden>
            <span aria-hidden="true">＋</span><span>Add image</span>
          </label>
        </div>
      </div>
      <div>
        <div class="section-label">Notes</div>
        ${q.notes.length ? `
          <ol class="notes">
            ${q.notes.map((n) => `
              <li class="note">
                <div class="note-head"><time datetime="${esc(n.created_at)}" title="${esc(fullDate(n.created_at))}">${ago(n.created_at)}</time>
                  <button class="icon-btn" data-delete-note="${n.id}" title="Delete note" aria-label="Delete note">${ICON.close}</button></div>
                <div class="prose">${md(n.body, q.repo_path)}</div>
              </li>`).join('')}
          </ol>` : ''}
        <div class="note-new">
          <textarea id="note-text" rows="2" data-md data-compact placeholder="Add a note: what was said, by whom, what is next"></textarea>
          <button class="btn small" data-add-note title="Ctrl + Enter">Add note</button>
        </div>
      </div>
      <dl class="facts">
        <dt>Priority</dt><dd>${PRIORITY_LABEL[q.priority]}</dd>
        ${q.due_date ? `<dt>Due</dt><dd class="${q.overdue ? 'overdue-text' : ''}">${esc(localDay(q.due_date).toLocaleDateString(undefined, { dateStyle: 'medium' }))} · ${dueRelative(q)}</dd>` : ''}
        ${q.repo_path || q.branch ? `<dt>Asked from</dt><dd>
          ${q.repo_path ? `<code title="${esc(q.repo_path)}">${esc(q.repo_path.split('/').filter(Boolean).pop() || q.repo_path)}</code>` : ''}
          ${q.branch ? `<span class="branch">${esc(q.branch)}</span>` : ''}
          ${q.repo_path ? `<a class="inline-link" href="${vscodeFileHref(q.repo_path)}" title="Open ${esc(q.repo_path)} in VS Code">Open in VS Code</a>` : ''}
        </dd>` : ''}
        ${q.asked_to ? `<dt>Asked to</dt><dd>${esc(q.asked_to)}</dd>` : ''}
        <dt>Saved by</dt><dd>${q.source === 'claude' ? 'Claude (approved)' : 'You'}</dd>
        <dt>Created</dt><dd>${fullDate(q.created_at)}</dd>
        <dt>Updated</dt><dd>${fullDate(q.updated_at)} · ${ago(q.updated_at)}</dd>
        ${q.done_at ? `<dt>Done</dt><dd>${fullDate(q.done_at)}</dd>` : ''}
      </dl>
      <details class="history" id="history">
        <summary>History</summary>
        <div class="history-list"><span class="muted">Loading…</span></div>
      </details>
    </div>
    <div class="drawer-foot">
      <button class="btn small" data-edit>✎ Edit <kbd>E</kbd></button>
      <button class="btn small danger ghost" data-delete>Delete</button>
      <span class="spacer"></span>
      <a class="btn small ask" id="ask-claude" aria-disabled="true" title="Open a new Claude chat in VS Code with this question filled in. It opens in the VS Code window you used last, and you send it yourself.">✦ Ask Claude</a>
      ${q.status === 'done'
        ? '<button class="btn small" data-reopen>Reopen</button>'
        : '<button class="btn small success" data-decide>✓ Record decision</button>'}
    </div>`;
  if (noteDraft) $('#note-text').value = noteDraft;
  $$('textarea[data-md]', d).forEach((ta) => markdownEditor(ta, { repo: () => q.repo_path, compact: 'compact' in ta.dataset }).refresh());
  loadMarkdown(q);
  if (historyUi.openFor === q.id) { $('#history').open = true; loadHistory(q); }
}

function relationsHtml(q) {
  const groups = [
    ['Duplicate of', q.duplicate_of ? [q.duplicate_of] : []],
    ['Blocked by', q.blocked_by],
    ['Blocks', q.blocks],
    ['Asked again in', q.duplicates],
  ].filter(([, refs]) => refs.length);
  if (!groups.length) return '';
  return `
    <div>
      <div class="section-label">Related questions</div>
      <dl class="relations">
        ${groups.map(([label, refs]) => `<dt>${label}</dt><dd>${refs.map((r) => `
          <button class="rel" data-open-q="${r.id}" title="Open #${r.id}">
            <span class="pill ${r.status}">${STATUS_LABEL[r.status]}</span><b>#${r.id}</b> <span class="rel-title">${esc(r.title)}</span>
          </button>`).join('')}</dd>`).join('')}
      </dl>
    </div>`;
}

export async function reloadOpen(id) {
  await refresh();
  if (state.openId === id) await openQuestion(id);
}

export function step(delta) {
  const i = state.questions.findIndex((q) => q.id === state.openId);
  const next = state.questions[Math.max(0, Math.min(state.questions.length - 1, i + delta))];
  if (!next) return;
  openQuestion(next.id);
  $(`.card[data-id="${next.id}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

// The panel's buttons, keys, images pasted or dropped, and its history.
export function bindDrawer() {
  $('#drawer').addEventListener('click', async (e) => {
    const q = state.current;
    if (!q) return;
    const statusBtn = e.target.closest('[data-status-value]');
    const nav = e.target.closest('[data-nav]');
    if (statusBtn) { if (statusBtn.dataset.statusValue !== q.status) setStatus(q, statusBtn.dataset.statusValue); }
    else if (nav) step(Number(nav.dataset.nav));
    else if (e.target.closest('[data-copy-link]')) {
      await run(async () => { await navigator.clipboard.writeText(`${location.origin}/#id=${q.id}`); toast('Link copied'); });
    } else if (e.target.closest('[data-close-drawer]')) closeDrawer();
    else if (e.target.closest('[data-edit]')) openEditor(q);
    else if (e.target.closest('[data-delete]')) deleteQuestion(q);
    else if (e.target.closest('[data-reopen]')) setStatus(q, 'open');
    else if (e.target.closest('[data-export]')) exportQuestions(e.target.closest('[data-export]').dataset.export, [q]);
    else if (e.target.closest('[data-open-q]')) openQuestion(Number(e.target.closest('[data-open-q]').dataset.openQ));
    else if (e.target.closest('[data-add-note]')) addNote(q);
    else if (e.target.closest('[data-delete-note]')) deleteNote(q, Number(e.target.closest('[data-delete-note]').dataset.deleteNote));
    else if (e.target.closest('[data-delete-attachment]')) deleteAttachment(q, Number(e.target.closest('[data-delete-attachment]').dataset.deleteAttachment));
    else if (e.target.closest('[data-decide]')) {
      $('#decide-box').hidden = false;
      $('#decide-text').focus();
    } else if (e.target.closest('[data-decide-cancel]')) $('#decide-box').hidden = true;
    else if (e.target.closest('[data-decide-save]')) {
      const decision = $('#decide-text').value;
      if (!decision.trim()) return toast('Write the decision first', { error: true });
      await run(async () => { await patchQuestion(q.id, { status: 'done', decision }); toast(`#${q.id} decided and done`); });
    }
  });
  $('#drawer').addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' || !(e.ctrlKey || e.metaKey)) return;
    if (e.target.id === 'decide-text') $('[data-decide-save]').click();
    else if (e.target.id === 'note-text') { e.preventDefault(); addNote(state.current); }
  });
  $('#drawer').addEventListener('change', (e) => {
    if (e.target.id === 'attach-input' && state.current) uploadImages(state.current, e.target.files);
  });
  // <details> fires toggle on itself only, so listen in the capture phase.
  $('#drawer').addEventListener('toggle', (e) => {
    if (e.target.id !== 'history' || !state.current) return;
    historyUi.openFor = e.target.open ? state.current.id : null;
    if (e.target.open) loadHistory(state.current);
  }, true);

  // Images: paste a screenshot anywhere while a question is open, or drop files on its panel.
  document.addEventListener('paste', (e) => {
    if (!state.current || document.querySelector('dialog[open]')) return;
    const files = [...(e.clipboardData?.files ?? [])].filter((f) => f.type.startsWith('image/'));
    if (!files.length) return;
    e.preventDefault();
    uploadImages(state.current, files);
  });
  const drawer = $('#drawer');
  drawer.addEventListener('dragover', (e) => {
    if (!e.dataTransfer?.types.includes('Files')) return;
    e.preventDefault();
    drawer.classList.add('dropping');
  });
  drawer.addEventListener('dragleave', (e) => { if (!drawer.contains(e.relatedTarget)) drawer.classList.remove('dropping'); });
  drawer.addEventListener('drop', (e) => {
    drawer.classList.remove('dropping');
    if (!e.dataTransfer?.files.length || !state.current) return;
    e.preventDefault();
    uploadImages(state.current, e.dataTransfer.files);
  });
}
