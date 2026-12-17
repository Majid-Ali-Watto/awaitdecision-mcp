// AwaitDecision MCP UI: starts the page. Plain ES modules, no build step.
//
// lib/       generic pieces with no knowledge of this app's state (API calls, escaping, Markdown, widgets)
// core/      what the features share: constants, state, the URL, data loading, small HTML components
// features/  one file per part of the page; each renders its part and binds its own events

import { refresh } from './core/data.js';
import { state } from './core/state.js';
import { readHash } from './core/url.js';
import { bindMenus } from './lib/ui.js';
import { bindBulk } from './features/bulk.js';
import { bindDrawer, openQuestion } from './features/drawer.js';
import { bindEditor } from './features/editor.js';
import { bindList } from './features/list.js';
import { bindProjects } from './features/projects.js';
import { applyTheme, bindShell, renderSkeleton } from './features/shell.js';
import { bindShortcuts } from './features/shortcuts.js';
import { bindSidebar, renderScope } from './features/sidebar.js';
import { bindTrash } from './features/trash.js';

applyTheme();
readHash();
renderSkeleton();
// The order matters where handlers share an event: the menus' Escape must run before the shortcuts' Escape.
bindSidebar();
bindList();
bindBulk();
bindTrash();
bindMenus();
bindDrawer();
bindShell();
bindEditor();
bindProjects();
bindShortcuts();
renderScope();
await refresh();
if (state.openId) openQuestion(state.openId);
