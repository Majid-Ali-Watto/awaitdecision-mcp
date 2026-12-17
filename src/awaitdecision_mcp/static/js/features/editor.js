// The dialog that creates or edits a question.

import { ICON, KIND, STATUS_LABEL } from '../core/constants.js';
import { refresh } from '../core/data.js';
import { state } from '../core/state.js';
import { api } from '../lib/api.js';
import { excerpt } from '../lib/markdown.js';
import { markdownEditor } from '../lib/md-editor.js';
import { questionPicker } from '../lib/question-picker.js';
import { confirmDialog, run, toast } from '../lib/ui.js';
import { $, $$, debounce, esc } from '../lib/util.js';
import { openQuestion } from './drawer.js';
import { openProjectDialog } from './projects.js';

export const editor = { id: null, projects: new Set(), topics: [], pickers: null, texts: null, similar: [] };

export function renderProjectPicker() {
  $('#project-picker').innerHTML = state.projects.length
    ? state.projects.map((p) => `<button type="button" class="chip project${editor.projects.has(p.name) ? ' active' : ''}" style="--c:${esc(p.color)}" data-pick="${esc(p.name)}" aria-pressed="${editor.projects.has(p.name)}"><span class="dot" style="background:${esc(p.color)}"></span>${esc(p.name)}</button>`).join('')
      + '<button type="button" class="chip" data-new-project>＋ New project</button>'
    : '<button type="button" class="btn small" data-new-project>＋ Create a project first</button>';
  // Label suggestions for examples follow the projects picked: "Mobile app accepts", "Mobile app refuses"…
  const labels = [...[...editor.projects].flatMap((n) => [`${n} accepts`, `${n} refuses`, `${n} returns`]),
    'Accepted', 'Refused', 'Expected', 'Actual', 'Current behaviour', 'Proposed'];
  $('#example-labels').innerHTML = labels.map((l) => `<option value="${esc(l)}">`).join('');
}

function renderTopicTags() {
  const box = $('#topic-input');
  $$('.chip', box).forEach((c) => c.remove());
  const input = $('input', box);
  editor.topics.forEach((t, i) => {
    const chip = document.createElement('span');
    chip.className = 'chip topic';
    chip.innerHTML = `${esc(t)}<button type="button" data-untag="${i}" aria-label="Remove ${esc(t)}">✕</button>`;
    box.insertBefore(chip, input);
  });
}

