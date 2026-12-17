// The dialog that creates, edits or deletes a project.

import { COLORS } from '../core/constants.js';
import { refresh } from '../core/data.js';
import { state } from '../core/state.js';
import { writeHash } from '../core/url.js';
import { api } from '../lib/api.js';
import { confirmDialog, run, toast } from '../lib/ui.js';
import { $ } from '../lib/util.js';
import { openQuestion } from './drawer.js';
import { editor, renderProjectPicker } from './editor.js';

const projectEditor = { id: null, color: COLORS[0], fromEditor: false };

export function openProjectDialog(project = null, fromEditor = false) {
  const form = $('#project-form');
  form.reset();
  projectEditor.id = project?.id ?? null;
  projectEditor.fromEditor = fromEditor;
  projectEditor.color = project?.color ?? COLORS[state.projects.length % COLORS.length];
  form.name.value = project?.name ?? '';
  form.name.classList.remove('invalid');
  $('#project-dialog-title').textContent = project ? 'Edit project' : 'New project';
  $('#delete-project').hidden = !project;
  renderSwatches();
  $('#project-dialog').showModal();
  form.name.focus();
}

function renderSwatches() {
  $('#swatches').innerHTML = COLORS.map((c) => `<button type="button" class="swatch${c === projectEditor.color ? ' active' : ''}" style="--c:${c}" data-color="${c}" aria-label="Colour ${c}"></button>`).join('');
}

async function saveProject() {
  const form = $('#project-form');
  const name = form.name.value.trim();
  form.name.classList.toggle('invalid', !name);
  if (!name) return form.name.focus();
  await run(async () => {
    const body = { name, color: projectEditor.color };
    const p = projectEditor.id
      ? await api(`/projects/${projectEditor.id}`, { method: 'PATCH', body })
      : await api('/projects', { method: 'POST', body });
    $('#project-dialog').close();
    toast(projectEditor.id ? 'Project saved' : `Project “${p.name}” created`);
    await refresh();
    if (state.current) openQuestion(state.current.id);
    if (projectEditor.fromEditor) { editor.projects.add(p.name); renderProjectPicker(); }
  });
}

async function deleteProject() {
  const p = state.projects.find((x) => x.id === projectEditor.id);
  if (!p) return;
  $('#project-dialog').close();
  if (!(await confirmDialog(`Delete project “${p.name}”?`, p.total_count ? `It still has ${p.total_count} question(s), so it cannot be deleted until they are moved or deleted.` : 'It has no questions.'))) return;
  await run(async () => {
    await api(`/projects/${p.id}`, { method: 'DELETE' });
    toast(`Project “${p.name}” deleted`);
    if (state.filters.project === p.id) state.filters.project = null;
    writeHash();
    await refresh();
  });
}

// The project dialog's form, colours and Delete.
export function bindProjects() {
  $('#project-form').addEventListener('submit', (e) => { e.preventDefault(); saveProject(); });
  $('#swatches').addEventListener('click', (e) => {
    const s = e.target.closest('[data-color]');
    if (s) { projectEditor.color = s.dataset.color; renderSwatches(); }
  });
  $('#delete-project').addEventListener('click', deleteProject);
}
