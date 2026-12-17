// Small pieces of HTML used in several places: chips, badges, flags, search highlights.

import { daysFromToday, dueText, fullDate } from '../lib/format.js';
import { esc, plural } from '../lib/util.js';
import { KIND } from './constants.js';
import { state } from './state.js';

// Marks the search words in already-escaped HTML. Tags and entities are split out first, so a match never lands
// inside one.
export function highlightHtml(html) {
  const terms = state.filters.q.split(/\s+/).filter(Boolean).map(esc);
  if (!terms.length) return html;
  const re = new RegExp(`(${terms.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi');
  return html.split(/(<[^>]+>|&[a-z#0-9]+;)/gi).map((part, i) => (i % 2 ? part : part.replace(re, '<mark>$1</mark>'))).join('');
}
export const highlight = (text) => highlightHtml(esc(text));

export const kindBadge = (q) => (q.kind === 'question' ? '' : `<span class="kind-badge ${q.kind}">${KIND[q.kind].icon} ${KIND[q.kind].label}</span>`);

export const projectChip = (p) => `<span class="chip project" style="--c:${esc(p.color)}"><span class="dot" style="background:${esc(p.color)}"></span>${esc(p.name)}</span>`;
export const topicChip = (t) => `<button class="chip topic" data-topic="${esc(t)}" title="Filter by topic">${esc(t)}</button>`;

// Small coloured flags on a card and in the drawer: what needs attention about a question.
export function flagsHtml(q) {
  const flags = [];
  if (q.overdue) flags.push(`<span class="flag overdue" title="Due ${esc(dueText(q.due_date))}">Overdue ${plural(-daysFromToday(q.due_date), 'day')}</span>`);
  else if (q.due_date && q.status !== 'done') flags.push(`<span class="flag due" title="Answer needed by ${esc(dueText(q.due_date))}">Due ${esc(dueText(q.due_date))}</span>`);
  if (q.blocked) {
    const waiting = q.blocked_by.filter((b) => b.status !== 'done').map((b) => `#${b.id}`).join(', ');
    flags.push(`<span class="flag blocked" title="Waiting on ${waiting}">Blocked by ${waiting}</span>`);
  }
  if (q.duplicate_of) flags.push(`<span class="flag dup" title="${esc(q.duplicate_of.title)}">Duplicate of #${q.duplicate_of.id}</span>`);
  if (q.stale) flags.push(`<span class="flag stale" title="No change since ${esc(fullDate(q.updated_at))}">Stale</span>`);
  return flags.join('');
}

export function dueRelative(q) {
  const days = daysFromToday(q.due_date);
  if (q.status === 'done') return days < 0 ? `${plural(-days, 'day')} ago` : days ? `in ${plural(days, 'day')}` : 'today';
  return days < 0 ? `overdue by ${plural(-days, 'day')}` : days === 0 ? 'due today' : `in ${plural(days, 'day')}`;
}