function addTopic(name) {
  const t = name.trim().replace(/^#/, '').slice(0, 60);
  if (t && !editor.topics.some((x) => x.toLowerCase() === t.toLowerCase())) editor.topics.push(t);
  renderTopicTags();
}

// Plain text boxes (example values) grow with their content, up to a limit.
function grow(ta) {
  ta.style.height = 'auto';
  ta.style.height = `${Math.min(ta.scrollHeight + 2, 320)}px`;
}

function renumberExamples() {
  const cards = $$('.example-card');
  cards.forEach((card, i) => {
    $('.example-num', card).textContent = i + 1;
    $('[data-move-example="-1"]', card).disabled = i === 0;
    $('[data-move-example="1"]', card).disabled = i === cards.length - 1;
  });
  $('#add-example').textContent = cards.length ? '＋ Add another example' : '＋ Add an example';
}

function addExampleRow(e = { label: '', content: '' }, focus = false) {
  const card = document.createElement('div');
  card.className = 'example-card';
  card.innerHTML = `
    <div class="example-card-head">
      <span class="example-num" aria-hidden="true"></span>
      <input class="example-label" placeholder="Label, e.g. Service A accepts" maxlength="120" value="${esc(e.label)}" list="example-labels" aria-label="Example label">
      <div class="example-tools">
        <button type="button" class="icon-btn" data-move-example="-1" title="Move up" aria-label="Move example up">${ICON.up}</button>
        <button type="button" class="icon-btn" data-move-example="1" title="Move down" aria-label="Move example down">${ICON.down}</button>
        <button type="button" class="icon-btn" data-remove-example title="Remove" aria-label="Remove example">${ICON.close}</button>
      </div>
    </div>
    <textarea class="example-content" rows="2" maxlength="20000" spellcheck="false" aria-label="Example value"
              placeholder="The value, request, response or error message">${esc(e.content)}</textarea>`;
  $('#example-rows').append(card);
  renumberExamples();
  if (focus) $('input', card).focus();
}

function addLinkRow(l = { label: '', url: '' }, focus = false) {
  const row = document.createElement('div');
  row.className = 'link-row';
  row.innerHTML = `
    <span class="link-icon" aria-hidden="true">${ICON.link}</span>
    <input class="link-label" placeholder="Label, e.g. TICKET-123" maxlength="120" value="${esc(l.label)}" aria-label="Link label">
    <input class="link-url" type="url" placeholder="https://…" maxlength="2000" value="${esc(l.url)}" spellcheck="false" aria-label="Link address">
    <button type="button" class="icon-btn" data-remove-link title="Remove" aria-label="Remove link">${ICON.close}</button>`;
  $('#link-rows').append(row);
  if (focus) $('input', row).focus();
}

// The rich text boxes and question pickers of the editor, made once.
function editorParts() {
  if (!editor.texts) {
    const repo = () => $('#editor-form').repo_path.value.trim();
    editor.texts = [markdownEditor($('#q-context'), { repo }), markdownEditor($('#q-decision'), { repo })];
    const exclude = () => (editor.id ? [editor.id] : []);
    editor.pickers = {
      blocked: questionPicker($('#blocked-picker'), { multiple: true, exclude }),
      duplicate: questionPicker($('#duplicate-picker'), { exclude }),
    };
  }
  return editor;
}

// While a new question is typed, list existing ones with a similar title, so a duplicate is not saved.
let similarController;
const checkSimilar = debounce(async () => {
  const form = $('#editor-form');
  const box = $('#similar');
  const title = form.title.value.trim();
  similarController?.abort();
  if (editor.id || title.length < 8) { box.hidden = true; return; }
  similarController = new AbortController();
  const found = await run(() => api(`/questions/similar?${new URLSearchParams({ title })}`, { signal: similarController.signal }));
  if (!found || form.title.value.trim() !== title) return;
  editor.similar = found;
  box.hidden = !found.length;
  box.innerHTML = `
    <div class="similar-head">Similar items already exist. Is yours one of these?</div>
    ${found.map((s) => `
      <div class="similar-item">
        <span class="status-dot ${s.status}" title="${STATUS_LABEL[s.status]}"></span>
        <a href="/#id=${s.id}" target="_blank" rel="noopener" title="Open #${s.id} in a new tab"><b>#${s.id}</b> ${esc(s.title)}</a>
        <button type="button" class="link-btn" data-mark-dup="${s.id}" title="Save yours as a duplicate of #${s.id}">Mark as duplicate</button>
        ${s.decision ? `<div class="similar-decision"><span class="excerpt-tag">Decision</span> ${excerpt(s.decision)}</div>` : ''}
      </div>`).join('')}`;
}, 350);

// The editor's title, button and prompt follow the type picked.
function showKind() {
  const form = $('#editor-form');
  const kind = KIND[form.kind.value];
  $('#editor-title').textContent = editor.id ? `Edit #${editor.id}` : `New ${kind.one}`;
  $('#editor-save').textContent = editor.id ? 'Save changes' : `Create ${kind.one}`;
  form.title.placeholder = kind.prompt;
}

export function openEditor(q = null) {
  const form = $('#editor-form');
  const { texts, pickers } = editorParts();
  form.reset();
  $$('.invalid', form).forEach((el) => el.classList.remove('invalid'));
  editor.id = q?.id ?? null;
  const preset = state.projects.find((p) => p.id === state.filters.project);
  editor.projects = new Set(q ? q.projects.map((p) => p.name) : preset ? [preset.name] : []);
  editor.topics = q ? [...q.topics] : state.filters.topic ? [state.filters.topic] : [];
  form.kind.value = q?.kind ?? (state.filters.kind || 'question');
  showKind();
  // A new question starts open and undecided; status and decision are set from its panel later.
  $('#status-field').hidden = !q;
  $('#decision-section').hidden = !q;
  form.title.value = q?.title ?? '';
  form.context.value = q?.context ?? '';
  form.status.value = q?.status ?? 'open';
  form.priority.value = q?.priority ?? 'normal';
  form.asked_to.value = q?.asked_to ?? '';
  form.decision.value = q?.decision ?? '';
  form.repo_path.value = q?.repo_path ?? '';
  form.branch.value = q?.branch ?? '';
  form.due_date.value = q?.due_date ?? '';
  $('#source-fields').open = Boolean(q?.repo_path || q?.branch);
  pickers.blocked.set(q?.blocked_by ?? []);
  pickers.duplicate.set(q?.duplicate_of ? [q.duplicate_of] : []);
  $('#example-rows').innerHTML = '';
  (q ? q.examples : [{ label: '', content: '' }]).forEach((e) => addExampleRow(e));
  renumberExamples();
  $('#link-rows').innerHTML = '';
  (q?.links ?? []).forEach((l) => addLinkRow(l));
  $('#similar').hidden = true;
  renderProjectPicker();
  renderTopicTags();
  texts.forEach((t) => t.reset());
  editor.snapshot = editorSnapshot();
  $('#editor').showModal();
  // Sizes depend on layout, which exists only once the dialog is shown.
  texts.forEach((t) => t.refresh());
  $$('.example-content').forEach(grow);
  form.title.focus();
}

function editorBody() {
  const form = $('#editor-form');
  const body = {
    title: form.title.value,
    context: form.context.value,
    kind: form.kind.value,
    priority: form.priority.value,
    asked_to: form.asked_to.value,
    repo_path: form.repo_path.value,
    branch: form.branch.value,
    projects: [...editor.projects],
    topics: editor.topics,
    examples: $$('.example-card').map((c) => ({ label: $('.example-label', c).value, content: $('.example-content', c).value }))
      .filter((e) => e.content.trim() || e.label.trim())
      .map((e) => ({ label: e.label, content: e.content.trim() ? e.content : e.label })),
    links: $$('.link-row').map((r) => ({ label: $('.link-label', r).value, url: $('.link-url', r).value.trim() }))
      .filter((l) => l.url || l.label.trim()),
    due_date: form.due_date.value || null,
    blocked_by: editor.pickers.blocked.get().map((x) => x.id),
    duplicate_of: editor.pickers.duplicate.get()[0]?.id ?? null,
  };
  if (editor.id) Object.assign(body, { status: form.status.value, decision: form.decision.value });
  return body;
}

// What the editor held when it opened, so closing it can tell whether anything would be lost.
const editorSnapshot = () => JSON.stringify([editorBody(), $('#topic-input input').value.trim()]);

export async function closeEditor() {
  if (editorSnapshot() !== editor.snapshot
      && !(await confirmDialog('Discard your changes?', 'What you typed in this question will be lost.', 'Discard'))) return;
  $('#editor').close();
}

async function saveEditor() {
  const form = $('#editor-form');
  const pending = $('#topic-input input');
  if (pending.value.trim()) { addTopic(pending.value); pending.value = ''; }

  form.title.classList.toggle('invalid', !form.title.value.trim());
  $('#project-picker').classList.toggle('invalid', editor.projects.size === 0);
  if (!form.title.value.trim()) { form.title.focus(); return toast('Write the question first', { error: true }); }
  if (editor.projects.size === 0) return toast('Pick at least one project', { error: true });
  const badUrls = $$('.link-row').filter((r) => {
    const url = $('.link-url', r);
    const bad = Boolean(url.value.trim() || $('.link-label', r).value.trim()) && !/^https?:\/\/\S+$/.test(url.value.trim());
    url.classList.toggle('invalid', bad);
    return bad;
  });
  if (badUrls.length) { $('.link-url', badUrls[0]).focus(); return toast('A link needs a web address starting with https:// or http://', { error: true }); }

  const body = editorBody();
  const save = $('#editor-save');
  save.disabled = true;
  await run(async () => {
    const q = editor.id
      ? await api(`/questions/${editor.id}`, { method: 'PATCH', body })
      : await api('/questions', { method: 'POST', body });
    $('#editor').close();
    toast(editor.id ? `#${q.id} saved` : `#${q.id} created`);
    await refresh();
    openQuestion(q.id);
  });
  save.disabled = false;
}

// The editor's form: projects, topics, examples, links, similar titles, kind.
export function bindEditor() {
  const form = $('#editor-form');
  form.addEventListener('submit', (e) => { e.preventDefault(); saveEditor(); });
  form.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); saveEditor(); }
  });
  $('#project-picker').addEventListener('click', (e) => {
    if (e.target.closest('[data-new-project]')) return openProjectDialog(null, true);
    const chip = e.target.closest('[data-pick]');
    if (!chip) return;
    const name = chip.dataset.pick;
    editor.projects.has(name) ? editor.projects.delete(name) : editor.projects.add(name);
    $('#project-picker').classList.remove('invalid');
    renderProjectPicker();
  });
  const topicInput = $('#topic-input input');
  topicInput.addEventListener('keydown', (e) => {
    if ((e.key === 'Enter' || e.key === ',') && topicInput.value.trim()) {
      e.preventDefault();
      addTopic(topicInput.value);
      topicInput.value = '';
    } else if (e.key === 'Enter') e.preventDefault();
    else if (e.key === 'Backspace' && !topicInput.value && editor.topics.length) {
      editor.topics.pop();
      renderTopicTags();
    }
  });
  // Picking from the datalist fires input without a keypress.
  topicInput.addEventListener('input', (e) => {
    if (!e.inputType && state.topics.some((t) => t.name === topicInput.value)) { addTopic(topicInput.value); topicInput.value = ''; }
  });
  $('#topic-input').addEventListener('click', (e) => {
    const x = e.target.closest('[data-untag]');
    if (x) { editor.topics.splice(Number(x.dataset.untag), 1); renderTopicTags(); }
    topicInput.focus();
  });
  $('#add-example').addEventListener('click', () => addExampleRow(undefined, true));
  $('#example-rows').addEventListener('click', (e) => {
    const card = e.target.closest('.example-card');
    if (!card) return;
    const move = e.target.closest('[data-move-example]');
    if (e.target.closest('[data-remove-example]')) {
      const next = card.nextElementSibling || card.previousElementSibling;
      card.remove();
      renumberExamples();
      (next ? $('.example-label', next) : $('#add-example')).focus();
    } else if (move) {
      const before = move.dataset.moveExample === '-1';
      const sibling = before ? card.previousElementSibling : card.nextElementSibling;
      if (sibling) {
        before ? sibling.before(card) : sibling.after(card);
        renumberExamples();
        move.disabled ? $('.example-label', card).focus() : move.focus();
      }
    }
  });
  $('#example-rows').addEventListener('input', (e) => { if (e.target.matches('.example-content')) grow(e.target); });
  $('#add-link').addEventListener('click', () => addLinkRow(undefined, true));
  $('#link-rows').addEventListener('click', (e) => {
    if (e.target.closest('[data-remove-link]')) e.target.closest('.link-row').remove();
  });
  form.title.addEventListener('input', checkSimilar);
  $$('input[name="kind"]', form).forEach((r) => r.addEventListener('change', showKind));
  $('#similar').addEventListener('click', (e) => {
    const mark = e.target.closest('[data-mark-dup]');
    const original = mark && editor.similar.find((s) => s.id === Number(mark.dataset.markDup));
    if (!original) return;
    editor.pickers.duplicate.set([original]);
    toast(`Will be saved as a duplicate of #${original.id}`);
  });
}
