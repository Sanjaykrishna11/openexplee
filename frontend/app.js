/* OpenExplee SPA — hash router + all screens, wired to the contract APIs. */
'use strict';

/* ---------- Navigation definition (layout-spec groups; task lane list) ---------- */
function icon(path) {
  return '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + path + '</svg>';
}
/* Theme-reactive chart colors: CSS var references stay live when the theme switches. */
function chartColors(n) { const out = []; for (let i = 1; i <= 6 && out.length < n; i++) out.push('var(--chart-' + i + ')'); return out; }

const ICONS = {
  dashboard: icon('<rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/>'),
  projects: icon('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>'),
  chat: icon('<path d="M21 12a8 8 0 0 1-8 8H4l2-3a8 8 0 1 1 15-5z"/>'),
  inbox: icon('<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5.1 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.5-6.9A2 2 0 0 0 16.7 4H7.3a2 2 0 0 0-1.8 1.1z"/>'),
  segments: icon('<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6"/><circle cx="17" cy="9" r="2.5"/><path d="M16 14.6c2.9.3 5 2.5 5 5.4"/>'),
  leads: icon('<path d="M4 6h16M4 12h16M4 18h10"/>'),
  outreach: icon('<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>'),
  analytics: icon('<path d="M3 3v18h18"/><path d="M7 15v3M12 10v8M17 6v12"/>'),
  agents: icon('<rect x="4" y="8" width="16" height="11" rx="2"/><path d="M12 8V4M8 4h8"/><circle cx="9" cy="13" r="1"/><circle cx="15" cy="13" r="1"/>'),
  memory: icon('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V4a2 2 0 0 0-2-2H6.5A2.5 2.5 0 0 0 4 4.5z"/><path d="M4 19.5A2.5 2.5 0 0 0 6.5 22H20v-5"/>'),
  websites: icon('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a15 15 0 0 1 0 18M12 3a15 15 0 0 0 0 18"/>'),
  tools: icon('<path d="M14.7 6.3a4.5 4.5 0 0 0-6 6L3 18l3 3 5.7-5.7a4.5 4.5 0 0 0 6-6L14 13l-3-3z"/>'),
  models: icon('<path d="M12 2v4M12 18v4M2 12h4M18 12h4"/><rect x="8" y="8" width="8" height="8" rx="2"/>'),
  tasks: icon('<path d="M9 6h11M9 12h11M9 18h11"/><path d="m3 6 1 1 2-2M3 12l1 1 2-2M3 18l1 1 2-2"/>'),
  deployment: icon('<rect x="2" y="4" width="20" height="6" rx="1"/><rect x="2" y="14" width="20" height="6" rx="1"/><path d="M6 7h.01M6 17h.01"/>'),
  doctor: icon('<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>'),
  settings: icon('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.9 2.9l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1-1.6 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.9-2.9l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.6-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.9-2.9l.1.1a1.7 1.7 0 0 0 1.9.3h0a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5h0a1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.9 2.9l-.1.1a1.7 1.7 0 0 0-.3 1.9v0a1.7 1.7 0 0 0 1.5 1h.1a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>'),
};
/* Sidebar: 6 core items + a collapsible "Advanced" group with everything
   else. Every existing route stays reachable; Websites is no longer a
   standalone section (it lives in Project Detail -> Knowledge & Pages). */
const NAV_CORE = [
  { route: 'dashboard', label: 'Dashboard', icon: ICONS.dashboard },
  { route: 'projects', label: 'Projects', icon: ICONS.projects },
  { route: 'email', label: 'Inbox / Email', icon: ICONS.inbox },
  { route: 'analytics', label: 'Analytics', icon: ICONS.analytics },
  { route: 'models', label: 'Connect AI', icon: ICONS.models },
  { route: 'settings', label: 'Settings', icon: ICONS.settings },
];
const NAV_ADVANCED = [
  { route: 'agents', label: 'Agents', icon: ICONS.agents },
  { route: 'memory', label: 'Memory', icon: ICONS.memory },
  { route: 'tools', label: 'Tools', icon: ICONS.tools },
  { route: 'tasks', label: 'Tasks', icon: ICONS.tasks },
  { route: 'deployment', label: 'Deployment', icon: ICONS.deployment },
  { route: 'doctor', label: 'System Health', icon: ICONS.doctor },
  { route: 'chat', label: 'Agent Chat', icon: ICONS.chat },
  { route: 'segments', label: 'Segments', icon: ICONS.segments },
  { route: 'leads', label: 'Leads', icon: ICONS.leads },
  { route: 'outreach', label: 'Outreach', icon: ICONS.outreach },
];
const NAV = [
  { group: 'Core', items: NAV_CORE },
  { group: 'Advanced', items: NAV_ADVANCED },
];
const ROUTE_TITLES = {
  dashboard: 'Dashboard', chat: 'Agent Chat', agents: 'Agents', tasks: 'Tasks',
  projects: 'Projects', project: 'Project', segments: 'Segments', segment: 'Segment',
  leads: 'Leads', outreach: 'Outreach', inbox: 'Email', email: 'Email', websites: 'Projects',
  memory: 'Memory', tools: 'Tools', models: 'Connect AI', deployment: 'Deployment',
  settings: 'Settings', analytics: 'Analytics', doctor: 'System Health',
};
const SEARCH_INDEX = [];
NAV.forEach(function (g) { g.items.forEach(function (i) { SEARCH_INDEX.push({ label: i.label, route: i.route, group: g.group }); }); });
SEARCH_INDEX.push({ label: 'Project Goal editor', route: 'projects', group: 'Work' });
SEARCH_INDEX.push({ label: 'API keys', route: 'models', group: 'Setup' });
SEARCH_INDEX.push({ label: 'Connect accounts (CLI)', route: 'models', group: 'Setup' });
SEARCH_INDEX.push({ label: 'Email accounts', route: 'email', group: 'Work' });
SEARCH_INDEX.push({ label: 'Inbox', route: 'email', group: 'Work' });
SEARCH_INDEX.push({ route: 'email', label: 'Email', group: 'Core' });
SEARCH_INDEX.push({ label: 'Knowledge & Pages (project websites)', route: 'projects', group: 'Core' });

const view = function () { return document.getElementById('view'); };
function setTitle(t) { document.getElementById('topbar-title').textContent = t; document.title = 'OpenExplee — ' + t; }
function pageHead(title, sub, actionsHtml) {
  return '<div class="page-head"><div><h1 class="page-title">' + esc(title) + '</h1>' +
    (sub ? '<div class="muted" style="margin-top:4px">' + esc(sub) + '</div>' : '') + '</div><div class="spacer"></div>' +
    (actionsHtml || '') + '</div>';
}
function needsProject() {
  if (OE.currentProjectId) return false;
  view().innerHTML = pageHead('Select a project first', '') +
    emptyState('No project selected', 'This section is scoped to a project. Pick one from the project switcher in the sidebar, or create a new project from its website URL.',
      '<a class="btn btn-primary" href="#/projects">Go to Projects</a>');
  return true;
}

/* ---------- Shell wiring ---------- */
function navAdvancedOpen(active) {
  if (NAV_ADVANCED.some(function (i) { return i.route === active; })) return true;
  try { return localStorage.getItem('oe_nav_advanced') === '1'; } catch (e) { return false; }
}
function renderNav(active) {
  const itemHtml = function (i) {
    return '<a class="nav-item' + (active === i.route ? ' active' : '') + '" href="#/' + i.route + '">' + i.icon + '<span class="lbl">' + esc(i.label) + '</span></a>';
  };
  const open = navAdvancedOpen(active);
  let h = '<div class="nav-group-label">Core</div>' + NAV_CORE.map(itemHtml).join('') +
    '<button type="button" class="nav-item nav-advanced-toggle" id="nav-advanced-toggle" aria-expanded="' + open + '" aria-controls="nav-advanced-items">' +
    icon('<path d="m6 9 6 6 6-6"/>') + '<span class="lbl">Advanced</span>' +
    '<span class="nav-badge">' + NAV_ADVANCED.length + '</span></button>' +
    '<div id="nav-advanced-items"' + (open ? '' : ' hidden') + '>' + NAV_ADVANCED.map(itemHtml).join('') + '</div>';
  document.getElementById('sidebar-nav').innerHTML = h;
  const toggle = document.getElementById('nav-advanced-toggle');
  if (toggle) toggle.addEventListener('click', function () {
    const box = document.getElementById('nav-advanced-items');
    const nowOpen = box ? box.hidden : false;
    if (box) box.hidden = !nowOpen;
    toggle.setAttribute('aria-expanded', String(nowOpen));
    try { localStorage.setItem('oe_nav_advanced', nowOpen ? '1' : '0'); } catch (e) { /* private mode */ }
  });
  /* Mobile nav: every item, no truncation — the bar scrolls horizontally. */
  document.getElementById('mobile-nav').innerHTML =
    '<strong style="margin-right:6px">OpenExplee</strong>' +
    NAV_CORE.concat(NAV_ADVANCED).map(function (i) {
      return '<a href="#/' + i.route + '"' + (active === i.route ? ' class="active"' : '') + '>' + esc(i.label) + '</a>';
    }).join('');
}
function renderProjectSwitcher() {
  const p = OE.currentProject();
  document.getElementById('ps-name').textContent = p ? p.name : 'No project';
  document.getElementById('ps-sub').textContent = p ? (p.domain || p.website_url || '') : 'Select or create a project';
}
async function refreshProjects() {
  try {
    const res = await apiGet('/api/projects');
    OE.projects = asArray(res, ['projects', 'items']);
    if (OE.currentProjectId && !OE.currentProject()) OE.setProject(OE.projects.length ? OE.projects[0].id : null);
    if (!OE.currentProjectId && OE.projects.length) OE.setProject(OE.projects[0].id);
  } catch (e) { OE.projects = []; }
  renderProjectSwitcher();
}
async function refreshEngine() {
  let status = null;
  try { status = await apiGet('/api/system/engine-status'); }
  catch (e) {
    try { status = await apiGet('/api/system/health'); } catch (e2) { status = null; }
  }
  OE.engine = status;
  const connected = !!(status && (status.connected === true || status.engine_connected === true || status.status === 'ok' || status.status === 'healthy' || status.engine === 'connected'));
  const label = status ? ('Engine: ' + (status.engine_name || status.provider || status.engine || (connected ? 'Connected' : 'Offline'))) : 'Engine: unreachable';
  [['engine-dot-sidebar', 'engine-text-sidebar'], ['engine-dot-top', 'engine-text-top']].forEach(function (pair) {
    const dot = document.getElementById(pair[0]), txt = document.getElementById(pair[1]);
    if (dot) dot.className = 'dot ' + (status ? (connected ? 'ok' : 'warn') : 'off');
    if (txt) txt.textContent = status ? label : 'Engine: Offline';
  });
}
function wireShell() {
  document.getElementById('logout-btn').addEventListener('click', async function () {
    try { await apiPost('/api/auth/logout'); } catch (e) { /* session may already be gone */ }
    setSessionHint(false);
    OE.user = null; showAuth();
  });
  document.getElementById('user-chip').addEventListener('click', function () { location.hash = '#/settings'; });
  const switcher = document.getElementById('project-switcher');
  const menu = document.getElementById('project-menu');
  switcher.addEventListener('click', function () {
    if (menu.hidden) {
      menu.innerHTML = (OE.projects.length
        ? OE.projects.map(function (p) {
            return '<button data-pid="' + esc(p.id) + '">' + esc(p.name) + ' <span class="faint">· ' + esc(p.domain || p.website_url || '') + '</span></button>';
          }).join('')
        : '<button disabled>No projects yet — create one in Projects</button>') +
        '<button data-pid="__new">+ New project…</button>';
      menu.hidden = false; switcher.setAttribute('aria-expanded', 'true');
      menu.querySelectorAll('button[data-pid]').forEach(function (b) {
        b.addEventListener('click', function () {
          menu.hidden = true;
          if (b.dataset.pid === '__new') { location.hash = '#/projects'; }
          else { OE.setProject(b.dataset.pid); renderProjectSwitcher(); route(); }
        });
      });
    } else { menu.hidden = true; switcher.setAttribute('aria-expanded', 'false'); }
  });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.project-switcher') && !e.target.closest('#project-menu')) menu.hidden = true;
    if (!e.target.closest('.topbar-search')) document.getElementById('search-results').hidden = true;
  });
  const search = document.getElementById('global-search');
  const results = document.getElementById('search-results');
  search.addEventListener('input', function () {
    const q = search.value.trim().toLowerCase();
    if (!q) { results.hidden = true; return; }
    const hits = SEARCH_INDEX.filter(function (i) { return i.label.toLowerCase().includes(q) || i.group.toLowerCase().includes(q); });
    results.innerHTML = hits.length
      ? hits.map(function (i, idx) { return '<button data-route="' + i.route + '">' + esc(i.label) + ' <span class="faint">· ' + esc(i.group) + '</span></button>'; }).join('')
      : '<button disabled>No section matches “' + esc(search.value) + '”</button>';
    results.hidden = false;
    results.querySelectorAll('button[data-route]').forEach(function (b) {
      b.addEventListener('click', function () { location.hash = '#/' + b.dataset.route; results.hidden = true; search.value = ''; });
    });
  });
  search.addEventListener('keydown', function (e) {
    if (e.key === 'Enter') { const first = results.querySelector('button[data-route]'); if (first) first.click(); }
  });
}

/* ---------- Auth views (hard gate) ----------
   While signed out, ONLY the auth screen exists: the app shell stays
   hidden (see #app[hidden] in styles.css), no route renders, and no app
   data is fetched. The mode comes from the backend (/api/auth/status):
   no accounts yet → Register (first run); afterwards → Login only, with
   no register form, link or toggle for visitors. */
async function showAuth() {
  document.getElementById('app').hidden = true;
  document.getElementById('view').innerHTML = '';
  const root = document.getElementById('auth-root');
  let mode = 'login';
  try {
    const st = await api('GET', '/api/auth/status', null, { allow401: true });
    if (st && st.registration_open) mode = 'register';
  } catch (e) { /* status unreachable → safest default is login-only */ }
  if (OE.user) return; // signed in meanwhile — bootApp owns the screen
  const isLogin = mode !== 'register';
  root.innerHTML =
    '<div class="auth-wrap"><div class="auth-card">' +
    '<div style="display:flex;align-items:center;gap:10px;margin-bottom:8px"><div class="logo-mark">O</div><strong style="font-size:18px;color:var(--text)">OpenExplee</strong></div>' +
    '<p class="muted" style="margin-top:0">' + (isLogin
      ? 'Free, open-source agentic GTM. Your data and API keys stay on your machine.'
      : 'Welcome — create the first account for this OpenExplee install. After this, sign-in is login-only; more accounts are created from inside by a signed-in user.') + '</p>' +
    '<div id="auth-error"></div>' +
    '<form id="auth-form">' +
    (isLogin ? '' : fieldHtml('auth-name', 'Name', '<input class="input" id="auth-name" name="name" type="text" autocomplete="name" required>')) +
    fieldHtml('auth-email', 'Email', '<input class="input" id="auth-email" name="email" type="email" autocomplete="email" required>') +
    fieldHtml('auth-password', 'Password', '<input class="input" id="auth-password" name="password" type="password" autocomplete="' + (isLogin ? 'current-password' : 'new-password') + '" required>', isLogin ? '' : 'Use at least 8 characters.') +
    '<button class="btn btn-primary btn-block" type="submit" style="margin-top:8px">' + (isLogin ? 'Log in' : 'Create account') + '</button></form>' +
    '</div></div>';
  document.getElementById('auth-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const payload = { email: document.getElementById('auth-email').value.trim(), password: document.getElementById('auth-password').value };
    if (!isLogin) payload.name = document.getElementById('auth-name').value.trim();
    await withBusy(btn, async function () {
      try {
        const res = await api('POST', isLogin ? '/api/auth/login' : '/api/auth/register', payload, { allow401: true });
        OE.user = (res && (res.user || res)) || null;
        if (OE.user) setSessionHint(true);
        await bootApp();
        toast(isLogin ? 'Welcome back' : 'Account created — welcome to OpenExplee', 'success');
      } catch (err) {
        document.getElementById('auth-error').innerHTML = errorPanel(err);
      }
    });
  });
}
function showApp() {
  document.getElementById('auth-root').innerHTML = '';
  document.getElementById('app').hidden = false;
  const u = OE.user || {};
  document.getElementById('user-avatar').textContent = initials(u.name || u.email || '?');
  document.getElementById('user-name').textContent = u.name || u.email || '';
}

/* ---------- Router ---------- */
const ROUTES = {};
function parseHash() {
  const raw = (location.hash || '#/dashboard').replace(/^#\/?/, '');
  const parts = raw.split('/').filter(Boolean);
  return { name: parts[0] || 'dashboard', param: parts[1] || null };
}
/* Fallback-chain snapshot, cached briefly — Lane A serves /chain from the
   same cached snapshot as /providers, so this stays cheap. */
let chainCache = { at: 0, data: null };
async function getChainCached(force) {
  if (!force && chainCache.data && (Date.now() - chainCache.at) < 60000) return chainCache.data;
  try {
    const d = await apiGet('/api/connect/chain');
    chainCache = { at: Date.now(), data: d };
    return d;
  } catch (e) { return chainCache.data; }
}
function chainActiveIsMock(chain) {
  if (!chain) return false;
  const a = String(chain.active || '');
  if (a) return a === 'mock' || a.slice(-5) === ':mock' || a.indexOf('mock') === 0;
  const links = Array.isArray(chain.chain) ? chain.chain : [];
  const act = links.find(function (l) { return l.active; });
  return act ? (act.id === 'mock' || act.entry === 'mock') : false;
}
function chainHasRealProvider(chain) {
  if (!chain) return null;
  const links = Array.isArray(chain.chain) ? chain.chain : [];
  if (links.length) return links.some(function (l) { return l.usable && l.id !== 'mock' && l.entry !== 'mock'; });
  const a = String(chain.active || '');
  return a ? !chainActiveIsMock(chain) : null;
}
/* UX-3c: dismissible Demo Mode banner while the active provider is mock. */
async function maybeMockBanner() {
  try {
    let dismissed = false;
    try { dismissed = sessionStorage.getItem('oe_mock_dismissed') === '1'; } catch (e) { /* ignore */ }
    if (dismissed) return;
    const chain = await getChainCached();
    if (!chainActiveIsMock(chain)) return;
    const v = view();
    if (!v || document.getElementById('mock-banner')) return;
    const d = document.createElement('div');
    d.id = 'mock-banner';
    d.className = 'inline-notice';
    d.setAttribute('role', 'status');
    d.innerHTML = '<div style="flex:1;min-width:220px"><strong>Demo Mode (Mock AI)</strong> — Connect a free AI provider in Connect AI for real research &amp; emails.</div>' +
      '<a class="btn btn-primary btn-sm" href="#/models">Connect a Free AI Provider</a>' +
      '<button class="btn btn-ghost btn-sm" id="mock-banner-dismiss" aria-label="Dismiss demo mode banner">×</button>';
    v.insertBefore(d, v.firstChild);
    document.getElementById('mock-banner-dismiss').addEventListener('click', function () {
      try { sessionStorage.setItem('oe_mock_dismissed', '1'); } catch (e) { /* ignore */ }
      d.remove();
    });
  } catch (e) { /* banner is best-effort only */ }
}

async function route() {
  if (!OE.user) return;
  const r = parseHash();
  /* Flow-1: Websites is no longer a standalone section — deep links land on Projects. */
  if (r.name === 'websites') { location.hash = '#/projects'; return; }
  const active = r.name === 'project' ? 'projects' : (r.name === 'segment' ? 'segments' : (r.name === 'inbox' ? 'email' : r.name));
  renderNav(active);
  setTitle(ROUTE_TITLES[r.name] || 'OpenExplee');
  const fn = ROUTES[r.name] || ROUTES.dashboard;
  view().innerHTML = skeletonRows(6);
  try { await fn(r.param); }
  catch (e) { view().innerHTML = pageHead(ROUTE_TITLES[r.name] || 'Error', '') + errorPanel(e); }
  maybeMockBanner();
  view().focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', route);
OE.onUnauthorized = function () { setSessionHint(false); if (OE.user) { OE.user = null; showAuth(); toast('Session expired — please log in again', 'error'); } };

/* V2-P2-9a: the session cookie is httponly and /api/auth/status carries no
   session flag, so boot keeps a non-sensitive local hint that THIS browser
   completed a login. Combined with the status check it gates the /me probe:
   a logged-out visit never calls /api/auth/me. */
function setSessionHint(on) {
  try {
    if (on) localStorage.setItem('oe_session_hint', '1');
    else localStorage.removeItem('oe_session_hint');
  } catch (e) { /* private mode */ }
}
function hasSessionHint() {
  try { return localStorage.getItem('oe_session_hint') === '1'; } catch (e) { return false; }
}

async function bootApp() {
  if (!OE.user) {
    /* Status FIRST: registration_open means no accounts exist yet, so no
       session can exist either. /api/auth/me is probed only when a session
       is possible (accounts exist + this browser logged in before). */
    let st = null;
    try { st = await api('GET', '/api/auth/status', null, { allow401: true }); } catch (e) { st = null; }
    const sessionPossible = hasSessionHint() && !(st && st.registration_open);
    if (sessionPossible) {
      try { const me = await api('GET', '/api/auth/me', null, { allow401: true }); OE.user = me && (me.user || me); }
      catch (e) { OE.user = null; }
    }
    if (OE.user) setSessionHint(true); else setSessionHint(false);
  }
  if (!OE.user || !OE.user.id && !OE.user.email) { OE.user = null; showAuth(); return; }
  showApp();
  if (typeof syncThemeFromServer === 'function') syncThemeFromServer();
  await refreshProjects();
  refreshEngine();
  if (!location.hash) location.hash = '#/dashboard';
  route();
}

/* ---------- Dashboard ---------- */
ROUTES.dashboard = async function () {
  setTitle('Dashboard');
  view().innerHTML = pageHead('Dashboard', 'What is happening, and what to do next.') + skeletonCards(4);
  const settled = await Promise.allSettled([
    apiGet('/api/system/stats'),
    apiGet(projectQs() ? '/api/analytics' + projectQs() : '/api/analytics'),
    apiGet('/api/tasks?limit=6'),
  ]);
  const statsRes = settled[0], analyticsRes = settled[1], tasksRes = settled[2];
  if (statsRes.status === 'rejected' && analyticsRes.status === 'rejected') {
    view().innerHTML = pageHead('Dashboard', '') + errorPanel(statsRes.reason, 'route()');
    return;
  }
  const stats = statsRes.status === 'fulfilled' ? (statsRes.value || {}) : {};
  const analytics = analyticsRes.status === 'fulfilled' ? (analyticsRes.value || {}) : {};
  const funnel = analytics.funnel || analytics.stages || stats.funnel || {};
  const pickNum = function () {
    for (let i = 0; i < arguments.length; i++) {
      const v = arguments[i];
      if (v !== undefined && v !== null && v !== '') return v;
    }
    return 0;
  };
  const funnelVal = function (key) {
    if (Array.isArray(funnel)) { const f = funnel.find(function (s) { return String(s.stage || s.name || '').toLowerCase() === key; }); return f ? pickNum(f.count, f.value) : 0; }
    return pickNum(funnel[key]);
  };
  const cards = [
    { label: 'Leads found', value: pickNum(stats.leads, stats.leads_count, stats.total_leads, funnelVal('leads')) },
    { label: 'Replies', value: pickNum(stats.replies, stats.replies_count, funnelVal('replies')) },
    { label: 'Meetings', value: pickNum(stats.meetings, stats.meetings_count, funnelVal('meetings')) },
    { label: 'Active segments', value: pickNum(stats.segments, stats.active_segments, stats.segments_count) },
  ];
  let funnelHtml = '';
  const stages = [
    { key: 'segments', label: 'Segments built' }, { key: 'leads', label: 'Leads found' },
    { key: 'contacted', label: 'Contacted' }, { key: 'replies', label: 'Replies' }, { key: 'meetings', label: 'Meetings' },
  ];
  const stageVals = stages.map(function (s) { return Number(funnelVal(s.key)) || 0; });
  const maxV = Math.max.apply(null, stageVals.concat([1]));
  const barColors = chartColors(5);
  funnelHtml = stages.map(function (s, i) {
    const prev = i > 0 ? stageVals[i - 1] : 0;
    const conv = i > 0 && prev > 0 ? ' · ' + Math.round(100 * stageVals[i] / prev) + '% of prev' : '';
    return '<div class="funnel-row"><div class="funnel-label">' + esc(s.label) + '</div>' +
      '<div class="funnel-track"><div class="funnel-bar" style="width:' + Math.max(1, Math.round(100 * stageVals[i] / maxV)) + '%;background:' + barColors[i] + '"></div></div>' +
      '<div class="funnel-val">' + fmtNum(stageVals[i]) + conv + '</div></div>';
  }).join('');
  let tasksHtml;
  if (tasksRes.status === 'rejected') tasksHtml = errorPanel(tasksRes.reason);
  else {
    const tasks = asArray(tasksRes.value, ['tasks', 'items']);
    tasksHtml = tasks.length ? '<div class="table-wrap"><table class="data"><thead><tr><th>Task</th><th>Agent</th><th>Status</th><th>Created</th></tr></thead><tbody>' +
      tasks.slice(0, 6).map(function (t) {
        return '<tr><td><a href="#/tasks">' + esc(t.title || t.kind || ('Task #' + t.id)) + '</a></td><td>' + esc(t.agent || '—') + '</td><td>' + statusPill(t.status) + '</td><td class="muted">' + fmtDate(t.created_at) + '</td></tr>';
      }).join('') + '</tbody></table></div>'
      : emptyState('No agent activity yet', 'Tasks appear here when agents research leads, draft outreach or handle replies.', '<a class="btn btn-primary" href="#/chat">Start in Agent Chat</a>');
  }
  /* Quick Start checklist: shown while no real (non-mock) provider is
     connected OR no project exists. Dismissal persists in localStorage. */
  let quickStartHtml = '';
  try {
    let qsDismissed = false;
    try { qsDismissed = localStorage.getItem('oe_quickstart_dismissed') === '1'; } catch (e) { /* ignore */ }
    if (!qsDismissed) {
      const chain = await getChainCached();
      const hasReal = chainHasRealProvider(chain);
      const hasProject = OE.projects.length > 0;
      if (hasReal === false || (hasReal === null && chainActiveIsMock(chain)) || !hasProject) {
        const stepRow = function (done, text) {
          return '<div class="list-row"><span class="pill ' + (done ? 'success' : 'warning') + '">' + (done ? 'Done' : 'To do') + '</span><span style="flex:1">' + text + '</span></div>';
        };
        quickStartHtml = '<div class="card section" id="quick-start-card"><div class="section-head"><h3>Quick Start</h3><div class="spacer"></div>' +
          '<button class="btn btn-ghost btn-sm" id="quick-start-dismiss">Dismiss</button></div>' +
          stepRow(hasReal === true, '1. Connect a free AI model') +
          stepRow(hasProject, '2. Create your first project') +
          '<div class="row-actions" style="margin-top:12px"><a class="btn btn-primary btn-sm" href="#/models">Connect a free AI model</a>' +
          '<a class="btn btn-secondary btn-sm" href="#/projects">Create your first project</a></div></div>';
      }
    }
  } catch (e) { /* checklist is best-effort only */ }
  const proj = OE.currentProject();
  const nextStep = !proj
    ? { text: 'Create your first project from your website URL — OpenExplee drafts your company profile from it.', btn: '<a class="btn btn-primary" href="#/projects">New project</a>' }
    : { text: 'Project “' + proj.name + '” is selected. Set its goal, approve segments in chat, then run a lead search.', btn: '<a class="btn btn-primary" href="#/project/' + esc(proj.id) + '">Open project</a>' };
  view().innerHTML = pageHead('Dashboard', 'What is happening, and what to do next.', '<span id="dash-health"></span>') +
    quickStartHtml +
    '<div class="grid grid-4 section">' + cards.map(function (c) {
      return '<div class="stat-card"><div class="micro-label">' + esc(c.label) + '</div><div class="stat-value">' + fmtNum(c.value) + '</div></div>';
    }).join('') + '</div>' +
    '<div class="split-2fr1fr section"><div class="card"><div class="section-head"><h3>GTM funnel</h3><div class="spacer"></div><a class="btn btn-ghost btn-sm" href="#/analytics">Full analytics</a></div>' +
    /* V2-P2-9d: bars only here — the identical stage table lives on the
       Analytics page; rendering it twice was pure duplication. */
    (analyticsRes.status === 'rejected' ? errorPanel(analyticsRes.reason) : funnelHtml) +
    '</div>' +
    '<div class="card"><h3 style="margin-bottom:8px">Your next step</h3><p class="muted">' + esc(nextStep.text) + '</p>' + nextStep.btn +
    '<div style="margin-top:16px"><div class="micro-label" style="margin-bottom:6px">Engine</div><div class="small">' + esc(OE.engine ? (OE.engine.provider || OE.engine.engine_name || OE.engine.status || 'reported by /api/system/engine-status') : 'Status unavailable') + '</div></div></div></div>' +
    '<div class="section"><div class="section-head"><h3>Recent tasks</h3><div class="spacer"></div><a class="btn btn-ghost btn-sm" href="#/tasks">All tasks</a></div>' + tasksHtml + '</div>';
  const qsDismiss = document.getElementById('quick-start-dismiss');
  if (qsDismiss) qsDismiss.addEventListener('click', function () {
    try { localStorage.setItem('oe_quickstart_dismissed', '1'); } catch (e) { /* ignore */ }
    const card = document.getElementById('quick-start-card');
    if (card) card.remove();
  });
  /* Subtle system-health indicator — hidden silently if diagnostics is unavailable. */
  apiGet('/api/diagnostics').then(function (d) {
    const el = document.getElementById('dash-health');
    if (!el || !d || typeof d !== 'object') return;
    const checks = Array.isArray(d.checks) ? d.checks : [];
    const count = function (st) { return checks.filter(function (c) { return String(c.status || '').toLowerCase() === st; }).length; };
    const errs = d.overall && typeof d.overall.errors === 'number' ? d.overall.errors : count('error');
    const warns = d.overall && typeof d.overall.warnings === 'number' ? d.overall.warnings : count('warning');
    const n = errs + warns;
    const color = errs > 0 ? 'var(--danger)' : (warns > 0 ? 'var(--warning)' : 'var(--success)');
    el.innerHTML = '<a class="health-link" href="#/doctor" title="Open System Health"><span class="dot" style="background:' + color + '"></span>System health: ' + (n === 0 ? 'OK' : n + (n === 1 ? ' issue' : ' issues')) + '</a>';
  }).catch(function () { /* diagnostics unavailable — stay silent, no fake state */ });
};

/* ---------- Chat ---------- */
const chatState = { sessionId: null, messages: [], busy: false };
function segmentProposalCard(draft, idx) {
  const criteria = asLines(draft.positive_criteria || draft.criteria || draft.keywords);
  return '<div class="proposal-card" data-proposal="' + idx + '"><div class="micro-label" style="margin-bottom:6px">Segment proposal — needs your approval</div>' +
    '<div style="font-weight:700;color:var(--text);font-size:15px">' + esc(draft.name || 'Untitled segment') + '</div>' +
    (draft.pain ? '<div class="small" style="margin-top:4px"><strong>Pain:</strong> ' + esc(draft.pain) + '</div>' : '') +
    (draft.use_case ? '<div class="small"><strong>Use case:</strong> ' + esc(draft.use_case) + '</div>' : '') +
    (criteria.length ? '<div class="small" style="margin-top:6px">' + criteria.slice(0, 5).map(function (c) { return '<div>• ' + esc(c) + '</div>'; }).join('') + '</div>' : '') +
    '<div class="row-actions" style="margin-top:12px"><button class="btn btn-primary btn-sm" data-approve="' + idx + '">Approve segment</button>' +
    '<button class="btn btn-secondary btn-sm" data-edit="' + idx + '">Edit in chat</button></div></div>';
}
function renderChatMessages() {
  const list = document.getElementById('chat-messages');
  if (!list) return;
  if (!chatState.messages.length) {
    list.innerHTML = emptyState('Talk to your GTM agent', 'Describe your ideal customer. The agent drafts segments and project docs here for your approval — nothing is saved until you approve it.',
      '');
    return;
  }
  list.innerHTML = chatState.messages.map(function (m, i) {
    const meta = parseJsonField(m.meta, {}) || {};
    const draft = meta.segment_proposal || meta.segment || meta.proposal || null;
    const isUser = m.role === 'user';
    return '<div class="msg ' + (isUser ? 'user' : 'agent') + '"><div style="max-width:88%">' +
      '<div class="who">' + (isUser ? 'You' : 'Agent' + (meta.agent ? ' · ' + esc(meta.agent) : '')) + '</div>' +
      '<div class="bubble">' + nl2br(m.content || '') + '</div>' +
      (draft ? segmentProposalCard(draft, i) : '') + '</div></div>';
  }).join('');
  list.querySelectorAll('[data-approve]').forEach(function (b) {
    b.addEventListener('click', async function () {
      const m = chatState.messages[Number(b.dataset.approve)];
      const meta = parseJsonField(m.meta, {}) || {};
      const draft = meta.segment_proposal || meta.segment || meta.proposal || {};
      await withBusy(b, async function () {
        try {
          /* The chat backend persists proposals as draft segments and puts
             their id in meta.segment_id — approve that row, don't duplicate. */
          const draftId = draft.id || meta.segment_id;
          if (draftId) await apiPost('/api/segments/' + draftId + '/approve', {});
          else await apiPost('/api/segments', Object.assign({}, draft, { project_id: OE.currentProjectId }));
          toast('Segment approved and saved', 'success');
          b.textContent = 'Approved'; b.disabled = true;
        } catch (e) { toast('Approve failed: ' + e.message, 'error'); }
      });
    });
  });
  list.querySelectorAll('[data-edit]').forEach(function (b) {
    b.addEventListener('click', function () {
      const ta = document.getElementById('chat-input');
      ta.value = 'Please revise the segment proposal: ';
      ta.focus();
    });
  });
  const col = document.getElementById('chat-scroll');
  if (col) col.scrollTop = col.scrollHeight;
}
ROUTES.chat = async function () {
  if (needsProject()) { setTitle('Agent Chat'); return; }
  setTitle('Agent Chat');
  view().innerHTML = pageHead('Agent Chat', 'Draft segments and project docs with the agent. Approvals happen inline.') +
    '<div class="chat-layout"><div class="chat-col"><div id="chat-scroll" style="max-height:62vh;overflow-y:auto;padding-right:4px"><div class="msg-list" id="chat-messages"></div></div>' +
    '<div class="composer"><div class="small muted" style="margin-bottom:6px">Brain: <span id="chat-engine">' + esc(OE.engine ? (OE.engine.provider || OE.engine.engine_name || 'engine status in Models') : 'see Connect / Models') + '</span> · Project: ' + esc((OE.currentProject() || {}).name || '') + '</div>' +
    '<div class="composer-box"><textarea id="chat-input" rows="2" placeholder="Describe your ideal customer — e.g. “Dental clinics in Texas with 5-20 staff who run ads but have no CRM…”" aria-label="Message the agent"></textarea>' +
    '<button class="btn btn-primary" id="chat-send">Send</button></div></div></div>' +
    '<aside class="card"><h3 style="margin-bottom:8px">This chat will produce</h3>' +
    '<div class="list-row"><span>Segment draft (approve inline)</span><div class="spacer" style="flex:1"></div><span class="pill info">in chat</span></div>' +
    '<div class="list-row"><span>Project docs &amp; profile updates</span><div class="spacer" style="flex:1"></div><span class="pill">on approve</span></div>' +
    '<div class="list-row"><span>Lead search tasks</span><div class="spacer" style="flex:1"></div><span class="pill">after segment</span></div>' +
    '<p class="small muted">Past chats and agent runs live under <a href="#/tasks">Tasks</a>. Agent behaviour is configured under <a href="#/agents">Agents</a>.</p></aside></div>';
  renderChatMessages();
  /* Load history for the current project from the canonical chat API
     (gtm_api.py: GET/POST /api/chat/sessions, /{id}/messages). */
  try {
    const res = await apiGet('/api/chat/sessions' + projectQs());
    const sessions = asArray(res, ['sessions', 'items']);
    if (sessions.length) {
      chatState.sessionId = sessions[0].id;
      const msgs = await apiGet('/api/chat/sessions/' + chatState.sessionId + '/messages');
      chatState.messages = asArray(msgs, ['messages', 'items']);
      renderChatMessages();
    }
  } catch (e) { /* chat history unavailable — the composer creates a session on first send */ }
  const send = async function () {
    const ta = document.getElementById('chat-input');
    const text = ta.value.trim();
    if (!text || chatState.busy) return;
    chatState.messages.push({ role: 'user', content: text });
    renderChatMessages();
    ta.value = '';
    chatState.busy = true;
    const btn = document.getElementById('chat-send'); btn.disabled = true; btn.textContent = 'Working…';
    try {
      /* Canonical flow: ensure a session exists, then post the message to
         /api/chat/sessions/{id}/messages with {content}. */
      if (!chatState.sessionId) {
        const s = await apiPost('/api/chat/sessions', { project_id: OE.currentProjectId ? Number(OE.currentProjectId) : null });
        const sess = (s && s.session) || s;
        if (sess && sess.id !== undefined) chatState.sessionId = sess.id;
      }
      const res = await apiPost('/api/chat/sessions/' + chatState.sessionId + '/messages', { content: text });
      if (res) {
        if (res.session_id) chatState.sessionId = res.session_id;
        const reply = res.reply || res.message || res.content || (res.assistant_message && res.assistant_message.content) || '';
        const meta = (res.assistant_message && res.assistant_message.meta) || res.meta || (res.segment_proposal ? { segment_proposal: res.segment_proposal } : (res.segment ? { segment_proposal: res.segment } : {}));
        if (reply || meta.segment_proposal) chatState.messages.push({ role: 'assistant', content: reply || 'Here is the segment draft:', meta: meta });
        else if (Array.isArray(res.messages)) { chatState.messages = res.messages; }
      }
    } catch (e) {
      chatState.messages.push({ role: 'assistant', content: 'Backend module unavailable: the chat endpoint (' + (e.path || '/api/chat/sessions') + ') returned: ' + e.message, meta: {} });
    }
    chatState.busy = false;
    btn.disabled = false; btn.textContent = 'Send';
    renderChatMessages();
  };
  document.getElementById('chat-send').addEventListener('click', send);
  document.getElementById('chat-input').addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
  });
};

/* ---------- Agents ---------- */
ROUTES.agents = async function () {
  setTitle('Agents');
  view().innerHTML = pageHead('Agents', 'Configure each agent: instructions, allowed tools, enabled state.') + skeletonRows(5);
  let agents;
  try { agents = asArray(await apiGet('/api/agents'), ['agents', 'items']); }
  catch (e) { view().innerHTML = pageHead('Agents', '') + errorPanel(e, 'route()'); return; }
  if (!agents.length) {
    view().innerHTML = pageHead('Agents', '') + emptyState('No agents configured', 'The backend seeds default agents (scout, writer, sender, handler, analyst, gtm). None were returned by /api/agents.', '<button class="btn btn-primary" onclick="route()">Retry</button>');
    return;
  }
  view().innerHTML = pageHead('Agents', 'Configure each agent: instructions, allowed tools, enabled state.') +
    agents.map(function (a, i) {
      const tools = asLines(a.tools);
      return '<div class="card section" data-agent="' + i + '"><div class="section-head"><div>' +
        '<span style="font-weight:700;color:var(--text);font-size:15px">' + esc(a.name) + '</span> ' + statusPill(a.enabled ? 'active' : 'draft') +
        (a.role ? '<div class="small muted">' + esc(a.role) + '</div>' : '') + '</div><div class="spacer"></div>' +
        '<label class="checkbox-row"><input type="checkbox" data-f="enabled" ' + (a.enabled ? 'checked' : '') + '> Enabled</label></div>' +
        fieldHtml('ag-inst-' + i, 'Instructions', '<textarea class="input" data-f="instructions" rows="4">' + esc(a.instructions || '') + '</textarea>', 'What this agent should do, in plain language.') +
        fieldHtml('ag-tools-' + i, 'Tools (one per line)', '<textarea class="input mono" data-f="tools" rows="3">' + esc(tools.join('\n')) + '</textarea>', 'Available: web_search, fetch_page, memory_search, memory_write, crawl_website, find_email, draft_email, classify_reply, score_lead.') +
        fieldHtml('ag-prov-' + i, 'Provider preference (optional)', '<input class="input" data-f="provider_pref" value="' + escAttr(a.provider_pref || '') + '" placeholder="e.g. cli, openai_compat — blank = engine order">') +
        '<div class="row-actions"><button class="btn btn-primary btn-sm" data-save="' + i + '">Save agent</button>' +
        '<a class="btn btn-ghost btn-sm" href="#/tasks">View its tasks</a></div></div>';
    }).join('');
  view().querySelectorAll('[data-save]').forEach(function (b) {
    b.addEventListener('click', async function () {
      const card = b.closest('[data-agent]');
      const a = agents[Number(b.dataset.save)];
      const body = {
        name: a.name, role: a.role,
        instructions: card.querySelector('[data-f="instructions"]').value,
        tools: card.querySelector('[data-f="tools"]').value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean),
        enabled: card.querySelector('[data-f="enabled"]').checked,
        provider_pref: card.querySelector('[data-f="provider_pref"]').value.trim(),
      };
      await withBusy(b, async function () {
        try { await apiSave('/api/agents/' + encodeURIComponent(a.id !== undefined ? a.id : a.name), body); toast('Agent “' + a.name + '” saved', 'success'); }
        catch (e) { toast('Save failed: ' + e.message, 'error'); }
      });
    });
  });
};

/* ---------- Tasks ---------- */
const taskState = { status: '' };
ROUTES.tasks = async function () {
  setTitle('Tasks');
  view().innerHTML = pageHead('Tasks', 'Every agent run, with logs. Cancel or re-run from here.') + skeletonRows(6);
  let tasks;
  try { tasks = asArray(await apiGet('/api/tasks' + qs({ status: taskState.status, limit: 100 })), ['tasks', 'items']); }
  catch (e) { view().innerHTML = pageHead('Tasks', '') + errorPanel(e, 'route()'); return; }
  const chips = ['', 'queued', 'running', 'done', 'failed', 'cancelled'].map(function (s) {
    return '<button class="btn btn-secondary btn-sm filter-chip" data-status="' + s + '" aria-pressed="' + (taskState.status === s) + '">' + (s || 'All') + '</button>';
  }).join('');
  view().innerHTML = pageHead('Tasks', 'Every agent run, with logs. Cancel or re-run from here.') +
    '<div class="toolbar">' + chips + '<div class="spacer"></div><span class="muted small">' + tasks.length + ' task(s)</span></div>' +
    (tasks.length
      ? '<div class="table-wrap"><table class="data"><thead><tr><th>Title</th><th>Agent</th><th>Kind</th><th>Status</th><th>Created</th><th></th></tr></thead><tbody>' +
        tasks.map(function (t, i) {
          return '<tr><td>' + esc(t.title || t.kind || ('Task #' + t.id)) + (t.error ? '<div class="small" style="color:var(--danger)">' + esc(t.error) + '</div>' : '') + '</td>' +
            '<td>' + esc(t.agent || '—') + '</td><td>' + esc(t.kind || '—') + '</td><td>' + statusPill(t.status) + '</td>' +
            '<td class="muted">' + fmtDate(t.created_at) + '</td>' +
            '<td><div class="row-actions"><button class="btn btn-secondary btn-sm" data-logs="' + i + '">Logs</button>' +
            (t.status === 'queued' || t.status === 'failed' ? '<button class="btn btn-secondary btn-sm" data-run="' + esc(t.id) + '">Run now</button>' : '') +
            (t.status === 'queued' || t.status === 'running' ? '<button class="btn btn-danger btn-sm" data-cancel="' + esc(t.id) + '">Cancel</button>' : '') +
            '</div><div data-logslot="' + i + '"></div></td></tr>';
        }).join('') + '</tbody></table></div>'
      : emptyState('No tasks yet', 'Agent runs (lead searches, draft writing, heartbeat outreach) will appear here.', '<a class="btn btn-primary" href="#/chat">Start in Agent Chat</a>'));
  view().querySelectorAll('[data-status]').forEach(function (b) {
    b.addEventListener('click', function () { taskState.status = b.dataset.status; route(); });
  });
  view().querySelectorAll('[data-cancel]').forEach(function (b) {
    b.addEventListener('click', async function () {
      await withBusy(b, async function () {
        try { await apiPost('/api/tasks/' + b.dataset.cancel + '/cancel', {}); toast('Task cancelled', 'success'); route(); }
        catch (e) { toast('Cancel failed: ' + e.message, 'error'); }
      });
    });
  });
  view().querySelectorAll('[data-run]').forEach(function (b) {
    b.addEventListener('click', async function () {
      await withBusy(b, async function () {
        try { await apiPost('/api/tasks/' + b.dataset.run + '/run', {}); toast('Task run requested', 'success'); route(); }
        catch (e) { toast('Run failed: ' + e.message, 'error'); }
      });
    });
  });
  view().querySelectorAll('[data-logs]').forEach(function (b) {
    b.addEventListener('click', async function () {
      const t = tasks[Number(b.dataset.logs)];
      const slot = view().querySelector('[data-logslot="' + b.dataset.logs + '"]');
      if (slot.innerHTML) { slot.innerHTML = ''; return; }
      slot.innerHTML = '<div class="small muted">Loading logs…</div>';
      try {
        const res = await apiGet('/api/tasks/' + t.id + '/logs');
        const logs = asArray(res, ['logs', 'items']);
        const result = parseJsonField(t.result, t.result);
        slot.innerHTML = '<div style="min-width:320px;max-width:560px;text-align:left;margin-top:8px">' +
          (logs.length ? logs.map(function (l) { return '<div class="log-line"><span class="faint">' + fmtDate(l.created_at) + '</span> [' + esc(l.level || 'info') + '] ' + esc(l.message || '') + '</div>'; }).join('') : '<div class="small muted">No log lines for this task.</div>') +
          (result ? '<div class="micro-label" style="margin-top:8px">Result</div><pre class="code">' + esc(typeof result === 'string' ? result : JSON.stringify(result, null, 2)) + '</pre>' : '') + '</div>';
      } catch (e) { slot.innerHTML = errorPanel(e); }
    });
  });
};

/* ---------- Projects ---------- */
/* V2-P1-8: shared delete-project flow — confirm via the standard modal,
   DELETE, clear OE.currentProjectId when it pointed at the deleted project,
   then back to the Projects list. */
async function deleteProjectFlow(project) {
  if (!project || project.id === undefined) return;
  if (!(await confirmModal('Delete this project?', '“' + (project.name || 'This project') + '” and its segments, leads and profile docs on this machine will be permanently deleted. This cannot be undone.', 'Delete project'))) return;
  try {
    await apiDel('/api/projects/' + encodeURIComponent(project.id));
    if (String(OE.currentProjectId) === String(project.id)) OE.setProject(null);
    closeModal();
    toast('Project deleted', 'success');
    await refreshProjects();
    location.hash = '#/projects';
    if (parseHash().name === 'projects') route();
  } catch (e) { toast('Delete failed: ' + e.message, 'error'); }
}
/* Project create/edit — one form. Create kicks off research on the backend;
   edit saves the same fields via PUT /api/projects/{id}. */
async function projectFormModal(existing) {
  const isEdit = !!existing;
  let emailAccounts = [];
  try { emailAccounts = asArray(await apiGet('/api/email/accounts'), ['accounts', 'items']); } catch (e) { /* select falls back to None */ }
  const boundId = existing
    ? (existing.email_account_id || (Array.isArray(existing.email_accounts) && existing.email_accounts[0] ? existing.email_accounts[0].id : '') || '')
    : '';
  const txt = function (v) { return Array.isArray(v) ? v.join('\n') : (v || ''); };
  const m = openModal('<div class="modal-head"><h3>' + (isEdit ? 'Edit project' : 'New project') + '</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
    /* V2-P2-9b: the field list scrolls inside .modal-scroll; the action row
       is a sticky footer, so the submit button stays reachable at 1280x800.
       Only Name is required by the backend (ProjectIn) — everything else is
       honestly marked optional. */
    '<form id="pf-form"><div class="modal-scroll">' +
    fieldHtml('pf-name', 'Name *', '<input class="input" id="pf-name" type="text" required placeholder="e.g. Acme Consulting" value="' + escAttr(existing ? (existing.name || '') : '') + '">', 'Required — shown in the sidebar switcher and on reports.') +
    fieldHtml('pf-url', 'Website URL (optional)', '<input class="input" id="pf-url" type="url" placeholder="https://yourcompany.com" value="' + escAttr(existing ? (existing.website_url || '') : '') + '">', 'The agent crawls this site during research to build the business profile.') +
    fieldHtml('pf-desc', 'Description (optional)', '<textarea class="input" id="pf-desc" rows="2" placeholder="What does this business do, in one or two sentences?">' + esc(existing ? (existing.description || '') : '') + '</textarea>') +
    fieldHtml('pf-services', 'Services offered (optional)', '<textarea class="input" id="pf-services" rows="3" placeholder="One service per line">' + esc(existing ? txt(existing.services) : '') + '</textarea>', 'One service per line — research and segment drafts are built from these.') +
    fieldHtml('pf-audience', 'Target audience (optional)', '<input class="input" id="pf-audience" type="text" placeholder="e.g. Dental clinics with 2–10 staff in the US" value="' + escAttr(existing ? txt(existing.target_audience) : '') + '">', 'Who you sell to — industries, company size, roles.') +
    fieldHtml('pf-tone', 'Tone / brand notes (optional)', '<input class="input" id="pf-tone" type="text" placeholder="e.g. Direct and friendly, no hype" value="' + escAttr(existing ? txt(existing.tone_notes) : '') + '">', 'How outreach for this project should sound.') +
    fieldHtml('pf-details', 'Anything else the agent should know (optional)', '<textarea class="input" id="pf-details" rows="3" placeholder="Pricing, proof points, offers, things to avoid…">' + esc(existing ? txt(existing.details) : '') + '</textarea>') +
    fieldHtml('pf-email', 'Email account for this project (optional)', '<select class="input" id="pf-email"><option value="">None — use my default account</option>' +
      emailAccounts.map(function (a) { return '<option value="' + esc(a.id) + '"' + (String(a.id) === String(boundId) ? ' selected' : '') + '>' + esc(a.label || a.email_address) + ' (' + esc(a.email_address) + ')</option>'; }).join('') + '</select>', 'Outreach and replies for this project send from this mailbox.') +
    (isEdit ? '<div style="margin-top:16px;border-top:1px solid var(--border);padding-top:16px"><div class="micro-label" style="margin-bottom:6px">Danger zone</div>' +
      '<button type="button" class="btn btn-danger" id="pf-delete">Delete project</button>' +
      '<p class="small muted" style="margin:6px 0 0">Permanently deletes this project and its data on this machine.</p></div>' : '') +
    '</div>' +
    '<div id="pf-error"></div>' +
    '<div class="row-actions modal-actions" style="justify-content:flex-end"><button type="button" class="btn btn-secondary" data-close>Cancel</button>' +
    '<button type="submit" class="btn btn-primary">' + (isEdit ? 'Save changes' : 'Create project & research') + '</button></div></form>', { wide: true });
  m.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
  const pfDelete = m.querySelector('#pf-delete');
  if (pfDelete) pfDelete.addEventListener('click', function () { deleteProjectFlow(existing); });
  m.querySelector('#pf-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const val = function (id) { return document.getElementById(id).value.trim(); };
    const emailVal = document.getElementById('pf-email').value;
    const body = {
      name: val('pf-name'),
      website_url: val('pf-url'),
      description: val('pf-desc'),
      services: val('pf-services'),
      target_audience: val('pf-audience'),
      tone_notes: val('pf-tone'),
      details: val('pf-details'),
      email_account_id: emailVal ? Number(emailVal) : null,
    };
    await withBusy(btn, async function () {
      try {
        if (isEdit) {
          await apiSave('/api/projects/' + encodeURIComponent(existing.id), body);
          closeModal(); toast('Project saved', 'success');
          await refreshProjects(); route();
        } else {
          const created = await apiPost('/api/projects', body);
          closeModal();
          await refreshProjects();
          if (created && created.id) {
            OE.setProject(created.id); renderProjectSwitcher();
            if (created.research_task_id || created.task_id || created.research_status === 'running' || created.research_status === 'pending') {
              toast('Research started — watch the project overview', 'success');
            } else { toast('Project created', 'success'); }
            location.hash = '#/project/' + created.id;
            if (parseHash().name === 'project') route();
          } else {
            toast('Project created', 'success'); route();
          }
        }
      } catch (err) { document.getElementById('pf-error').innerHTML = errorPanel(err); }
    });
  });
}
function newProjectModal() { projectFormModal(null); }
ROUTES.projects = async function () {
  setTitle('Projects');
  view().innerHTML = pageHead('Projects', 'Pick a project or start a new one.', '<button class="btn btn-primary" id="new-project">New Project</button>') + skeletonCards(3);
  let projects;
  try { projects = asArray(await apiGet('/api/projects'), ['projects', 'items']); OE.projects = projects; }
  catch (e) { view().innerHTML = pageHead('Projects', '') + errorPanel(e, 'route()'); return; }
  view().innerHTML = pageHead('Projects', 'Pick a project or start a new one.', '<button class="btn btn-primary" id="new-project">New Project</button>') +
    (projects.length
      ? '<div class="grid grid-3">' + projects.map(function (p) {
          return '<a class="card" href="#/project/' + esc(p.id) + '" style="color:inherit;display:block" data-open-project="' + esc(p.id) + '">' +
            '<div style="font-size:16px;font-weight:700;color:var(--text)">' + esc(p.name) + '</div>' +
            '<div class="muted small mono">' + esc(p.domain || p.website_url || '') + '</div>' +
            '<div class="small" style="margin-top:8px">' + statusPill(p.status || 'active') +
            ' <span class="muted">' + (p.segments_count !== undefined ? fmtNum(p.segments_count) + ' segments · ' : '') + (p.leads_count !== undefined ? fmtNum(p.leads_count) + ' leads · ' : '') + 'updated ' + fmtDate(p.updated_at) + '</span></div>' +
            (p.description ? '<p class="small muted" style="margin-bottom:0">' + esc(String(p.description).slice(0, 160)) + '</p>' : '') + '</a>';
        }).join('') + '</div>'
      : emptyState('No projects yet', 'Create your first project from your website URL — OpenExplee reads the site and drafts your company profile.', '<button class="btn btn-primary" id="new-project-empty">New Project</button>'));
  const wire = function (id) { const b = document.getElementById(id); if (b) b.addEventListener('click', newProjectModal); };
  wire('new-project'); wire('new-project-empty');
  view().querySelectorAll('[data-open-project]').forEach(function (a) {
    a.addEventListener('click', function () { OE.setProject(a.dataset.openProject); renderProjectSwitcher(); });
  });
};

/* ---------- Project detail + Goal ---------- */
/* Research-profile rendering helpers — the profile object shape is
   backend-generated, so every field is read defensively. */
function profItems(v) {
  const arr = parseJsonField(v, null);
  if (Array.isArray(arr)) return arr;
  if (typeof v === 'string' && v.trim()) return v.split('\n').map(function (s) { return s.trim(); }).filter(Boolean);
  if (v && typeof v === 'object') return [v];
  return [];
}
function profItemText(it) {
  if (it === null || it === undefined) return '';
  if (typeof it !== 'object') return String(it);
  return it.name || it.title || it.label || it.text || it.value || it.url || '';
}
function profValueHtml(v) {
  if (v === null || v === undefined || v === '') return '';
  if (typeof v === 'string') return '<div class="small">' + nl2br(v) + '</div>';
  if (Array.isArray(v)) {
    const items = v.map(profItemText).filter(Boolean);
    return items.length ? '<ul class="small" style="margin:4px 0 0;padding-left:18px">' + items.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' : '';
  }
  if (typeof v === 'object') {
    return Object.keys(v).map(function (k) {
      const val = v[k];
      const vs = Array.isArray(val) ? val.map(profItemText).filter(Boolean).join(', ') : (val && typeof val === 'object' ? profItemText(val) : String(val === null || val === undefined ? '' : val));
      return vs ? '<div class="small"><strong>' + esc(k.replace(/_/g, ' ')) + ':</strong> ' + esc(vs) + '</div>' : '';
    }).join('');
  }
  return '<div class="small">' + esc(String(v)) + '</div>';
}
function profileSection(title, innerHtml) {
  if (!innerHtml) return '';
  return '<div><div class="micro-label" style="margin-bottom:6px">' + esc(title) + '</div>' + innerHtml + '</div>';
}
function researchCardHtml(project) {
  const status = project.research_status || 'pending';
  const profile = project.research_profile && typeof project.research_profile === 'object' ? project.research_profile : null;
  let h = '<div class="card section" id="research-card"><div class="section-head"><h3>Business research</h3><div class="spacer"></div>' + statusPill(status) + '</div>' +
    '<p class="small muted">OpenExplee crawls the project website and searches the web to build a business profile — the agents use it for segment drafts and outreach.</p>';
  if (status === 'failed' && project.research_error) h += '<div class="error-panel" style="margin-bottom:12px"><div><div class="ep-title">Research failed</div><div class="small">' + esc(project.research_error) + '</div></div></div>';
  if (project.researched_at) h += '<p class="small muted">Last researched: ' + fmtDate(project.researched_at) + '</p>';
  if (status === 'running' || status === 'pending') h += '<p class="small muted">Research is ' + (status === 'running' ? 'running' : 'queued') + ' — this page refreshes itself when it finishes.</p>';
  h += '<div class="row-actions" style="margin-bottom:4px"><button class="btn btn-primary btn-sm" id="research-run">' + (profile || status === 'done' || status === 'failed' ? 'Re-research' : 'Research now') + '</button></div>';
  if (profile) {
    const services = profItems(profile.services);
    const products = profItems(profile.products);
    const points = profItems(profile.selling_points || profile.strengths || profile.key_selling_points);
    const competitors = profItems(profile.competitors);
    const goal = profile.suggested_goal || profile.goal || null;
    let goalHtml = '';
    if (goal) {
      if (typeof goal === 'object') {
        const gtext = goal.text || goal.goal_text || goal.description || '';
        const gtype = goal.type || goal.goal_type || '';
        goalHtml = (gtext ? '<div class="small">' + esc(gtext) + '</div>' : '') + (gtype ? '<div style="margin-top:4px">' + statusPill(gtype) + '</div>' : '');
      } else goalHtml = '<div class="small">' + esc(String(goal)) + '</div>';
    }
    const competitorsHtml = competitors.length ? '<ul class="small" style="margin:4px 0 0;padding-left:18px">' + competitors.map(function (c) {
      const name = profItemText(c);
      const url = c && typeof c === 'object' ? (c.url || c.website || '') : '';
      return '<li>' + (url ? '<a href="' + escAttr(url) + '" target="_blank" rel="noopener">' + esc(name || url) + '</a>' : esc(name)) + '</li>';
    }).join('') + '</ul>' : '';
    const productsHtml = products.length ? '<ul class="small" style="margin:4px 0 0;padding-left:18px">' + products.map(function (p) {
      const name = profItemText(p);
      const desc = p && typeof p === 'object' ? (p.description || p.detail || '') : '';
      return '<li><strong>' + esc(name) + '</strong>' + (desc ? ' — ' + esc(desc) : '') + '</li>';
    }).join('') + '</ul>' : '';
    const sections =
      profileSection('Summary', profile.summary || profile.overview ? '<div class="small">' + nl2br(profile.summary || profile.overview) + '</div>' : '') +
      profileSection('Services', services.length ? '<div class="row-actions">' + services.map(function (s) { return '<span class="chip">' + esc(profItemText(s)) + '</span>'; }).join('') + '</div>' : '') +
      profileSection('Products', productsHtml) +
      profileSection('Target customers (ICP)', profValueHtml(profile.icp || profile.target_customers || profile.target_audience || profile.ideal_customer_profile)) +
      profileSection('Selling points', points.length ? '<ul class="small" style="margin:4px 0 0;padding-left:18px">' + points.map(function (t) { return '<li>' + esc(profItemText(t)) + '</li>'; }).join('') + '</ul>' : '') +
      profileSection('Competitors', competitorsHtml) +
      profileSection('Suggested goal', goalHtml);
    if (sections) h += '<div class="grid grid-2" style="margin-top:12px;gap:20px">' + sections + '</div>';
  }
  const sources = profItems(project.research_sources);
  if (sources.length) {
    h += '<div style="margin-top:14px"><div class="micro-label" style="margin-bottom:6px">Sources</div>' + sources.map(function (s) {
      if (typeof s !== 'object') {
        const t = String(s);
        return /^https?:\/\//i.test(t) ? '<div class="small"><a href="' + escAttr(t) + '" target="_blank" rel="noopener">' + esc(t) + '</a></div>' : '<div class="small">' + esc(t) + '</div>';
      }
      const url = s.url || s.link || s.href || '';
      const label = s.title || s.name || url || (s.query ? 'Search: ' + s.query : '') || s.type || 'Source';
      return '<div class="small">' + (s.type ? statusPill(s.type) + ' ' : '') + (url ? '<a href="' + escAttr(url) + '" target="_blank" rel="noopener">' + esc(label) + '</a>' : esc(label)) + '</div>';
    }).join('') + '</div>';
  }
  h += '<p class="small muted" style="margin:14px 0 0">Note: the suggested segment draft from this research appears under <a href="#/segments">Segments</a> to approve or edit.</p></div>';
  return h;
}

/* ---------- V3 shared helpers: research bind, hunt, smart Q&A / onboarding ---------- */
function bindResearchBtn(id) {
  const researchBtn = document.getElementById('research-run');
  if (!researchBtn || researchBtn.dataset.bound) return researchBtn;
  researchBtn.dataset.bound = '1';
  researchBtn.addEventListener('click', async function () {
    await withBusy(researchBtn, async function () {
      try {
        await apiPost('/api/projects/' + encodeURIComponent(id) + '/research', {});
        toast('Research started — watch this page, it refreshes when done', 'success');
        route();
        pollResearch(id);
      } catch (err) { toast('Research failed to start: ' + err.message, 'error'); }
    });
  });
  return researchBtn;
}

function huntEngineLabel(v) {
  const map = { jobspy: 'JobSpy', google: 'Google', linkedin: 'LinkedIn', indeed: 'Indeed', serp: 'Serp', exa: 'Exa', tavily: 'Tavily', brave: 'Brave' };
  const k = String(v || '').toLowerCase();
  return map[k] || (v ? String(v).charAt(0).toUpperCase() + String(v).slice(1) : 'Engine');
}
function huntPanelHtml(segId, enginesOptions) {
  const opts = Array.isArray(enginesOptions) ? enginesOptions : [];
  const chips = opts.length ? opts.map(function (o) {
    const sel = !!o.selected;
    return '<button type="button" class="btn ' + (sel ? 'btn-primary' : 'btn-secondary') + ' btn-sm" data-hunt-engine="' + escAttr(o.value) + '" aria-pressed="' + sel + '">' + esc(o.label || o.value) + '</button>';
  }).join('') : '<span class="small muted">All available engines will run.</span>';
  const segSelect = segId ? '' : '<div class="field" style="margin-bottom:10px"><label>Segment</label><select class="input hunt-seg-select"><option value="">Select a segment</option></select></div>';
  return '<div class="card section hunt-panel" data-hunt-panel="' + escAttr(segId || '') + '"><div class="section-head"><h3>Find Leads Automatically</h3></div>' +
    '<p class="small muted">Run the hunt engines for a segment — progress and verified counts appear here as they land.</p>' +
    segSelect +
    '<div class="row-actions" data-hunt-engines style="margin-bottom:10px">' + chips + '</div>' +
    '<button type="button" class="btn btn-primary" data-hunt-run>Find Leads Now</button>' +
    '<div data-hunt-progress hidden style="margin-top:12px"><div class="row-actions"></div></div>' +
    '<div data-hunt-result style="margin-top:12px"></div></div>';
}
function wireHunt(panelEl, getSegmentId) {
  if (!panelEl) return;
  panelEl.querySelectorAll('[data-hunt-engine]').forEach(function (b) {
    b.addEventListener('click', function () {
      const on = b.getAttribute('aria-pressed') !== 'true';
      b.setAttribute('aria-pressed', String(on));
      b.className = 'btn ' + (on ? 'btn-primary' : 'btn-secondary') + ' btn-sm';
    });
  });
  const run = async function () {
    const segId = typeof getSegmentId === 'function' ? getSegmentId() : panelEl.dataset.huntPanel;
    const resultEl = panelEl.querySelector('[data-hunt-result]');
    const progressEl = panelEl.querySelector('[data-hunt-progress]');
    const chipsRow = progressEl ? progressEl.querySelector('.row-actions') : null;
    if (!segId) { if (resultEl) resultEl.innerHTML = '<div class="inline-notice"><span class="pill warning">No segment</span><div style="flex:1">Select a segment first.</div></div>'; return; }
    const selected = Array.from(panelEl.querySelectorAll('[data-hunt-engine][aria-pressed="true"]')).map(function (b) { return b.dataset.huntEngine; });
    const btn = panelEl.querySelector('[data-hunt-run]');
    await withBusy(btn, async function () {
      try {
        if (progressEl) progressEl.hidden = false;
        if (chipsRow) chipsRow.innerHTML = '';
        if (resultEl) resultEl.innerHTML = '<p class="small muted">Hunt queued…</p>';
        const res = await apiPost('/api/segments/' + encodeURIComponent(segId) + '/hunt', { engines: selected });
        const taskId = res && res.task_id;
        if (!taskId) { if (resultEl) resultEl.innerHTML = '<p class="small muted">' + esc((res && res.message) || 'Hunt started.') + '</p>'; return; }
        const counts = {};
        const renderProgress = function () {
          if (chipsRow) chipsRow.innerHTML = Object.keys(counts).map(function (k) { return '<span class="chip">' + esc(k) + ': ' + esc(counts[k]) + '</span>'; }).join('');
        };
        let task = null;
        for (let i = 0; i < 90; i++) {
          await new Promise(function (r) { setTimeout(r, 2000); });
          let tr = null;
          try { tr = await apiGet('/api/tasks/' + encodeURIComponent(taskId)); } catch (e) { continue; }
          task = (tr && tr.task) || tr;
          let logs = task && Array.isArray(task.logs) ? task.logs : [];
          if (!logs.length) { try { const lr = await apiGet('/api/tasks/' + encodeURIComponent(taskId) + '/logs'); logs = asArray(lr, ['logs', 'items']); } catch (e) { /* logs optional */ } }
          logs.forEach(function (l) {
            const msg = typeof l === 'string' ? l : (l && l.message) || '';
            if (msg.indexOf('PROGRESS ') === 0) {
              try {
                const ev = JSON.parse(msg.slice(9));
                if (ev.engine === '_pipeline') counts[ev.stage === 'verify' ? 'Verified emails' : huntEngineLabel(ev.stage || 'Pipeline')] = ev.count;
                else if (ev.engine) counts[huntEngineLabel(ev.engine)] = ev.count;
              } catch (e) { /* ignore malformed progress line */ }
            }
          });
          renderProgress();
          const st = String((task && task.status) || '');
          if (['done', 'completed', 'success', 'succeeded'].indexOf(st) >= 0) break;
          if (['failed', 'error', 'cancelled'].indexOf(st) >= 0) {
            if (resultEl) resultEl.innerHTML = errorPanel(new Error('Hunt task ' + st + (task && task.error ? ': ' + task.error : '')));
            return;
          }
          task = null;
        }
        const result = task ? parseJsonField(task.result, task.result) : null;
        if (!result || typeof result !== 'object') { if (resultEl) resultEl.innerHTML = '<p class="small muted">Hunt finished — open Leads to see the results.</p>'; return; }
        const sources = Array.isArray(result.sources) ? result.sources : [];
        const sourceChips = sources.map(function (src) { return '<span class="chip">' + esc(huntEngineLabel(src.engine)) + ': ' + esc(src.count !== undefined ? src.count : (src.status || '')) + '</span>'; }).join('');
        const msgHtml = result.message ? '<div class="small" style="margin-top:8px">' + esc(result.message) + '</div>' : '';
        if (resultEl) {
          if (result.inserted === 0) resultEl.innerHTML = '<div class="inline-notice"><span class="pill warning">No new leads</span><div style="flex:1">' + (sourceChips ? '<div class="row-actions">' + sourceChips + '</div>' : '') + msgHtml + '</div></div>';
          else resultEl.innerHTML = (sourceChips ? '<div class="row-actions">' + sourceChips + '</div>' : '') + msgHtml + '<p class="small muted" style="margin-top:8px">' + esc(result.inserted !== undefined ? result.inserted + ' lead(s) added' : '') + (result.verified_emails !== undefined ? ' · ' + result.verified_emails + ' verified email(s)' : '') + (result.total_leads !== undefined ? ' · ' + result.total_leads + ' total' : '') + '</p>';
        }
        toast(result.message || 'Hunt complete', 'success');
      } catch (e) { if (resultEl) resultEl.innerHTML = errorPanel(e); }
    });
  };
  const runBtn = panelEl.querySelector('[data-hunt-run]');
  if (runBtn) runBtn.addEventListener('click', run);
  panelEl._runHunt = run;
  return run;
}

const _onboardingOpened = {};
const _smartQaCtx = {};
function sqAnswerRaw(answers, id) {
  if (!answers) return '';
  const v = answers[id];
  if (v === null || v === undefined) return '';
  if (typeof v === 'object') return v.value || v.answer || v.custom || '';
  return v;
}
async function saveSmartQaAnswers(projectId, answers, ctx) {
  ctx = ctx || _smartQaCtx[projectId] || {};
  const learned = ctx.learned || {};
  if (answers.goal) {
    await apiPut('/api/projects/' + encodeURIComponent(projectId) + '/goal', { goal_type: answers.goal, link: answers.link || '', goal_text: '', surface: '' });
  }
  if (answers.target) {
    let segs = ctx.segments || null;
    if (!segs) { try { segs = asArray(await apiGet('/api/segments' + qs({ project_id: projectId })), ['segments', 'items']); } catch (e) { segs = []; } }
    const exists = (segs || []).some(function (sg) { return String(sg.name || '').toLowerCase() === String(answers.target).toLowerCase(); });
    if (!exists) {
      await apiPost('/api/projects/' + encodeURIComponent(projectId) + '/segments', { name: String(answers.target).slice(0, 80), pain: '', use_case: String(learned.summary || '').slice(0, 300), keywords: [], status: 'draft' });
    }
  }
  await apiPost('/api/projects/' + encodeURIComponent(projectId) + '/onboarding', { status: 'completed', answers: answers });
}
function smartQaQuestions(sq) { return sq && Array.isArray(sq.questions) ? sq.questions : []; }
function sqNormOpt(o) { return typeof o === 'string' ? { value: o, label: o } : (o || {}); }
function smartQaEnginesOptions(sq, answers) {
  const q = smartQaQuestions(sq).find(function (x) { return x.id === 'engines'; });
  let opts = q && Array.isArray(q.options) ? q.options.map(sqNormOpt) : [];
  const chosen = answers && Array.isArray(answers.engines) ? answers.engines.map(String) : null;
  if (chosen) opts = opts.map(function (o) { return Object.assign({}, o, { selected: chosen.indexOf(String(o.value)) >= 0 }); });
  return opts;
}
async function loadSmartQa(id, ctx) {
  ctx = ctx || {};
  let sq = null;
  try { sq = await apiGet('/api/projects/' + encodeURIComponent(id) + '/smart-qa'); } catch (e) { return null; }
  const learned = (sq && sq.learned) || {};
  const prevCtx = _smartQaCtx[id] || {};
  _smartQaCtx[id] = { segments: ctx.segments || prevCtx.segments || [], learned: learned, goal: ctx.goal !== undefined && ctx.goal !== null ? ctx.goal : (prevCtx.goal || null), project: ctx.project || prevCtx.project || null };
  const slot = document.getElementById('smartqa-slot');
  if (slot) {
    const answers = (sq.onboarding && sq.onboarding.answers) || {};
    const questions = smartQaQuestions(sq);
    const qHtml = questions.map(function (q) {
      const opts = Array.isArray(q.options) ? q.options.map(sqNormOpt) : [];
      const preVal = sqAnswerRaw(answers, q.id);
      const preEngines = q.id === 'engines' && Array.isArray(answers.engines) ? answers.engines.map(String) : [];
      const chips = opts.map(function (o) {
        const sel = q.multi ? preEngines.indexOf(String(o.value)) >= 0 || !!o.selected && !answers.engines : String(preVal) === String(o.value);
        return '<button type="button" class="btn ' + (sel ? 'btn-primary' : 'btn-secondary') + ' btn-sm" data-sq-q="' + escAttr(q.id) + '" data-sq-val="' + escAttr(o.value) + '" data-sq-multi="' + (q.multi ? '1' : '') + '" aria-pressed="' + !!sel + '">' + esc(o.label || o.value) + '</button>' + (o.reason ? '<span class="small muted">' + esc(o.reason) + '</span>' : '');
      }).join('');
      let extra = '';
      if (q.allow_custom) extra += '<input class="input" data-sq-custom="' + escAttr(q.id) + '" placeholder="Or type your own…" value="' + escAttr(q.id === 'target' && preVal && !opts.some(function (o) { return String(o.value) === String(preVal); }) ? preVal : '') + '" style="margin-top:8px">';
      if (q.link_input) extra += '<input class="input" data-sq-link placeholder="Link (booking / signup page)" value="' + escAttr(answers.link || '') + '" style="margin-top:8px">';
      return '<div style="margin-top:14px"><div class="micro-label" style="margin-bottom:6px">' + esc(q.title || q.id) + '</div><div class="row-actions">' + chips + '</div>' + extra + '</div>';
    }).join('');
    const icpText = learned.icp ? (typeof learned.icp === 'string' ? learned.icp : profItemText(learned.icp)) : '';
    slot.innerHTML = '<div class="card section" id="smartqa-card"><div class="section-head"><h3>What the AI learned</h3></div>' +
      (learned.summary ? '<p class="small">' + esc(learned.summary) + '</p>' : '<p class="small muted">No research summary yet — run research in Step 1.</p>') +
      (Array.isArray(learned.services) && learned.services.length ? '<div class="row-actions" style="margin-top:8px">' + learned.services.map(function (sv) { return '<span class="chip">' + esc(profItemText(sv)) + '</span>'; }).join('') + '</div>' : '') +
      (icpText ? '<p class="small muted" style="margin-top:8px">ICP: ' + esc(icpText) + '</p>' : '') +
      qHtml +
      '<div id="smartqa-error"></div><div class="row-actions" style="margin-top:14px"><button type="button" class="btn btn-primary" id="sq-save">Save answers</button></div></div>';
    slot.querySelectorAll('[data-sq-q]').forEach(function (b) {
      b.addEventListener('click', function () {
        if (b.dataset.sqMulti) {
          const on = b.getAttribute('aria-pressed') !== 'true';
          b.setAttribute('aria-pressed', String(on)); b.className = 'btn ' + (on ? 'btn-primary' : 'btn-secondary') + ' btn-sm';
        } else {
          slot.querySelectorAll('[data-sq-q="' + b.dataset.sqQ + '"]').forEach(function (x) { x.setAttribute('aria-pressed', 'false'); x.className = 'btn btn-secondary btn-sm'; });
          b.setAttribute('aria-pressed', 'true'); b.className = 'btn btn-primary btn-sm';
        }
      });
    });
    const saveBtn = document.getElementById('sq-save');
    if (saveBtn) saveBtn.addEventListener('click', async function () {
      await withBusy(saveBtn, async function () {
        try {
          const pick = function (qid) { const el = slot.querySelector('[data-sq-q="' + qid + '"][aria-pressed="true"]'); return el ? el.dataset.sqVal : ''; };
          const custom = slot.querySelector('[data-sq-custom="target"]');
          const linkEl = slot.querySelector('[data-sq-link]');
          const answers2 = {
            target: (custom && custom.value.trim()) || pick('target'),
            goal: pick('goal'),
            link: linkEl ? linkEl.value.trim() : '',
            engines: Array.from(slot.querySelectorAll('[data-sq-q="engines"][aria-pressed="true"]')).map(function (x) { return x.dataset.sqVal; }),
          };
          await saveSmartQaAnswers(id, answers2);
          toast('Answers saved', 'success'); route();
        } catch (err) { const eEl = document.getElementById('smartqa-error'); if (eEl) eEl.innerHTML = errorPanel(err); }
      });
    });
  }
  return sq;
}
function maybeOpenOnboarding(project, smartQa, opts) {
  if (!project || !smartQa) return false;
  const pid = String(project.id);
  if (project.onboarding_status) return false;
  const ctx = _smartQaCtx[pid] || {};
  const hasGoal = opts && opts.hasGoal !== undefined ? opts.hasGoal : !!ctx.goal;
  if (hasGoal) return false;
  if (_onboardingOpened[pid]) return false;
  const questions = smartQaQuestions(smartQa);
  if (!questions.length) return false;
  _onboardingOpened[pid] = true;
  const answers0 = (smartQa.onboarding && smartQa.onboarding.answers) || {};
  const state = { step: 0, target: sqAnswerRaw(answers0, 'target') || '', goal: sqAnswerRaw(answers0, 'goal') || '', link: answers0.link || '', engines: Array.isArray(answers0.engines) ? answers0.engines.map(String) : smartQaEnginesOptions(smartQa, null).filter(function (o) { return o.selected; }).map(function (o) { return String(o.value); }) };
  const totalSteps = questions.length + 1;
  let m = null;
  const render = function () {
    const isReview = state.step >= questions.length;
    const label = isReview ? 'Review' : 'Question ' + (state.step + 1) + ' of ' + questions.length;
    let body = '';
    if (isReview) {
      body = '<div class="small"><div style="margin-bottom:8px"><strong>Target:</strong> ' + esc(state.target || '—') + '</div><div style="margin-bottom:8px"><strong>Goal:</strong> ' + esc(state.goal || '—') + (state.link ? ' · ' + esc(state.link) : '') + '</div><div><strong>Engines:</strong> ' + esc(state.engines.join(', ') || '—') + '</div></div>';
    } else {
      const q = questions[state.step];
      const cur = q.id === 'target' ? state.target : (q.id === 'goal' ? state.goal : '');
      body = '<div class="micro-label" style="margin-bottom:8px">' + esc(q.title || q.id) + '</div>' +
        (Array.isArray(q.options) ? q.options.map(sqNormOpt).map(function (o) {
          const sel = q.multi ? state.engines.indexOf(String(o.value)) >= 0 : String(cur) === String(o.value);
          return '<div style="margin-bottom:8px"><button type="button" class="btn ' + (sel ? 'btn-primary' : 'btn-secondary') + '" style="width:100%;text-align:left" data-wiz-opt="' + escAttr(o.value) + '">' + esc(o.label || o.value) + '</button>' + (o.reason ? '<div class="small muted">' + esc(o.reason) + '</div>' : '') + '</div>';
        }).join('') : '') +
        (q.allow_custom ? '<input class="input" id="wiz-custom" placeholder="Or type your own…" value="' + escAttr(q.id === 'target' && cur && !(q.options || []).map(sqNormOpt).some(function (o) { return String(o.value) === String(cur); }) ? cur : '') + '">' : '') +
        (q.link_input ? '<input class="input" id="wiz-link" placeholder="Link (booking / signup page)" value="' + escAttr(state.link) + '" style="margin-top:8px">' : '') +
        '<div id="wiz-error"></div>';
    }
    const html = '<div class="modal-head"><h3>Set up ' + esc(project.name || 'project') + '</h3><div class="spacer"></div><span class="pill info">' + esc(isReview ? 'Review' : label) + '</span></div>' +
      '<p class="small muted">' + esc(isReview ? 'Review' : label) + (isReview ? ' — step ' + totalSteps + ' of ' + totalSteps : '') + '</p>' + body +
      '<div class="row-actions" style="margin-top:16px"><button type="button" class="btn btn-ghost" id="wiz-skip">Skip for now</button><div class="spacer"></div>' +
      '<button type="button" class="btn btn-secondary" id="wiz-back"' + (state.step === 0 ? ' disabled' : '') + '>Back</button>' +
      (isReview ? '<button type="button" class="btn btn-primary" id="wiz-confirm">Start finding leads</button>' : '<button type="button" class="btn btn-primary" id="wiz-next">Next</button>') + '</div>';
    if (!m) { m = openModal(html); } else { m.innerHTML = html; }
    m.querySelectorAll('[data-wiz-opt]').forEach(function (b) {
      b.addEventListener('click', function () {
        const q = questions[state.step]; const v = b.dataset.wizOpt;
        if (q.multi || q.id === 'engines') { const i = state.engines.indexOf(v); if (i >= 0) state.engines.splice(i, 1); else state.engines.push(v); }
        else if (q.id === 'goal') state.goal = v; else state.target = v;
        render();
      });
    });
    const skip = document.getElementById('wiz-skip');
    if (skip) skip.addEventListener('click', async function () {
      try { await apiPost('/api/projects/' + encodeURIComponent(pid) + '/onboarding', { status: 'skipped', answers: {} }); } catch (e) { /* server flag is best-effort on skip */ }
      closeModal();
    });
    const back = document.getElementById('wiz-back');
    if (back) back.addEventListener('click', function () { if (state.step > 0) { state.step--; render(); } });
    const next = document.getElementById('wiz-next');
    if (next) next.addEventListener('click', function () {
      const q = questions[state.step];
      const custom = document.getElementById('wiz-custom');
      if (custom && custom.value.trim() && q.id === 'target') state.target = custom.value.trim();
      const linkEl = document.getElementById('wiz-link');
      if (linkEl) state.link = linkEl.value.trim();
      let ok = true;
      if (q.id === 'target') ok = !!state.target;
      else if (q.id === 'goal') ok = !!state.goal;
      else if (q.id === 'engines' || q.multi) ok = state.engines.length >= 1;
      if (!ok) { const eEl = document.getElementById('wiz-error'); if (eEl) eEl.innerHTML = errorPanel(new Error('Pick an option or type your own answer first.')); return; }
      state.step++; render();
    });
    const confirm = document.getElementById('wiz-confirm');
    if (confirm) confirm.addEventListener('click', async function () {
      await withBusy(confirm, async function () {
        try {
          await saveSmartQaAnswers(pid, { target: state.target, goal: state.goal, link: state.link, engines: state.engines.slice() });
          closeModal();
          try { localStorage.setItem('oe_project_step_' + pid, '3'); } catch (e) { /* private mode */ }
          toast("You're set — hit Find Leads Now in Step 3", 'success');
          route();
        } catch (err) { toast('Setup failed: ' + err.message, 'error'); }
      });
    });
  };
  render();
  return true;
}

async function pollResearch(id) {
  let p = null;
  for (let i = 0; i < 45; i++) {
    await new Promise(function (r) { setTimeout(r, 3000); });
    if (parseHash().name !== 'project' || String(parseHash().param) !== String(id)) return;
    try { p = await apiGet('/api/projects/' + encodeURIComponent(id)); } catch (e) { return; }
    if (p && p.project) p = p.project;
    const st = p ? String(p.research_status || '') : '';
    if (st !== 'running' && st !== 'pending') break;
  }
  if (!(parseHash().name === 'project' && String(parseHash().param) === String(id))) return;
  if (!p) { route(); return; }
  const card = document.getElementById('research-card');
  if (!card) { route(); return; }
  card.outerHTML = researchCardHtml(p);
  const step1Btn = view().querySelector('[data-step="1"]');
  if (step1Btn) {
    const pills = step1Btn.querySelectorAll('.pill');
    const statusPillEl = pills[pills.length - 1];
    if (statusPillEl) {
      const done = String(p.research_status || '') === 'done';
      statusPillEl.textContent = done ? 'Done' : 'To do';
      statusPillEl.className = 'pill' + (done ? ' success' : '');
    }
    if (step1Btn.classList.contains('active')) {
      const stEl = document.getElementById('step-status');
      if (stEl) stEl.textContent = String(p.research_status || '') === 'done' ? 'Research done — profile updated from the latest crawl.' : 'Research finished with status: ' + (p.research_status || 'unknown');
    }
  }
  bindResearchBtn(id);
  try {
    const sq = await loadSmartQa(id);
    if (sq) maybeOpenOnboarding(p, sq);
  } catch (e) { /* onboarding is best-effort after research */ }
}

ROUTES.project = async function (id) {
  if (!id) { location.hash = '#/projects'; return; }
  OE.setProject(id); renderProjectSwitcher();
  setTitle('Project');
  view().innerHTML = skeletonRows(6);
  let project, docs = [], goal = null, goalErr = null;
  try { project = await apiGet('/api/projects/' + encodeURIComponent(id)); }
  catch (e) { view().innerHTML = pageHead('Project', '') + errorPanel(e, 'route()'); return; }
  if (project && project.project) project = project.project;
  docs = project.docs || project.documents || [];
  if (!docs.length) {
    try { docs = asArray(await apiGet('/api/projects/' + encodeURIComponent(id) + '/docs'), ['docs', 'items', 'documents']); } catch (e) { /* docs endpoint optional */ }
  }
  try { goal = await apiGet('/api/projects/' + encodeURIComponent(id) + '/goal'); if (goal && goal.goal) goal = goal.goal; }
  catch (e) { goalErr = e; goal = null; }
  /* V2-P1-7b: an empty/blank goal payload means NO goal is saved — it must
     never render as "Goal set". Only a payload with real goal data counts. */
  if (goal && !goal.goal_type && !goal.id && !goal.link && !goal.goal_text && !goal.surface) goal = null;
  /* Step data — everything below is reorganised EXISTING sections; the
     loads are the same endpoints the standalone pages already use. */
  let segments = [];
  try { segments = asArray(await apiGet('/api/segments' + qs({ project_id: id })), ['segments', 'items']); } catch (e) { /* step 2 degrades */ }
  let allSites = [];
  try { allSites = asArray(await apiGet('/api/websites'), ['websites', 'items']); } catch (e) { /* knowledge tab degrades */ }
  const hostOf = function (u) { try { return new URL(u).hostname.replace(/^www\./, ''); } catch (e) { return ''; } };
  const projHost = (project.domain || '').replace(/^www\./, '') || hostOf(project.website_url || '');
  const projSites = allSites.filter(function (w) {
    if (w.project_id !== undefined && w.project_id !== null && w.project_id !== '') return String(w.project_id) === String(id);
    const wh = (w.domain || '').replace(/^www\./, '') || hostOf(w.url || '');
    return !!(projHost && wh && (wh === projHost || wh.endsWith('.' + projHost) || projHost.endsWith('.' + wh)));
  });
  /* V2-P1-7d: never render the same site twice — dedupe by normalised URL. */
  const normSiteUrl = function (u) { return String(u || '').trim().toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').replace(/\/+$/, ''); };
  const seenSiteKeys = {};
  for (let si = projSites.length - 1; si >= 0; si--) {
    const sk = normSiteUrl(projSites[si].url || projSites[si].domain || projSites[si].id);
    if (seenSiteKeys[sk]) projSites.splice(si, 1); else seenSiteKeys[sk] = 1;
  }
  /* Crawled pages, when the website detail response carries them. */
  for (const w of projSites) {
    if (!Array.isArray(w.pages) && !Array.isArray(w.crawled_pages)) {
      try {
        const d = await apiGet('/api/websites/' + encodeURIComponent(w.id));
        const det = (d && d.website) || d;
        if (det && (Array.isArray(det.pages) || Array.isArray(det.crawled_pages))) { w.pages = det.pages || det.crawled_pages; }
        if (det && det.extraction_warning !== undefined) w.extraction_warning = det.extraction_warning;
      } catch (e) { /* pages list is best-effort */ }
    }
  }
  let leadCount = 0;
  try {
    const an = await apiGet('/api/analytics' + qs({ project_id: id }));
    const funnel = (an && (an.funnel || an.stages)) || {};
    if (Array.isArray(funnel)) { const f = funnel.find(function (x) { return String(x.stage || x.name || '').toLowerCase() === 'leads'; }); leadCount = f ? Number(f.count || f.value || 0) : 0; }
    else leadCount = Number(funnel.leads || (an && an.leads) || 0);
  } catch (e) { /* step 3 count is best-effort */ }
  let sequences = [];
  try { sequences = asArray(await apiGet('/api/outreach/sequences' + projectQs()), ['sequences', 'items']); } catch (e) { /* step 4 degrades */ }
  const boundAccounts = Array.isArray(project.email_accounts) ? project.email_accounts : [];
  /* Canonical backend GOAL_TYPES (app/gtm/goal.py): call/writing/signup/
     meeting/link — the frontend must send these values, never UI aliases. */
  const goalTypes = [
    { v: 'call', label: 'Book a call' }, { v: 'writing', label: 'Get replies' }, { v: 'signup', label: 'Get signups' },
    { v: 'meeting', label: 'Book a meeting' }, { v: 'link', label: 'Send to a link' },
  ];
  /* ---- 4-step stepper state (from data already loaded) ---- */
  /* V2-P1-7a: Step 1 is Done ONLY when research finished AND pages/docs are
     actually indexed — a linked website URL alone is not completion. */
  const researchStatus = String(project.research_status || '');
  const researchRunning = researchStatus === 'running' || researchStatus === 'pending';
  const pagesIndexed = projSites.reduce(function (n, w) {
    if (w.pages_count !== undefined && w.pages_count !== null) return n + (Number(w.pages_count) || 0);
    const ps = Array.isArray(w.pages) ? w.pages : (Array.isArray(w.crawled_pages) ? w.crawled_pages : []);
    return n + ps.length;
  }, 0) + docs.length;
  const stepDone = {
    1: researchStatus === 'done' && pagesIndexed > 0,
    2: !!(goal && segments.length),
    3: leadCount > 0,
    4: boundAccounts.length > 0,
  };
  const stepBusy = { 1: researchRunning && !stepDone[1] };
  const stepStatus = {
    1: stepDone[1] ? projSites.length + ' website(s) linked to this project · ' + pagesIndexed + ' page(s)/doc(s) indexed' : (researchRunning ? 'Research is ' + (researchStatus === 'running' ? 'running' : 'queued') + ' — indexing the website; this step completes when pages are indexed.' : 'Add the project website under Knowledge & Pages so agents can learn the business.'),
    2: (goal ? 'Goal set (' + (goal.goal_type || 'custom') + ')' : 'Goal not set yet') + ' · ' + segments.length + ' segment(s) for this project',
    3: leadCount > 0 ? fmtNum(leadCount) + ' lead(s) found for this project' : 'No leads yet — run a search from a segment (Step 2), then find emails here.',
    4: boundAccounts.length ? 'Sending as ' + (boundAccounts[0].email_address || boundAccounts[0].label || 'bound account') : 'No dedicated email account bound — your default account is used.',
  };
  const stepNames = { 1: 'Business & Website', 2: 'Goal & Audience', 3: 'Leads & Emails', 4: 'Outreach & Mailbox' };
  /* V2-P1-7c: the active step survives re-renders (pollResearch calls
     route() on completion) — persisted per project in localStorage. */
  const stepStorageKey = 'oe_project_step_' + id;
  let activeStep = 1;
  try { activeStep = Number(localStorage.getItem(stepStorageKey)) || 1; } catch (e) { /* private mode */ }
  if (activeStep < 1 || activeStep > 4) activeStep = 1;
  const stepperHtml = '<div class="card section" id="project-stepper"><div class="stepper" role="tablist" aria-label="Project setup steps">' +
    [1, 2, 3, 4].map(function (n) {
      const pillCls = stepDone[n] ? 'success' : (stepBusy[n] ? 'info' : '');
      const pillTxt = stepDone[n] ? 'Done' : (stepBusy[n] ? 'In progress' : 'To do');
      return '<button type="button" class="step-btn' + (n === activeStep ? ' active' : '') + '" data-step="' + n + '" role="tab" aria-selected="' + (n === activeStep) + '">' +
        '<span class="pill info">Step ' + n + '</span><span class="step-name">' + stepNames[n] + '</span>' +
        '<span class="pill ' + pillCls + '">' + pillTxt + '</span></button>';
    }).join('') + '</div><p class="small muted" id="step-status" style="margin:10px 0 0">' + esc(stepStatus[activeStep]) + '</p></div>';

  /* ---- Step 1 panel: profile + research + Knowledge & Pages ---- */
  const siteCardHtml = function (w) {
    const pages = Array.isArray(w.pages) ? w.pages : (Array.isArray(w.crawled_pages) ? w.crawled_pages : []);
    return '<div class="card" style="margin-bottom:12px" data-site-card="' + esc(w.id) + '">' +
      '<div class="section-head"><div style="min-width:0"><strong>' + esc(w.domain || w.url || 'Website') + '</strong>' +
      '<div class="small mono muted url-wrap">' + esc(w.url || '') + '</div>' + (w.error ? '<div class="small" style="color:var(--danger)">' + esc(w.error) + '</div>' : '') + '</div>' +
      '<div class="spacer"></div>' + statusPill(w.status) +
      '<button class="btn btn-secondary btn-sm" data-reindex2="' + esc(w.id) + '">Re-index</button></div>' +
      '<div class="small muted">Pages: ' + fmtNum(w.pages_count !== undefined && w.pages_count !== null ? w.pages_count : pages.length) + ' · Last indexed: ' + fmtDate(w.last_indexed_at) + '</div>' +
      (w.extraction_warning ? '<div class="inline-notice" style="margin-top:10px"><span class="pill warning">Extraction warning</span><div style="flex:1">' + esc(w.extraction_warning) + '</div></div>' : '') +
      '<div data-site-progress="' + esc(w.id) + '"></div>' +
      (pages.length ? '<details class="disclosure" style="margin-top:10px"><summary>Crawled pages (' + pages.length + ')</summary><div class="disc-body">' +
        pages.map(function (pg) {
          const pu = typeof pg === 'string' ? pg : (pg.url || pg.link || '');
          const pt = typeof pg === 'string' ? '' : (pg.title || '');
          return '<div class="list-row"><span style="flex:1;min-width:0">' + (pt ? esc(pt) + ' ' : '') + '<span class="mono small muted">' + esc(pu) + '</span></span></div>';
        }).join('') + '</div></details>' : '') +
      '</div>';
  };
  const knowledgeHtml = '<div class="card" style="margin-top:16px" id="knowledge-card"><div class="section-head"><h3>Knowledge &amp; Pages</h3><div class="spacer"></div>' +
    '<span class="small muted">Websites this project learns from</span></div>' +
    '<form id="web-add-form"><div class="row-actions" style="align-items:flex-end">' +
    '<div class="field" style="flex:1;margin:0"><label for="web-add-url">Website URL</label><input class="input" id="web-add-url" type="url" placeholder="https://example.com" value="' + escAttr(project.website_url || '') + '">' +
    '<div class="helper">Indexing runs in the background — progress shows on the site card.</div></div>' +
    '<button class="btn btn-primary" type="submit">Add &amp; index</button></div><div id="web-add-result" style="margin-top:10px"></div></form>' +
    '<div style="margin-top:14px">' +
    (projSites.length ? projSites.map(siteCardHtml).join('') : emptyState('No websites for this project yet', 'Add the project website above — indexing drafts the profile docs your agents write from.', '')) +
    '</div>' +
    /* V2-P1-7e: manual-description fallback — the remedy when extraction
       warns (SPA/JS sites): saves into the project via the same PUT the
       Edit project modal uses. */
    '<form id="manual-desc-form" style="margin-top:16px;border-top:1px solid var(--border);padding-top:14px">' +
    '<div class="field" style="margin:0"><label for="manual-desc">Add a short description manually</label>' +
    '<textarea class="input" id="manual-desc" rows="3" placeholder="What does this business do, who is it for, and what does it sell?">' + esc(project.description || '') + '</textarea>' +
    '<div class="helper">Saved as the project description — the business memory agents read. Use this when the website text could not be extracted automatically.</div></div>' +
    '<div id="manual-desc-result" style="margin-top:8px"></div>' +
    '<button class="btn btn-secondary" type="submit" style="margin-top:8px">Save description</button></form></div>';
  const panel1 = '<div class="step-panel" id="panel-step1"' + (activeStep === 1 ? '' : ' hidden') + '>' +
    '<div class="split-2fr1fr section"><div><div class="card"><h3 style="margin-bottom:8px">Profile docs</h3>' +
    (docs.length ? docs.map(function (d) {
      return '<details class="disclosure" style="margin-bottom:8px"><summary>' + esc(d.title || 'Untitled doc') + '</summary><div class="disc-body"><div class="small">' + nl2br(d.content || '') + '</div>' + (d.source_url ? '<div class="small muted">Source: <span class="mono">' + esc(d.source_url) + '</span></div>' : '') + '</div></details>';
    }).join('') : '<p class="muted small">No profile docs returned for this project yet. Index the site under Knowledge &amp; Pages below and let research draft them.</p>') +
    '</div><div style="margin-top:16px">' + researchCardHtml(project) + '</div></div>' +
    '<aside class="card"><h3 style="margin-bottom:8px">Company profile</h3>' +
    '<dl class="kv"><dt>Domain</dt><dd class="mono url-wrap">' + esc(project.domain || '—') + '</dd><dt>Website</dt><dd class="mono url-wrap">' + esc(project.website_url || '—') + '</dd><dt>Status</dt><dd>' + statusPill(project.status || 'active') + '</dd><dt>Created</dt><dd>' + fmtDate(project.created_at) + '</dd></dl>' +
    (project.description ? '<p class="small" style="margin-top:12px">' + esc(project.description) + '</p>' : '') +
    '</aside></div>' + knowledgeHtml + '</div>';

  /* ---- Step 2 panel: goal editor + segment builder entry points ---- */
  const panel2 = '<div class="step-panel" id="panel-step2"' + (activeStep === 2 ? '' : ' hidden') + '>' +
    '<div id="smartqa-slot"></div>' +
    '<div class="card section" id="goal-card" style="max-width:720px"><h3 style="margin-bottom:4px">Goal</h3>' +
    '<p class="small muted">Set the ONE conversion goal for this project. Outreach pulls its link from here.</p>' +
    (goalErr ? errorPanel(goalErr) :
      '<form id="goal-form"><div class="field"><label>Goal type *</label><div class="row-actions" id="goal-types">' +
      goalTypes.map(function (t) {
        const sel = goal && goal.goal_type === t.v;
        return '<button type="button" class="btn ' + (sel ? 'btn-primary' : 'btn-secondary') + '" data-gt="' + t.v + '" aria-pressed="' + !!sel + '">' + t.label + '</button>';
      }).join('') + '</div></div>' +
      fieldHtml('goal-link', 'Where should leads land?', '<input class="input" id="goal-link" type="url" placeholder="https://cal.com/you/intro" value="' + escAttr((goal && goal.link) || '') + '">', 'Example: your booking page, signup page or reply-to thread.') +
      fieldHtml('goal-text', 'Anything else?', '<textarea class="input" id="goal-text" rows="3" placeholder="Tone, offer, who to exclude — the agent reads this.">' + esc((goal && goal.goal_text) || '') + '</textarea>') +
      fieldHtml('goal-surface', 'Surface (optional)', '<input class="input" id="goal-surface" value="' + escAttr((goal && goal.surface) || '') + '" placeholder="e.g. email, linkedin">') +
      '<div id="goal-error"></div><button class="btn btn-primary" type="submit">Save goal</button></form>') +
    '</div>' +
    '<div class="card section"><div class="section-head"><h3>Segment builder</h3><div class="spacer"></div>' +
    '<a class="btn btn-secondary btn-sm" href="#/segments">Open Segments</a><a class="btn btn-primary btn-sm" href="#/chat">Draft a segment in Agent Chat</a></div>' +
    (segments.length ? segments.map(function (sg) {
      return '<div class="list-row"><div style="flex:1"><strong>' + esc(sg.name) + '</strong>' + (sg.pain ? '<div class="small muted">' + esc(String(sg.pain).slice(0, 90)) + '</div>' : '') + '</div>' + statusPill(sg.status) +
        '<a class="btn btn-secondary btn-sm" href="#/segment/' + esc(sg.id) + '">Open &amp; Find Leads</a></div>';
    }).join('') : '<p class="small muted">No segments for this project yet. Draft one in Agent Chat and approve it — it will appear here, ready to run a lead search.</p>') +
    '</div></div>';

  /* ---- Step 3 panel: project leads + Find Emails + CSV export ---- */
  const panel3 = '<div class="step-panel" id="panel-step3"' + (activeStep === 3 ? '' : ' hidden') + '>' +
    '<div id="hunt-slot-3"></div>' +
    '<div class="card section"><div class="section-head"><h3>Project leads</h3><div class="spacer"></div>' +
    '<a class="btn btn-secondary btn-sm" href="/api/leads/export.csv' + qs({ project_id: id }) + '" download>Export CSV</a>' +
    '<a class="btn btn-primary btn-sm" href="#/leads">Open Leads</a></div>' +
    '<p class="small muted">' + fmtNum(leadCount) + ' lead(s) found so far across this project’s segments. Open Leads for scores, reasons and per-segment exports.</p>' +
    (segments.length ? segments.map(function (sg) {
      return '<div class="list-row"><div style="flex:1"><strong>' + esc(sg.name) + '</strong></div>' + statusPill(sg.status) + '<a class="btn btn-ghost btn-sm" href="#/leads">View leads</a><a class="btn btn-ghost btn-sm" href="#/segment/' + esc(sg.id) + '">Find Leads</a></div>';
    }).join('') : '<p class="small muted">Leads arrive per segment — build one in Step 2 first.</p>') +
    '</div>' +
    '<div class="card section" style="max-width:720px"><h3 style="margin-bottom:4px">Find Emails</h3>' +
    '<p class="small muted">Guess + verify a person’s work email from their name and a company domain.</p>' +
    '<form id="fe-form"><div class="grid grid-3">' +
    fieldHtml('fe-first', 'First name', '<input class="input" id="fe-first" autocomplete="off">') +
    fieldHtml('fe-last', 'Last name', '<input class="input" id="fe-last" autocomplete="off">') +
    fieldHtml('fe-domain', 'Domain *', '<input class="input" id="fe-domain" required placeholder="company.com" value="' + escAttr(project.domain || '') + '">') +
    '</div><div id="fe-result" style="margin-bottom:10px"></div><button class="btn btn-primary" type="submit">Find email</button></form>' +
    '<p class="small muted" style="margin-top:10px">Tip: leave both names blank to look up role addresses (contact@, hello@, info@, support@) for the domain.</p></div></div>';

  /* ---- Step 4 panel: mailbox binding + sequences + approve/send entries ---- */
  const panel4 = '<div class="step-panel" id="panel-step4"' + (activeStep === 4 ? '' : ' hidden') + '>' +
    '<div class="split-1fr1fr section">' +
    '<div class="card"><h3 style="margin-bottom:8px">Mailbox</h3>' +
    (boundAccounts.length
      ? boundAccounts.map(function (a) { return '<div class="small"><strong>' + esc(a.label || a.email_address || ('Account #' + a.id)) + '</strong>' + (a.email_address ? ' <span class="mono muted">' + esc(a.email_address) + '</span>' : '') + '</div>'; }).join('') +
        '<p class="small muted" style="margin-top:8px">Outreach and replies for this project send from this mailbox.</p>'
      : '<p class="small muted" style="margin:0 0 8px">No dedicated email — using your default account.</p>') +
    '<div class="row-actions" style="margin-top:10px"><button class="btn btn-secondary btn-sm" id="proj-bind-email">Bind an email account</button>' +
    '<a class="btn btn-ghost btn-sm" href="#/email">Open Email</a></div>' +
    '<div style="margin-top:16px"><div class="micro-label" style="margin-bottom:6px">Approve &amp; send</div>' +
    '<div class="row-actions"><button class="btn btn-secondary btn-sm" id="go-outbox">Review &amp; approve outbox</button>' +
    '<button class="btn btn-primary btn-sm" id="go-send">Send approved…</button></div>' +
    '<p class="small muted" style="margin-top:8px">Nothing sends without your per-item approval in the Outbox.</p></div>' +
    '</div>' +
    '<div class="card"><div class="section-head"><h3>Sequences</h3><div class="spacer"></div><a class="btn btn-primary btn-sm" href="#/outreach">Open Outreach</a></div>' +
    (sequences.length ? sequences.map(function (sq) {
      return '<div class="list-row"><div style="flex:1"><strong>' + esc(sq.name) + '</strong><div class="small muted">Segment #' + esc(sq.segment_id) + '</div></div>' + statusPill(sq.status) + '</div>';
    }).join('') : '<p class="small muted">No sequences yet — create one in Outreach; its drafts land in the Outbox for approval.</p>') +
    '</div></div></div>';

  view().innerHTML = pageHead(project.name || 'Project', project.domain || project.website_url || '', '<button class="btn btn-secondary" id="proj-edit">Edit project</button> <button class="btn btn-danger" id="proj-delete">Delete</button>') +
    stepperHtml + panel1 + panel2 + panel3 + panel4;

  /* ---- Stepper wiring ---- */
  const activateStep = function (n) {
    view().querySelectorAll('[data-step]').forEach(function (b) {
      const on = Number(b.dataset.step) === n;
      b.classList.toggle('active', on);
      b.setAttribute('aria-selected', String(on));
    });
    view().querySelectorAll('.step-panel').forEach(function (pn) { pn.hidden = pn.id !== 'panel-step' + n; });
    try { localStorage.setItem(stepStorageKey, String(n)); } catch (e) { /* private mode */ }
    const st = document.getElementById('step-status');
    if (st) st.textContent = stepStatus[n] || '';
  };
  view().querySelectorAll('[data-step]').forEach(function (b) {
    b.addEventListener('click', function () {
      activateStep(Number(b.dataset.step));
      const head = document.getElementById('project-stepper');
      if (head) head.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });
  });

  /* ---- Knowledge & Pages: async add / re-index with progress polling ---- */
  const pollSite = async function (siteId, taskId, progressEl) {
    const setP = function (t) { if (progressEl) progressEl.innerHTML = '<div class="small" style="display:flex;gap:8px;align-items:center;margin-top:8px"><span class="spinner" aria-hidden="true"></span><span>' + esc(t) + '</span></div>'; };
    setP(taskId ? 'Indexing queued (task #' + taskId + ')…' : 'Indexing queued…');
    for (let i = 0; i < 60; i++) {
      await new Promise(function (r) { setTimeout(r, 3000); });
      if (parseHash().name !== 'project' || String(parseHash().param) !== String(id)) return;
      let taskDone = false, taskFailed = false;
      if (taskId) {
        try { const tr = await apiGet('/api/tasks/' + encodeURIComponent(taskId)); const t = (tr && tr.task) || tr; const st = String((t && t.status) || ''); taskDone = ['done', 'completed', 'success', 'succeeded'].indexOf(st) >= 0; taskFailed = ['failed', 'error', 'cancelled'].indexOf(st) >= 0; } catch (e) { /* keep polling the website */ }
      }
      let site = null;
      try { const wr = await apiGet('/api/websites/' + encodeURIComponent(siteId)); site = (wr && wr.website) || wr; } catch (e) { /* keep polling */ }
      const wst = site ? String(site.status || '') : '';
      if (taskFailed) { toast('Indexing failed — see the site card for details', 'error'); route(); return; }
      if (taskDone || ['indexed', 'done', 'ready', 'failed', 'error'].indexOf(wst) >= 0) {
        toast(wst === 'failed' || wst === 'error' ? 'Indexing finished with an error' : 'Website indexed', wst === 'failed' || wst === 'error' ? 'error' : 'success');
        route();
        return;
      }
      setP('Indexing… status: ' + (wst || 'queued'));
    }
    if (progressEl) progressEl.innerHTML = '<div class="small muted" style="margin-top:8px">Indexing is taking a while — this tab refreshes itself when it finishes; you can also re-open the project.</div>';
  };
  view().querySelectorAll('[data-reindex2]').forEach(function (b) {
    b.addEventListener('click', async function () {
      const siteId = b.dataset.reindex2;
      const progressEl = view().querySelector('[data-site-progress="' + siteId + '"]');
      await withBusy(b, async function () {
        try {
          const r = await apiPost('/api/websites/' + encodeURIComponent(siteId) + '/reindex', {});
          toast('Re-index queued', 'success');
          pollSite(siteId, r && r.task_id, progressEl);
        } catch (e) { toast('Re-index failed: ' + e.message, 'error'); }
      });
    });
  });
  const webForm = document.getElementById('web-add-form');
  if (webForm) webForm.addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const out = document.getElementById('web-add-result');
    const url = document.getElementById('web-add-url').value.trim();
    if (!url) { out.innerHTML = errorPanel(new Error('Paste a website URL first.')); return; }
    await withBusy(btn, async function () {
      try {
        let r;
        try { r = await apiPost('/api/websites', { url: url, project_id: Number(id) }); }
        catch (e1) { if (e1.status === 422 || e1.status === 400) r = await apiPost('/api/websites', { url: url }); else throw e1; }
        const site = (r && r.website) || null;
        toast('Website added — indexing queued', 'success');
        const urlInput = document.getElementById('web-add-url');
        if (urlInput) urlInput.value = '';
        if (site && site.id !== undefined) { out.innerHTML = ''; pollSite(site.id, r && r.task_id, out); }
        else route();
      } catch (err) { out.innerHTML = errorPanel(err); }
    });
  });

  /* ---- Manual description wiring (V2-P1-7e) — same full-body PUT the
     Edit project modal sends (ProjectIn requires name), description swapped. */
  const mdForm = document.getElementById('manual-desc-form');
  if (mdForm) mdForm.addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const out = document.getElementById('manual-desc-result');
    const txt = function (v) { return Array.isArray(v) ? v.join('\n') : (v || ''); };
    const boundId = (Array.isArray(project.email_accounts) && project.email_accounts[0]) ? project.email_accounts[0].id : (project.email_account_id || null);
    const body = {
      name: project.name || '',
      website_url: project.website_url || '',
      description: document.getElementById('manual-desc').value.trim(),
      services: txt(project.services),
      target_audience: txt(project.target_audience),
      tone_notes: txt(project.tone_notes),
      details: txt(project.details),
      email_account_id: boundId ? Number(boundId) : null,
    };
    await withBusy(btn, async function () {
      try {
        await apiSave('/api/projects/' + encodeURIComponent(id), body);
        toast('Description saved', 'success');
        route();
      } catch (err) { out.innerHTML = errorPanel(err); }
    });
  });

  /* ---- Goal form wiring (existing editor, now in Step 2) ---- */
  if (!goalErr) {
    let selectedType = goal ? goal.goal_type : 'call';
    view().querySelectorAll('[data-gt]').forEach(function (b) {
      b.addEventListener('click', function () {
        selectedType = b.dataset.gt;
        view().querySelectorAll('[data-gt]').forEach(function (x) {
          const on = x.dataset.gt === selectedType;
          x.className = 'btn ' + (on ? 'btn-primary' : 'btn-secondary');
          x.setAttribute('aria-pressed', String(on));
        });
      });
    });
    document.getElementById('goal-form').addEventListener('submit', async function (e) {
      e.preventDefault();
      const btn = e.target.querySelector('button[type="submit"]');
      const body = {
        goal_type: selectedType,
        link: document.getElementById('goal-link').value.trim(),
        goal_text: document.getElementById('goal-text').value.trim(),
        surface: document.getElementById('goal-surface').value.trim(),
      };
      await withBusy(btn, async function () {
        try {
          await apiSave('/api/projects/' + encodeURIComponent(id) + '/goal', body);
          toast('Goal saved', 'success');
          const activeBtn = view().querySelector('[data-step="2"]');
          if (activeBtn && activeBtn.classList.contains('active')) {
            const stEl = document.getElementById('step-status');
            if (stEl) stEl.textContent = 'Goal set (' + selectedType + ') · ' + segments.length + ' segment(s) for this project';
          }
        }
        catch (err) { document.getElementById('goal-error').innerHTML = errorPanel(err); }
      });
    });
  }

  /* ---- Find Emails wiring (Step 3) ---- */
  const feForm = document.getElementById('fe-form');
  if (feForm) feForm.addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const out = document.getElementById('fe-result');
    await withBusy(btn, async function () {
      try {
        const r = await apiPost('/api/search/find-email', {
          first: document.getElementById('fe-first').value.trim(),
          last: document.getElementById('fe-last').value.trim(),
          domain: document.getElementById('fe-domain').value.trim(),
          verify: true,
        });
        const results = (r && Array.isArray(r.results)) ? r.results : (r ? [r] : []);
        const noteX = results.find(function (x) { return x && (x.mode === 'role' || x.note); });
        const noteHtml = noteX && noteX.note ? '<p class="small muted" style="margin-bottom:8px">' + esc(noteX.note) + '</p>' : '';
        out.innerHTML = results.length
          ? noteHtml + (results.map(function (x) {
              const em = x.email || x.address || '';
              if (!em) return '';
              return '<div class="list-row"><span class="mono" style="flex:1">' + esc(em) + '</span>' +
                (x.confidence !== undefined && x.confidence !== null ? '<span class="pill info">' + esc(x.confidence) + (typeof x.confidence === 'number' && x.confidence <= 100 ? '' : '') + '</span>' : '') +
                (x.status ? statusPill(x.status) : '') + '</div>';
            }).join('') || '<p class="small muted">No email found for that name + domain.</p>')
          : '<p class="small muted">No email found for that name + domain.</p>';
      } catch (err) { out.innerHTML = errorPanel(err); }
    });
  });

  /* ---- Step 4 entry points ---- */
  const goOutbox = document.getElementById('go-outbox');
  if (goOutbox) goOutbox.addEventListener('click', function () { outreachState.tab = 'outbox'; location.hash = '#/outreach'; });
  const goSend = document.getElementById('go-send');
  if (goSend) goSend.addEventListener('click', async function () {
    /* UX-3b: no email account at all -> open the Add/Bind account modal in
       place instead of dead-ending on the Outreach page. */
    let accounts = null;
    try { accounts = asArray(await apiGet('/api/email/accounts'), ['accounts', 'items']); } catch (e) { accounts = null; }
    if (accounts && !accounts.length) {
      toast('Connect an email account first — sending needs a mailbox', 'error');
      accountModal(null);
      return;
    }
    outreachState.tab = 'outbox';
    location.hash = '#/outreach';
  });

  const editBtn = document.getElementById('proj-edit');
  if (editBtn) editBtn.addEventListener('click', function () { projectFormModal(project); });
  const delProjBtn = document.getElementById('proj-delete');
  if (delProjBtn) delProjBtn.addEventListener('click', function () { deleteProjectFlow(project); });
  const bindBtn = document.getElementById('proj-bind-email');
  if (bindBtn) bindBtn.addEventListener('click', function () { projectFormModal(project); });
  bindResearchBtn(id);
  if (project.research_status === 'running') pollResearch(id);
  loadSmartQa(id, { segments: segments, goal: goal, project: project }).then(function (sq) {
    if (!sq) return;
    const huntSlot = document.getElementById('hunt-slot-3');
    if (huntSlot) {
      const answers = (sq.onboarding && sq.onboarding.answers) || {};
      huntSlot.innerHTML = huntPanelHtml('', smartQaEnginesOptions(sq, answers));
      const panel = huntSlot.querySelector('.hunt-panel');
      const sel = panel ? panel.querySelector('.hunt-seg-select') : null;
      if (sel) sel.innerHTML = '<option value="">Select a segment</option>' + segments.map(function (sg) { return '<option value="' + escAttr(sg.id) + '">' + esc(sg.name) + '</option>'; }).join('');
      if (panel) wireHunt(panel, function () { return sel ? sel.value : ''; });
    }
    maybeOpenOnboarding(project, sq, { hasGoal: !!goal });
  });
};

/* ---------- Segments ---------- */
ROUTES.segments = async function () {
  if (needsProject()) { setTitle('Segments'); return; }
  setTitle('Segments');
  view().innerHTML = pageHead('Segments', 'Audiences for the selected project.', '<a class="btn btn-primary" href="#/chat">New segment (via agent)</a>') + skeletonRows(5);
  let segments;
  try { segments = asArray(await apiGet('/api/segments' + projectQs()), ['segments', 'items']); }
  catch (e) { view().innerHTML = pageHead('Segments', '') + errorPanel(e, 'route()'); return; }
  view().innerHTML = pageHead('Segments', 'Audiences for the selected project.', '<a class="btn btn-primary" href="#/chat">New segment (via agent)</a>') +
    (segments.length
      ? '<div class="table-wrap"><table class="data"><thead><tr><th>Segment</th><th>Status</th><th>Geo</th><th>Daily limit (USD)</th><th>Target leads</th><th>Updated</th><th></th></tr></thead><tbody>' +
        segments.map(function (s) {
          return '<tr><td><strong>' + esc(s.name) + '</strong>' + (s.pain ? '<div class="small muted">' + esc(String(s.pain).slice(0, 90)) + '</div>' : '') + '</td>' +
            '<td>' + statusPill(s.status) + '</td><td>' + esc(s.target_geo || '—') + '</td>' +
            '<td class="num">' + (s.daily_limit_usd !== undefined && s.daily_limit_usd !== null ? '$' + esc(s.daily_limit_usd) : '—') + '</td>' +
            '<td class="num">' + fmtNum(s.target_lead_count) + '</td><td class="muted">' + fmtDate(s.updated_at) + '</td>' +
            '<td><a class="btn btn-secondary btn-sm" href="#/segment/' + esc(s.id) + '">Open</a></td></tr>';
        }).join('') + '</tbody></table></div>'
      : emptyState('No segments yet', 'Segments are drafted by the agent in chat and saved when you approve them.', '<a class="btn btn-primary" href="#/chat">Draft a segment in chat</a>'));
};

/* ---------- Segment detail ---------- */
ROUTES.segment = async function (id) {
  if (!id) { location.hash = '#/segments'; return; }
  setTitle('Segment');
  view().innerHTML = skeletonRows(6);
  let seg;
  try { seg = await apiGet('/api/segments/' + encodeURIComponent(id)); if (seg && seg.segment) seg = seg.segment; }
  catch (e) { view().innerHTML = pageHead('Segment', '') + errorPanel(e, 'route()'); return; }
  const pos = asLines(seg.positive_criteria), neg = asLines(seg.negative_criteria), kw = asLines(seg.keywords), ex = asLines(seg.example_clients);
  const criteriaCard = function (title, list, kind) {
    return '<div class="card"><h3 style="margin-bottom:8px">' + esc(title) + '</h3><div data-list="' + kind + '">' +
      (list.length ? list.map(function (c, i) {
        return '<div class="list-row"><span style="flex:1">' + esc(c) + '</span><button class="btn btn-ghost btn-sm" data-remove="' + kind + ':' + i + '" aria-label="Remove criterion">×</button></div>';
      }).join('') : '<p class="small muted">None yet — add one below.</p>') +
      '</div><div class="row-actions" style="margin-top:10px"><input class="input" style="flex:1" data-add-input="' + kind + '" placeholder="One criterion per line, plain language" aria-label="New criterion"><button class="btn btn-secondary btn-sm" data-add="' + kind + '">Add</button></div></div>';
  };
  view().innerHTML = pageHead(seg.name || 'Segment', 'Tune targeting, then run the lead search.', '<button class="btn btn-primary" id="seg-search">Find Leads Automatically</button>') +
    '<div class="row-actions" style="margin-bottom:16px">' + statusPill(seg.status) +
    '<span class="muted small">Search provider status: <span id="search-status">checking…</span></span></div>' +
    '<div id="hunt-slot"></div>' +
    '<div id="seg-error"></div>' +
    '<div class="split-1fr1fr section">' + criteriaCard('Who we want (positive criteria)', pos, 'positive') + criteriaCard('Who we exclude (negative criteria)', neg, 'negative') + '</div>' +
    '<div class="card section"><h3 style="margin-bottom:12px">Definition &amp; hunt loop</h3><form id="seg-form"><div class="grid grid-2">' +
    fieldHtml('seg-pain', 'Pain', '<textarea class="input" id="seg-pain" rows="2">' + esc(seg.pain || '') + '</textarea>') +
    fieldHtml('seg-use', 'Use case', '<textarea class="input" id="seg-use" rows="2">' + esc(seg.use_case || '') + '</textarea>') +
    fieldHtml('seg-dm', 'Decision maker', '<input class="input" id="seg-dm" value="' + escAttr(seg.decision_maker || '') + '">') +
    fieldHtml('seg-geo', 'Target geo', '<input class="input" id="seg-geo" value="' + escAttr(seg.target_geo || '') + '">') +
    fieldHtml('seg-size', 'Company size', '<input class="input" id="seg-size" value="' + escAttr(seg.target_company_size || '') + '" placeholder="e.g. 11-50">') +
    fieldHtml('seg-keywords', 'Keywords (one per line)', '<textarea class="input" id="seg-keywords" rows="3">' + esc(kw.join('\n')) + '</textarea>') +
    fieldHtml('seg-examples', 'Example clients (one per line)', '<textarea class="input" id="seg-examples" rows="3">' + esc(ex.join('\n')) + '</textarea>') +
    fieldHtml('seg-status', 'Status', '<select class="input" id="seg-status">' + ['draft', 'searching', 'ready', 'running', 'paused'].map(function (s) { return '<option value="' + s + '"' + (seg.status === s ? ' selected' : '') + '>' + s + '</option>'; }).join('') + '</select>') +
    '</div><div class="grid grid-4" style="margin-top:4px">' +
    fieldHtml('seg-limit', 'Daily limit (USD)', '<input class="input" id="seg-limit" type="number" min="0" step="0.5" value="' + escAttr(seg.daily_limit_usd !== undefined && seg.daily_limit_usd !== null ? seg.daily_limit_usd : '') + '">') +
    fieldHtml('seg-target', 'Target lead count', '<input class="input" id="seg-target" type="number" min="0" value="' + escAttr(seg.target_lead_count || '') + '">') +
    fieldHtml('seg-rounds', 'Max rounds', '<input class="input" id="seg-rounds" type="number" min="1" value="' + escAttr(seg.max_rounds || '') + '">', 'Hunt loop: max search rounds.') +
    fieldHtml('seg-minnew', 'Min new leads / round', '<input class="input" id="seg-minnew" type="number" min="0" value="' + escAttr(seg.min_new_leads || '') + '">', 'Loop stops below this yield.') +
    '</div><div class="row-actions"><button class="btn btn-primary" type="submit">Save changes</button>' +
    '<a class="btn btn-ghost" href="#/leads">View leads</a><a class="btn btn-ghost" href="#/chat">Ask agent to revise</a></div></form></div>';
  const state = { positive: pos.slice(), negative: neg.slice() };
  const rerenderLists = function () { route(); };
  view().querySelectorAll('[data-remove]').forEach(function (b) {
    b.addEventListener('click', function () {
      const parts = b.dataset.remove.split(':');
      state[parts[0]].splice(Number(parts[1]), 1);
      toast('Criterion removed — press “Save changes” to persist it');
      b.closest('.list-row').remove();
    });
  });
  view().querySelectorAll('[data-add]').forEach(function (b) {
    b.addEventListener('click', function () {
      const kind = b.dataset.add;
      const input = view().querySelector('[data-add-input="' + kind + '"]');
      input.value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean).forEach(function (line) { state[kind].push(line); });
      input.value = '';
      toast('Criterion added — press “Save changes” to persist it');
      rerenderListsSoft(state);
    });
  });
  function rerenderListsSoft(st) {
    /* Re-render only the two lists, keeping form edits elsewhere intact. */
    ['positive', 'negative'].forEach(function (kind) {
      const el = view().querySelector('[data-list="' + kind + '"]');
      if (!el) return;
      el.innerHTML = st[kind].length ? st[kind].map(function (c, i) {
        return '<div class="list-row"><span style="flex:1">' + esc(c) + '</span><button class="btn btn-ghost btn-sm" data-remove="' + kind + ':' + i + '" aria-label="Remove criterion">×</button></div>';
      }).join('') : '<p class="small muted">None yet — add one below.</p>';
      el.querySelectorAll('[data-remove]').forEach(function (b) {
        b.addEventListener('click', function () {
          const parts = b.dataset.remove.split(':');
          st[parts[0]].splice(Number(parts[1]), 1);
          rerenderListsSoft(st);
        });
      });
    });
  }
  apiGet('/api/search/status').then(function (s) {
    const el = document.getElementById('search-status');
    if (el) el.textContent = (s && (s.provider || s.status || s.message)) || 'reported';
  }).catch(function (e) {
    const el = document.getElementById('search-status');
    if (el) el.textContent = 'unavailable (' + e.message + ')';
  });
  (async function () {
    let enginesOptions = [];
    if (seg.project_id) {
      try {
        const sq = await apiGet('/api/projects/' + encodeURIComponent(seg.project_id) + '/smart-qa');
        enginesOptions = smartQaEnginesOptions(sq, (sq.onboarding && sq.onboarding.answers) || {});
      } catch (e) { enginesOptions = []; }
    }
    const huntSlot = document.getElementById('hunt-slot');
    if (huntSlot) {
      huntSlot.innerHTML = huntPanelHtml(id, enginesOptions);
      wireHunt(huntSlot.querySelector('.hunt-panel'), function () { return id; });
    }
  })();
  document.getElementById('seg-search').addEventListener('click', function () {
    const panel = view().querySelector('.hunt-panel');
    if (panel) {
      panel.scrollIntoView({ behavior: 'smooth', block: 'start' });
      if (typeof panel._runHunt === 'function') panel._runHunt();
      else { const rb = panel.querySelector('[data-hunt-run]'); if (rb) rb.click(); }
    }
  });
  document.getElementById('seg-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const num = function (elId) { const v = document.getElementById(elId).value; return v === '' ? null : Number(v); };
    const body = Object.assign({}, seg, {
      name: seg.name, project_id: seg.project_id,
      pain: document.getElementById('seg-pain').value,
      use_case: document.getElementById('seg-use').value,
      decision_maker: document.getElementById('seg-dm').value,
      target_geo: document.getElementById('seg-geo').value,
      target_company_size: document.getElementById('seg-size').value,
      keywords: document.getElementById('seg-keywords').value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean),
      example_clients: document.getElementById('seg-examples').value.split('\n').map(function (s) { return s.trim(); }).filter(Boolean),
      positive_criteria: state.positive, negative_criteria: state.negative,
      status: document.getElementById('seg-status').value,
      daily_limit_usd: num('seg-limit'), target_lead_count: num('seg-target'),
      max_rounds: num('seg-rounds'), min_new_leads: num('seg-minnew'),
    });
    await withBusy(btn, async function () {
      try { await apiSave('/api/segments/' + encodeURIComponent(id), body); toast('Segment saved', 'success'); }
      catch (err) { document.getElementById('seg-error').innerHTML = errorPanel(err); }
    });
  });
};

/* ---------- Leads ---------- */
const leadState = { kind: 'person', segmentId: '', q: '', status: '' };
ROUTES.leads = async function () {
  if (needsProject()) { setTitle('Leads'); return; }
  setTitle('Leads');
  view().innerHTML = pageHead('Leads', 'People and companies your segments found — with score and the reason behind it.') + skeletonRows(6);
  let segments = [];
  try { segments = asArray(await apiGet('/api/segments' + projectQs()), ['segments', 'items']); } catch (e) { /* segment list optional for the switcher */ }
  if (!leadState.segmentId && segments.length) leadState.segmentId = String(segments[0].id);
  let leads = [], loadErr = null, counts = null;
  try {
    const res = await apiGet('/api/leads' + qs({ segment_id: leadState.segmentId, kind: leadState.kind, q: leadState.q, status: leadState.status, limit: 200 }));
    leads = asArray(res, ['leads', 'items']);
    if (res && res.counts) counts = res.counts;
  } catch (e) { loadErr = e; }
  const segOptions = segments.map(function (s) { return '<option value="' + esc(s.id) + '"' + (String(s.id) === leadState.segmentId ? ' selected' : '') + '>' + esc(s.name) + '</option>'; }).join('');
  const exportUrl = '/api/leads/export' + qs({ segment_id: leadState.segmentId, kind: leadState.kind });
  let tableHtml;
  if (loadErr) tableHtml = errorPanel(loadErr, 'route()');
  else if (!leadState.segmentId) tableHtml = emptyState('No segment selected', 'Leads are viewed per segment. Create a segment first — the agent drafts it in chat.', '<a class="btn btn-primary" href="#/chat">Draft a segment</a>');
  else if (!leads.length) tableHtml = emptyState('No leads yet — run a search', 'This segment has no ' + (leadState.kind === 'person' ? 'people' : 'companies') + ' yet. Run a lead search from the segment and results will land here with scores.', '<a class="btn btn-primary" href="#/segment/' + esc(leadState.segmentId) + '">Open segment &amp; run search</a>');
  else if (leadState.kind === 'company') {
    tableHtml = '<div class="table-wrap"><table class="data"><thead><tr><th>Company</th><th>Domain</th><th>Location</th><th>Source</th><th>Score</th><th>Status</th></tr></thead><tbody>' +
      leads.map(function (l) {
        return '<tr><td><strong>' + esc(l.name || l.company_name || '—') + '</strong>' + (l.score_reason ? '<div class="small muted">' + esc(l.score_reason) + '</div>' : '') + '</td>' +
          '<td class="mono">' + esc(l.domain || '') + '</td><td>' + esc(l.location || '—') + '</td><td>' + esc(l.source || '—') + '</td>' +
          '<td class="num">' + (l.score !== undefined && l.score !== null ? esc(l.score) : '—') + '</td><td>' + statusPill(l.status) + '</td></tr>';
      }).join('') + '</tbody></table></div>';
  } else {
    tableHtml = '<div class="table-wrap"><table class="data"><thead><tr><th>Person</th><th>Company</th><th>Email</th><th>Location</th><th>Score</th><th>Status</th></tr></thead><tbody>' +
      leads.map(function (l) {
        return '<tr><td><strong>' + esc(l.name || '—') + '</strong>' + (l.title ? '<div class="small muted">' + esc(l.title) + '</div>' : '') + (l.score_reason ? '<div class="small muted">Why: ' + esc(l.score_reason) + '</div>' : '') + '</td>' +
          '<td>' + esc(l.company_name || '—') + '</td><td class="mono">' + esc(l.email || '—') + '</td><td>' + esc(l.location || '—') + '</td>' +
          '<td class="num">' + (l.score !== undefined && l.score !== null ? esc(l.score) : '—') + '</td><td>' + statusPill(l.status) + '</td></tr>';
      }).join('') + '</tbody></table></div>';
  }
  view().innerHTML = pageHead('Leads', 'People and companies your segments found — with score and the reason behind it.',
    '<a class="btn btn-secondary" href="' + escAttr(exportUrl) + '" download>Export CSV</a>') +
    '<div class="toolbar"><label class="small" style="font-weight:600" for="lead-seg">Segment</label>' +
    '<select class="input" id="lead-seg" style="width:auto;min-height:38px">' + (segOptions || '<option value="">No segments</option>') + '</select>' +
    '<input class="input search-box" id="lead-q" type="search" placeholder="Search name, company, email…" value="' + escAttr(leadState.q) + '" aria-label="Search leads">' +
    '<select class="input" id="lead-status" style="width:auto;min-height:38px" aria-label="Filter by status"><option value="">All statuses</option>' +
    ['new', 'verified', 'found', 'not_found', 'contacted', 'replied'].map(function (s) { return '<option value="' + s + '"' + (leadState.status === s ? ' selected' : '') + '>' + s.replace('_', ' ') + '</option>'; }).join('') + '</select>' +
    '<button class="btn btn-secondary" id="lead-filter">Filter</button><div class="spacer"></div>' +
    '<span class="muted small">' + (counts ? 'Total ' + fmtNum(counts.total) + ' · Net new ' + fmtNum(counts.net_new) + ' · Saved ' + fmtNum(counts.saved) : leads.length + ' shown') + '</span></div>' +
    '<div class="tabs"><button class="tab' + (leadState.kind === 'person' ? ' active' : '') + '" data-kind="person">People</button>' +
    '<button class="tab' + (leadState.kind === 'company' ? ' active' : '') + '" data-kind="company">Companies</button></div>' + tableHtml;
  document.getElementById('lead-seg').addEventListener('change', function () { leadState.segmentId = this.value; route(); });
  view().querySelectorAll('[data-kind]').forEach(function (b) { b.addEventListener('click', function () { leadState.kind = b.dataset.kind; route(); }); });
  document.getElementById('lead-filter').addEventListener('click', function () {
    leadState.q = document.getElementById('lead-q').value.trim();
    leadState.status = document.getElementById('lead-status').value;
    route();
  });
  document.getElementById('lead-q').addEventListener('keydown', function (e) { if (e.key === 'Enter') document.getElementById('lead-filter').click(); });
};

/* ---------- Analytics (also linked from Grow) ---------- */
ROUTES.analytics = async function () {
  setTitle('Analytics');
  view().innerHTML = pageHead('Analytics', 'Sent → replies → meetings, from the live funnel endpoint.', '<a class="btn btn-secondary" href="/api/leads/export" download>Export leads CSV</a>') + skeletonCards(3);
  let a;
  try { a = await apiGet('/api/analytics' + projectQs()); }
  catch (e) { view().innerHTML = pageHead('Analytics', '') + errorPanel(e, 'route()'); return; }
  const funnel = a.funnel || a.stages || {};
  const get = function (k) {
    if (Array.isArray(funnel)) { const f = funnel.find(function (s) { return String(s.stage || s.name || '').toLowerCase() === k; }); return f ? Number(f.count || f.value || 0) : 0; }
    return Number((a[k] !== undefined ? a[k] : funnel[k]) || 0);
  };
  const sent = get('sent') || get('contacted'), replies = get('replies'), meetings = get('meetings'), leads = get('leads');
  const replyRate = sent > 0 ? Math.round(1000 * replies / sent) / 10 : 0;
  const rows = [['Leads found', leads], ['Contacted / sent', sent], ['Replies', replies], ['Meetings', meetings]];
  const maxV = Math.max.apply(null, rows.map(function (r) { return r[1]; }).concat([1]));
  const colors = chartColors(4);
  view().innerHTML = pageHead('Analytics', 'Sent → replies → meetings, from the live funnel endpoint.', '<a class="btn btn-secondary" href="/api/leads/export" download>Export leads CSV</a>') +
    '<div class="grid grid-3 section">' +
    '<div class="stat-card"><div class="micro-label">Emails sent</div><div class="stat-value">' + fmtNum(sent) + '</div></div>' +
    '<div class="stat-card"><div class="micro-label">Reply rate</div><div class="stat-value">' + replyRate + '%</div><div class="small muted">' + fmtNum(replies) + ' replies</div></div>' +
    '<div class="stat-card"><div class="micro-label">Meetings booked</div><div class="stat-value">' + fmtNum(meetings) + '</div></div></div>' +
    '<div class="card section"><h3 style="margin-bottom:12px">Funnel</h3>' +
    rows.map(function (r, i) {
      return '<div class="funnel-row"><div class="funnel-label">' + esc(r[0]) + '</div><div class="funnel-track"><div class="funnel-bar" style="width:' + Math.max(1, Math.round(100 * r[1] / maxV)) + '%;background:' + colors[i] + '"></div></div><div class="funnel-val">' + fmtNum(r[1]) + '</div></div>';
    }).join('') +
    '<p class="small muted">Key insight: ' + (sent === 0 ? 'nothing has been sent yet — approve outreach in the Outbox to start the funnel.' : replyRate + '% of contacted leads replied; ' + fmtNum(meetings) + ' meeting(s) booked so far.') + '</p>' +
    '<table class="data" aria-label="Analytics data"><thead><tr><th>Stage</th><th style="text-align:right">Count</th></tr></thead><tbody>' +
    rows.map(function (r) { return '<tr><td>' + esc(r[0]) + '</td><td class="num">' + fmtNum(r[1]) + '</td></tr>'; }).join('') + '</tbody></table></div>' +
    (a.by_segment ? '<div class="card"><h3 style="margin-bottom:8px">By segment</h3><pre class="code">' + esc(JSON.stringify(a.by_segment, null, 2)) + '</pre></div>' : '');
};

/* ---------- Outreach ---------- */
const outreachState = { tab: 'sequences', selectedSeq: null };
ROUTES.outreach = async function () {
  if (needsProject()) { setTitle('Outreach'); return; }
  setTitle('Outreach');
  view().innerHTML = pageHead('Outreach', 'Sequences, the approval-gated outbox, and the heartbeat runner.') + skeletonRows(5);
  let head = pageHead('Outreach', 'Sequences, the approval-gated outbox, and the heartbeat runner.',
    '<button class="btn btn-secondary" id="ob-heartbeat">Run heartbeat</button> <button class="btn btn-primary" id="ob-new">New sequence</button>');
  let body = '';
  if (outreachState.tab === 'sequences') {
    let seqs = [], err = null;
    try { seqs = asArray(await apiGet('/api/outreach/sequences' + projectQs()), ['sequences', 'items']); } catch (e) { err = e; }
    if (err) body = errorPanel(err, 'route()');
    else if (!seqs.length) body = emptyState('No sequences yet', 'A sequence is a set of email steps for one segment. Create one, then drafts land in the Outbox for your approval before anything sends.', '<button class="btn btn-primary" id="ob-new-2">New sequence</button>');
    else body = seqs.map(function (s) {
      const steps = parseJsonField(s.steps, []) || [];
      const sel = outreachState.selectedSeq === String(s.id);
      return '<div class="card section"><div class="section-head"><div><strong style="color:var(--text)">' + esc(s.name) + '</strong> ' + statusPill(s.status) +
        '<div class="small muted">Segment #' + esc(s.segment_id) + ' · ' + steps.length + ' step(s)</div></div><div class="spacer"></div>' +
        '<button class="btn btn-secondary btn-sm" data-steps="' + esc(s.id) + '">' + (sel ? 'Hide steps' : 'View steps') + '</button></div>' +
        (sel ? (steps.length ? steps.map(function (st, i) {
          return '<div class="thread-msg"><div class="tm-head"><span class="pill info">Step ' + (i + 1) + '</span><span>Wait ' + esc(st.delay_days !== undefined ? st.delay_days : 0) + ' day(s)</span></div>' +
            '<div style="font-weight:600;color:var(--text)">' + esc(st.subject || '(no subject)') + '</div><div class="small" style="white-space:pre-wrap">' + esc(st.body_template || st.body || '') + '</div></div>';
        }).join('') : '<p class="small muted">No steps stored on this sequence yet.</p>') : '') + '</div>';
    }).join('');
  } else {
    let items = [], err = null;
    try { items = asArray(await apiGet('/api/outreach/outbox' + projectQs()), ['outbox', 'items']); } catch (e) { err = e; }
    if (err) body = errorPanel(err, 'route()');
    else if (!items.length) body = emptyState('Outbox is empty', 'Drafts generated from your sequences appear here. Nothing sends until you approve it and press “Send approved”.', '');
    else body = '<div class="toolbar"><button class="btn btn-primary" id="ob-send-approved">Send approved</button><span class="muted small">' + items.length + ' item(s) · sending still requires per-item approval</span></div>' +
      items.map(function (o) {
        return '<div class="card" style="margin-bottom:12px"><div class="section-head"><div><strong style="color:var(--text)">' + esc(o.subject || '(no subject)') + '</strong> ' + statusPill(o.status) +
          '<div class="small muted">To: <span class="mono">' + esc(o.to_addr || '') + '</span> · step ' + esc((o.step_index !== undefined ? o.step_index + 1 : '—')) + (o.scheduled_at ? ' · scheduled ' + fmtDate(o.scheduled_at) : '') + '</div></div><div class="spacer"></div>' +
          (o.status === 'pending_approval' ? '<div class="row-actions"><button class="btn btn-primary btn-sm" data-approve="' + esc(o.id) + '">Approve</button><button class="btn btn-danger btn-sm" data-reject="' + esc(o.id) + '">Reject</button></div>' : '') +
          '</div><div class="small" style="white-space:pre-wrap">' + esc(o.body || '') + '</div></div>';
      }).join('');
  }
  /* UX-3a: generating outreach with no real provider connected gets an
     inline prompt to connect one, instead of silently producing mock
     drafts. The heartbeat itself still runs (mock is the honest fallback). */
  let providerNotice = '';
  try {
    const chain = await getChainCached();
    if (chainHasRealProvider(chain) === false || chainActiveIsMock(chain)) {
      providerNotice = '<div class="inline-notice" role="status"><div style="flex:1;min-width:220px"><strong>No real AI provider connected.</strong> Outreach generation is running on the built-in Mock AI — drafts will be placeholders, not real research-based emails.</div>' +
        '<a class="btn btn-primary btn-sm" href="#/models">Connect a Free AI Provider</a></div>';
    }
  } catch (e) { /* notice is best-effort only */ }
  view().innerHTML = head +
    '<div class="tabs"><button class="tab' + (outreachState.tab === 'sequences' ? ' active' : '') + '" data-tab="sequences">Sequences</button>' +
    '<button class="tab' + (outreachState.tab === 'outbox' ? ' active' : '') + '" data-tab="outbox">Outbox</button></div>' +
    providerNotice +
    '<div id="ob-error"></div>' + body;
  view().querySelectorAll('[data-tab]').forEach(function (b) { b.addEventListener('click', function () { outreachState.tab = b.dataset.tab; route(); }); });
  const newSeq = async function () {
    let segments = [];
    try { segments = asArray(await apiGet('/api/segments' + projectQs()), ['segments', 'items']); } catch (e) { /* handled in modal error */ }
    const m = openModal('<div class="modal-head"><h3>New sequence</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
      '<form id="seq-form">' +
      fieldHtml('seq-seg', 'Segment *', '<select class="input" id="seq-seg">' + (segments.map(function (s) { return '<option value="' + esc(s.id) + '">' + esc(s.name) + '</option>'; }).join('') || '<option value="">No segments — create one first</option>') + '</select>') +
      fieldHtml('seq-name', 'Sequence name *', '<input class="input" id="seq-name" required placeholder="e.g. Cold intro — clinics">') +
      '<div class="field"><label>Steps</label><div id="seq-steps-rows"></div>' +
      '<div class="helper">Each step: delay in days, subject, body. Max 5 steps. Templates may use {{name}} and {{company}}.</div></div>' +
      '<div class="row-actions"><button type="button" class="btn btn-secondary btn-sm" id="seq-add-step">Add step</button>' +
      '<button type="button" class="btn btn-secondary btn-sm" id="seq-gen-ai">Generate Sequence with AI</button></div>' +
      '<div id="seq-error"></div><div class="row-actions" style="justify-content:flex-end"><button type="button" class="btn btn-secondary" data-close>Cancel</button><button class="btn btn-primary" type="submit">Create sequence</button></div></form>');
    m.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
    const rowsEl = m.querySelector('#seq-steps-rows');
    const addBtn = m.querySelector('#seq-add-step');
    const refreshAddBtn = function () { addBtn.disabled = rowsEl.querySelectorAll('.seq-step-row').length >= 5; };
    const addRow = function (delay, subject, body) {
      if (rowsEl.querySelectorAll('.seq-step-row').length >= 5) return;
      const row = document.createElement('div');
      row.className = 'seq-step-row';
      row.style.cssText = 'border:1px solid var(--border);padding:10px;margin-bottom:10px';
      row.innerHTML = '<div class="row-actions" style="align-items:flex-end">' +
        '<div class="field" style="margin:0;width:110px"><label>Delay (days)</label><input class="input seq-delay" type="number" min="0" value="' + escAttr(delay) + '"></div>' +
        '<div class="field" style="margin:0;flex:1"><label>Subject</label><input class="input seq-subject" value="' + escAttr(subject) + '" placeholder="Quick idea for {{company}}"></div>' +
        '<button type="button" class="btn btn-ghost btn-sm seq-remove" aria-label="Remove step">×</button></div>' +
        '<div class="field" style="margin:8px 0 0"><label>Body</label><textarea class="input seq-body" rows="3">' + esc(body) + '</textarea></div>';
      row.querySelector('.seq-remove').addEventListener('click', function () { row.remove(); refreshAddBtn(); });
      rowsEl.appendChild(row);
      refreshAddBtn();
    };
    addRow(0, 'Quick idea for {{company}}', 'Hi {{name}}, ...');
    addRow(3, 'Following up', 'Hi {{name}}, just floating this back to the top of your inbox — happy to share the idea whenever suits.');
    addBtn.addEventListener('click', function () { addRow(2, '', ''); });
    const genBtn = m.querySelector('#seq-gen-ai');
    genBtn.addEventListener('click', async function () {
      const segId = document.getElementById('seq-seg').value;
      if (!segId) { document.getElementById('seq-error').innerHTML = errorPanel(new Error('Select a segment first — AI generation needs a segment.')); return; }
      await withBusy(genBtn, async function () {
        try {
          await apiPost('/api/segments/' + encodeURIComponent(segId) + '/sequences/generate', {});
          closeModal(); toast('AI sequence created', 'success'); route();
        } catch (err) { document.getElementById('seq-error').innerHTML = errorPanel(err); }
      });
    });
    m.querySelector('#seq-form').addEventListener('submit', async function (e) {
      e.preventDefault();
      const steps = Array.from(rowsEl.querySelectorAll('.seq-step-row')).map(function (row) {
        return { delay_days: Number(row.querySelector('.seq-delay').value) || 0, subject: row.querySelector('.seq-subject').value.trim(), body_template: row.querySelector('.seq-body').value };
      });
      if (!steps.some(function (st) { return st.subject; })) { document.getElementById('seq-error').innerHTML = errorPanel(new Error('Add at least 1 step with a subject.')); return; }
      const btn = e.target.querySelector('button[type="submit"]');
      await withBusy(btn, async function () {
        try {
          await apiPost('/api/outreach/sequences', { segment_id: Number(document.getElementById('seq-seg').value), name: document.getElementById('seq-name').value.trim(), steps: steps, status: 'draft' });
          closeModal(); toast('Sequence created', 'success'); route();
        } catch (err) { document.getElementById('seq-error').innerHTML = errorPanel(err); }
      });
    });
  };
  const nb = document.getElementById('ob-new'); if (nb) nb.addEventListener('click', newSeq);
  const nb2 = document.getElementById('ob-new-2'); if (nb2) nb2.addEventListener('click', newSeq);
  const hb = document.getElementById('ob-heartbeat');
  if (hb) hb.addEventListener('click', async function () {
    await withBusy(hb, async function () {
      try { const r = await apiPost('/api/outreach/heartbeat', {}); toast('Heartbeat run: ' + (r && r.message ? r.message : 'completed'), 'success'); route(); }
      catch (e) { document.getElementById('ob-error').innerHTML = errorPanel(e); }
    });
  });
  view().querySelectorAll('[data-steps]').forEach(function (b) {
    b.addEventListener('click', function () { outreachState.selectedSeq = outreachState.selectedSeq === b.dataset.steps ? null : b.dataset.steps; route(); });
  });
  view().querySelectorAll('[data-approve]').forEach(function (b) {
    b.addEventListener('click', async function () {
      await withBusy(b, async function () {
        try { await apiPost('/api/outreach/outbox/' + b.dataset.approve + '/approve', {}); toast('Outbox item approved', 'success'); route(); }
        catch (e) { toast('Approve failed: ' + e.message, 'error'); }
      });
    });
  });
  view().querySelectorAll('[data-reject]').forEach(function (b) {
    b.addEventListener('click', async function () {
      if (!(await confirmModal('Reject this email?', 'The draft will be skipped and will not be sent.', 'Reject'))) return;
      try { await apiPost('/api/outreach/outbox/' + b.dataset.reject + '/reject', {}); toast('Outbox item rejected', 'success'); route(); }
      catch (e) { toast('Reject failed: ' + e.message, 'error'); }
    });
  });
  const sa = document.getElementById('ob-send-approved');
  if (sa) sa.addEventListener('click', async function () {
    /* UX-3b: no email account exists at all -> open the Add/Bind Email
       Account modal in place instead of dead-ending. */
    let accounts = null;
    try { accounts = asArray(await apiGet('/api/email/accounts'), ['accounts', 'items']); } catch (e) { accounts = null; }
    if (accounts && !accounts.length) {
      toast('Connect an email account first — sending needs a mailbox', 'error');
      accountModal(null);
      return;
    }
    if (!(await confirmModal('Send approved emails?', 'Only outbox items you already approved will be sent, via your connected sending account.', 'Send approved'))) return;
    await withBusy(sa, async function () {
      try { const r = await apiPost('/api/outreach/send-approved', {}); toast('Send run complete' + (r && r.sent !== undefined ? ': ' + r.sent + ' sent' : ''), 'success'); route(); }
      catch (e) { document.getElementById('ob-error').innerHTML = errorPanel(e); }
    });
  });
};

/* ---------- Inbox / Email workspace ---------- */
const inboxState = { accountId: '', folder: 'INBOX', messageId: null, tab: 'mail', projectFilter: '' };
const emailState = { tab: 'accounts', compose: { accountId: '', to: '', cc: '', subject: '', body: '' } };
function composeModal(prefill) {
  prefill = prefill || {};
  const m = openModal('<div class="modal-head"><h3>Compose email</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
    '<form id="cmp-form">' +
    fieldHtml('cmp-to', 'To *', '<input class="input" id="cmp-to" type="text" placeholder="name@company.com, other@company.com" value="' + escAttr(prefill.to || '') + '" required>', 'Comma-separated addresses.') +
    fieldHtml('cmp-cc', 'Cc', '<input class="input" id="cmp-cc" type="text" value="' + escAttr(prefill.cc || '') + '">') +
    fieldHtml('cmp-subject', 'Subject *', '<input class="input" id="cmp-subject" value="' + escAttr(prefill.subject || '') + '" required>') +
    fieldHtml('cmp-body', 'Body *', '<textarea class="input" id="cmp-body" rows="8" required>' + esc(prefill.body || '') + '</textarea>') +
    '<div id="cmp-error"></div>' +
    '<div class="row-actions" style="justify-content:flex-end"><button type="button" class="btn btn-secondary" id="cmp-draft">Save as draft</button>' +
    '<button type="submit" class="btn btn-primary">Send</button></div></form>', { wide: true });
  m.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
  const payload = function () {
    const split = function (v) { return v.split(',').map(function (s) { return s.trim(); }).filter(Boolean); };
    return {
      account_id: prefill.account_id || inboxState.accountId || undefined,
      to: split(document.getElementById('cmp-to').value),
      cc: split(document.getElementById('cmp-cc').value),
      subject: document.getElementById('cmp-subject').value,
      body: document.getElementById('cmp-body').value,
      in_reply_to: prefill.in_reply_to || undefined,
    };
  };
  m.querySelector('#cmp-draft').addEventListener('click', async function () {
    const btn = this;
    await withBusy(btn, async function () {
      try { await apiPost('/api/email/drafts', payload()); closeModal(); toast('Draft saved', 'success'); inboxState.tab = 'drafts'; if (parseHash().name === 'email') { emailState.tab = 'inbox'; } route(); }
      catch (e) { document.getElementById('cmp-error').innerHTML = errorPanel(e); }
    });
  });
  m.querySelector('#cmp-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    await withBusy(btn, async function () {
      try { await apiPost('/api/email/compose', Object.assign(payload(), { approved: true })); closeModal(); toast('Email sent', 'success'); route(); }
      catch (err) { document.getElementById('cmp-error').innerHTML = errorPanel(err); }
    });
  });
}
async function accountModal(existing) {
  const isEdit = !!existing;
  if (!OE.projects.length) await refreshProjects();
  const a = existing || {};
  const projectOptions = '<option value="">Global (not tied to a project)</option>' + OE.projects.map(function (p) {
    return '<option value="' + esc(p.id) + '"' + (String(p.id) === String(a.project_id) ? ' selected' : '') + '>' + esc(p.name) + '</option>';
  }).join('');
  const m = openModal('<div class="modal-head"><h3>' + (isEdit ? 'Edit email account' : 'Add email account') + '</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
    '<form id="acc-form">' +
    fieldHtml('acc-label', 'Label *', '<input class="input" id="acc-label" required placeholder="e.g. Outreach — Gmail" value="' + escAttr(a.label || '') + '">') +
    fieldHtml('acc-email', 'Email address *', '<input class="input" id="acc-email" type="email" required placeholder="you@company.com" value="' + escAttr(a.email_address || '') + '">') +
    '<div class="grid grid-2">' +
    fieldHtml('acc-smtp-host', 'SMTP host *', '<input class="input" id="acc-smtp-host" required placeholder="smtp.gmail.com" value="' + escAttr(a.smtp_host || '') + '">') +
    fieldHtml('acc-smtp-port', 'SMTP port *', '<input class="input" id="acc-smtp-port" type="number" value="' + escAttr(a.smtp_port || 587) + '" required>') +
    fieldHtml('acc-smtp-enc', 'SMTP encryption', '<select class="input" id="acc-smtp-enc"><option value="starttls">STARTTLS</option><option value="ssl">SSL/TLS</option><option value="none">None</option></select>') +
    fieldHtml('acc-imap-host', 'IMAP host *', '<input class="input" id="acc-imap-host" required placeholder="imap.gmail.com" value="' + escAttr(a.imap_host || '') + '">') +
    fieldHtml('acc-imap-port', 'IMAP port *', '<input class="input" id="acc-imap-port" type="number" value="' + escAttr(a.imap_port || 993) + '" required>') +
    fieldHtml('acc-imap-enc', 'IMAP encryption', '<select class="input" id="acc-imap-enc"><option value="ssl">SSL/TLS</option><option value="starttls">STARTTLS</option><option value="none">None</option></select>') +
    '</div>' +
    fieldHtml('acc-user', 'Username *', '<input class="input" id="acc-user" required autocomplete="username" value="' + escAttr(a.username || '') + '">') +
    fieldHtml('acc-pass', isEdit ? 'Password / app password' : 'Password / app password *', '<input class="input" id="acc-pass" type="password" ' + (isEdit ? '' : 'required ') + 'autocomplete="new-password">', isEdit ? 'Leave blank to keep the current password. Stored encrypted on this machine only.' : 'Stored encrypted on this machine only. For Gmail/Outlook use an app password.') +
    fieldHtml('acc-display', 'Display name', '<input class="input" id="acc-display" placeholder="e.g. Badar from VidPulse" value="' + escAttr(a.display_name || '') + '">', 'Shown as the sender name on outgoing mail.') +
    fieldHtml('acc-project', 'Project', '<select class="input" id="acc-project">' + projectOptions + '</select>', 'Tie this mailbox to one project, or leave it Global so any project can use it.') +
    '<label class="checkbox-row"><input type="checkbox" id="acc-default"' + (a.is_default ? ' checked' : '') + '> Make this the default sending account</label>' +
    '<div id="acc-error"></div><div id="acc-test-result"></div>' +
    '<div class="row-actions" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-secondary" data-close>Cancel</button><button type="button" class="btn btn-secondary" id="acc-test">Test connection</button><button class="btn btn-primary" type="submit">Save account</button></div></form>', { wide: true });
  if (a.smtp_encryption) document.getElementById('acc-smtp-enc').value = a.smtp_encryption;
  if (a.imap_encryption) document.getElementById('acc-imap-enc').value = a.imap_encryption;
  m.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
  const gatherAcc = function () {
    const projectVal = document.getElementById('acc-project').value;
    const body = {
      label: document.getElementById('acc-label').value.trim(),
      email_address: document.getElementById('acc-email').value.trim(),
      smtp_host: document.getElementById('acc-smtp-host').value.trim(),
      smtp_port: Number(document.getElementById('acc-smtp-port').value),
      smtp_encryption: document.getElementById('acc-smtp-enc').value,
      imap_host: document.getElementById('acc-imap-host').value.trim(),
      imap_port: Number(document.getElementById('acc-imap-port').value),
      imap_encryption: document.getElementById('acc-imap-enc').value,
      username: document.getElementById('acc-user').value.trim(),
      display_name: document.getElementById('acc-display').value.trim(),
      is_default: document.getElementById('acc-default').checked,
      project_id: projectVal ? Number(projectVal) : null,
    };
    const pass = document.getElementById('acc-pass').value;
    if (!isEdit || pass) body.password = pass;
    return body;
  };
  /* Test BEFORE saving: new accounts test the raw form config (both SMTP
     and IMAP); edits test the stored account, or the form override when a
     new password was typed. */
  m.querySelector('#acc-test').addEventListener('click', async function () {
    const btn = this;
    const out = document.getElementById('acc-test-result');
    await withBusy(btn, async function () {
      try {
        const body = gatherAcc();
        let r;
        if (isEdit && !body.password) r = await apiPost('/api/email/accounts/' + encodeURIComponent(a.id) + '/test', {});
        else if (isEdit) r = await apiPost('/api/email/accounts/' + encodeURIComponent(a.id) + '/test', body);
        else r = await apiPost('/api/email/accounts/test-config', body);
        const smtpOk = r && r.smtp && r.smtp.ok, imapOk = r && r.imap && r.imap.ok;
        out.innerHTML = '<div style="margin-top:10px">' +
          statusPill(smtpOk ? 'connected' : 'failed') + ' <span class="small">SMTP' + (smtpOk ? '' : ': ' + esc((r.smtp && r.smtp.error) || 'failed')) + '</span> ' +
          statusPill(imapOk ? 'connected' : 'failed') + ' <span class="small">IMAP' + (imapOk ? '' : ': ' + esc((r.imap && r.imap.error) || 'failed')) + '</span></div>';
      } catch (err) { out.innerHTML = errorPanel(err); }
    });
  });
  m.querySelector('#acc-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const body = gatherAcc();
    await withBusy(btn, async function () {
      try {
        if (isEdit) await apiSave('/api/email/accounts/' + encodeURIComponent(a.id), body);
        else await apiPost('/api/email/accounts', body);
        closeModal(); toast('Email account saved', 'success'); route();
      }
      catch (err) { document.getElementById('acc-error').innerHTML = errorPanel(err); }
    });
  });
}
async function renderInboxWorkspace() {
  const root = document.getElementById('email-body') || view();
  root.innerHTML = skeletonRows(6);
  let accounts = [], accErr = null;
  try { accounts = asArray(await apiGet('/api/email/accounts'), ['accounts', 'items']); } catch (e) { accErr = e; }
  if (accErr) { root.innerHTML = errorPanel(accErr, 'route()'); return; }
  if (!accounts.length) {
    root.innerHTML = emptyState('No email account connected', 'Add your mailbox with its SMTP (sending) and IMAP (reading) settings. Passwords are stored encrypted on this machine only.', '<button class="btn btn-primary" id="inbox-add-acc">Add email account</button>');
    document.getElementById('inbox-add-acc').addEventListener('click', function () { accountModal(null); });
    return;
  }
  if (!inboxState.accountId) { const d = accounts.find(function (a) { return a.is_default; }) || accounts[0]; inboxState.accountId = String(d.id); }
  if (!OE.projects.length) await refreshProjects();
  const mailParams = {};
  if (inboxState.accountId && inboxState.accountId !== 'all') mailParams.account_id = inboxState.accountId;
  if (inboxState.projectFilter) mailParams.project_id = inboxState.projectFilter;
  let folders = [], messages = [], drafts = [], threads = [];
  const settled = await Promise.allSettled([
    apiGet('/api/email/folders' + qs(mailParams)),
    inboxState.tab === 'drafts' ? apiGet('/api/email/drafts' + qs(mailParams)) : apiGet('/api/email/messages' + qs(Object.assign({}, mailParams, { folder: inboxState.folder, limit: 60 }))),
    apiGet('/api/email/threads' + qs(Object.assign({}, mailParams, { limit: 30 }))),
  ]);
  if (settled[0].status === 'fulfilled') folders = asArray(settled[0].value, ['folders', 'items']);
  if (settled[1].status === 'fulfilled') { if (inboxState.tab === 'drafts') drafts = asArray(settled[1].value, ['drafts', 'items']); else messages = asArray(settled[1].value, ['messages', 'items']); }
  if (settled[2].status === 'fulfilled') threads = asArray(settled[2].value, ['threads', 'items']);
  let selected = null, selErr = null;
  if (inboxState.messageId && inboxState.tab === 'mail') {
    try { selected = await apiGet('/api/email/messages/' + encodeURIComponent(inboxState.messageId)); if (selected && selected.message) selected = selected.message; }
    catch (e) { selErr = e; }
  }
  const folderName = function (f) { return typeof f === 'string' ? f : (f.name || f.folder || ''); };
  const folderCount = function (f) { return typeof f === 'object' ? (f.count !== undefined ? f.count : (f.total !== undefined ? f.total : (f.unread !== undefined ? f.unread : ''))) : ''; };
  const midList = inboxState.tab === 'drafts'
    ? (drafts.length ? drafts.map(function (d) {
        return '<div class="msg-row"><div class="msg-subject">' + esc(d.subject || '(no subject)') + '</div>' +
          '<div class="msg-snippet">To: ' + esc(asLines(d.to_addrs).join(', ') || (d.to_addrs || '')) + ' · ' + statusPill(d.status) + ' · by ' + esc(d.created_by || 'user') + '</div>' +
          '<div class="small" style="white-space:pre-wrap;margin-top:6px">' + esc(String(d.body || '').slice(0, 400)) + '</div>' +
          '<div class="row-actions" style="margin-top:8px">' +
          (d.status === 'draft' || d.status === 'pending_approval' ? '<button class="btn btn-primary btn-sm" data-draft-approve="' + esc(d.id) + '">Approve &amp; send</button><button class="btn btn-danger btn-sm" data-draft-reject="' + esc(d.id) + '">Reject</button>' : '') +
          (d.status === 'approved' ? '<button class="btn btn-primary btn-sm" data-draft-send="' + esc(d.id) + '">Send</button>' : '') + '</div></div>';
      }).join('') : '<div style="padding:16px" class="muted small">No drafts. Compose one, or let the agent draft replies from a thread.</div>')
    : (messages.length ? messages.map(function (msg) {
        return '<button class="msg-row' + (msg.is_read ? '' : ' unread') + (String(msg.id) === String(inboxState.messageId) ? ' active' : '') + '" data-msg="' + esc(msg.id) + '">' +
          '<div class="msg-subject">' + (msg.is_starred ? '★ ' : '') + esc(msg.subject || '(no subject)') + '</div>' +
          '<div class="msg-snippet">' + esc(msg.from_addr || '') + ' — ' + esc(msg.snippet || '') + '</div>' +
          '<div class="msg-snippet faint">' + fmtDate(msg.date) + (msg.ai_category ? ' · ' + esc(msg.ai_category) : '') + '</div></button>';
      }).join('') : '<div style="padding:16px" class="muted small">No messages in ' + esc(inboxState.folder) + ' yet. Press Sync on the account to pull mail.</div>');
  const projectNameFor = function (a) {
    if (a.project_id === null || a.project_id === undefined) return 'Global';
    const p = OE.projects.find(function (x) { return String(x.id) === String(a.project_id); });
    return p ? p.name : ('Project #' + a.project_id);
  };
  root.innerHTML = '<div class="toolbar"><label for="inbox-project-filter" style="font-weight:600;color:var(--text)">Project</label>' +
    '<select class="input" id="inbox-project-filter" style="max-width:280px;min-height:38px"><option value="">All mail</option>' +
    OE.projects.map(function (p) { return '<option value="' + esc(p.id) + '"' + (inboxState.projectFilter === String(p.id) ? ' selected' : '') + '>' + esc(p.name) + '</option>'; }).join('') + '</select>' +
    (inboxState.projectFilter ? '<span class="small muted">Folders and messages are filtered to this project.</span>' : '') + '</div>' +
    '<div class="card" style="margin-bottom:16px"><div class="section-head"><h3>Email accounts</h3><div class="spacer"></div><button class="btn btn-secondary btn-sm" id="inbox-add-acc-2">Add account</button></div>' +
    accounts.map(function (a) {
      return '<div class="list-row"><div style="flex:1"><strong>' + esc(a.label || a.email_address) + '</strong> <span class="mono small muted">' + esc(a.email_address) + '</span>' +
        (a.is_default ? ' <span class="pill info">default</span>' : '') + '<div class="small muted">SMTP ' + esc(a.smtp_host) + ':' + esc(a.smtp_port) + ' · IMAP ' + esc(a.imap_host) + ':' + esc(a.imap_port) + ' · Project: ' + esc(projectNameFor(a)) + '</div></div>' +
        '<div class="row-actions"><button class="btn btn-secondary btn-sm" data-test-acc="' + esc(a.id) + '">Test connection</button>' +
        '<button class="btn btn-secondary btn-sm" data-sync-acc="' + esc(a.id) + '">Sync</button>' +
        '<button class="btn btn-secondary btn-sm" data-edit-acc="' + esc(a.id) + '">Edit</button>' +
        '<button class="btn ' + (String(a.id) === inboxState.accountId ? 'btn-primary' : 'btn-secondary') + ' btn-sm" data-use-acc="' + esc(a.id) + '">' + (String(a.id) === inboxState.accountId ? 'In use' : 'Use') + '</button></div></div>';
    }).join('') + '<div id="acc-action-result"></div></div>' +
    '<div class="tabs"><button class="tab' + (inboxState.tab === 'mail' ? ' active' : '') + '" data-itab="mail">Mail</button>' +
    '<button class="tab' + (inboxState.tab === 'drafts' ? ' active' : '') + '" data-itab="drafts">Drafts &amp; approvals</button></div>' +
    '<div class="inbox-layout"><div class="inbox-col"><div class="inbox-col-head"><span class="micro-label">Folders</span></div>' +
    (folders.length ? folders.map(function (f) {
      const n = folderName(f);
      return '<button class="folder-row' + (n === inboxState.folder ? ' active' : '') + '" data-folder="' + escAttr(n) + '">' + esc(n) + (folderCount(f) !== '' ? ' <span class="faint">(' + esc(folderCount(f)) + ')</span>' : '') + '</button>';
    }).join('') : '<button class="folder-row' + (inboxState.folder === 'INBOX' ? ' active' : '') + '" data-folder="INBOX">INBOX</button>') +
    (threads.length ? '<div class="inbox-col-head" style="border-top:1px solid var(--border)"><span class="micro-label">Threads (' + threads.length + ')</span></div>' + threads.slice(0, 12).map(function (t) {
      return '<div class="folder-row"><div class="msg-subject">' + esc(t.subject || '(thread)') + '</div><div class="msg-snippet">' + fmtNum(t.count || t.message_count || '') + ' message(s) · ' + fmtDate(t.last_at || t.date) + '</div></div>';
    }).join('') : '') +
    '</div><div class="inbox-col"><div class="inbox-col-head"><span class="micro-label">' + (inboxState.tab === 'drafts' ? 'Drafts' : esc(inboxState.folder)) + '</span></div>' + midList + '</div>' +
    '<div class="reading-pane" id="reading-pane">' +
    (inboxState.tab === 'drafts' ? '<p class="muted">Select “Approve” on a draft to mark it ready, then Send. Agent-created drafts arrive as pending approval — they never send on their own.</p>'
      : selErr ? errorPanel(selErr)
      : selected
        ? '<h3>' + esc(selected.subject || '(no subject)') + '</h3>' +
          '<div class="small muted" style="margin:6px 0 12px">From <span class="mono">' + esc(selected.from_addr || '') + '</span> · To <span class="mono">' + esc(asLines(selected.to_addrs).join(', ') || selected.to_addrs || '') + '</span> · ' + fmtDate(selected.date) + '</div>' +
          '<div class="row-actions" style="margin-bottom:12px"><button class="btn btn-secondary btn-sm" id="ai-summary">AI Summary</button>' +
          '<button class="btn btn-secondary btn-sm" id="ai-reply">AI Reply Draft</button>' +
          '<button class="btn btn-secondary btn-sm" id="ai-extract">Extract</button>' +
          '<button class="btn btn-ghost btn-sm" id="msg-reply">Reply</button></div>' +
          '<div id="ai-output">' + (selected.ai_summary ? '<div class="card" style="margin-bottom:12px"><div class="micro-label">AI summary</div><div class="small">' + nl2br(selected.ai_summary) + '</div></div>' : '') + '</div>' +
          '<div class="thread-msg"><div class="small" style="white-space:pre-wrap;overflow-wrap:anywhere">' + esc(selected.body_text || selected.snippet || '(no plain-text body)') + '</div></div>'
        : '<p class="muted">Select a message to read it here. AI Summary, AI Reply Draft and Extract run on the open message.</p>') +
    '</div></div>';
  const inboxComposeBtn = document.getElementById('inbox-compose');
  if (inboxComposeBtn) inboxComposeBtn.addEventListener('click', function () { composeModal({}); });
  document.getElementById('inbox-add-acc-2').addEventListener('click', function () { accountModal(null); });
  const projFilter = document.getElementById('inbox-project-filter');
  if (projFilter) projFilter.addEventListener('change', function () { inboxState.projectFilter = this.value; inboxState.messageId = null; route(); });
  root.querySelectorAll('[data-edit-acc]').forEach(function (b) {
    b.addEventListener('click', function () {
      const acct = accounts.find(function (x) { return String(x.id) === b.dataset.editAcc; });
      if (acct) accountModal(acct);
    });
  });
  root.querySelectorAll('[data-itab]').forEach(function (b) { b.addEventListener('click', function () { inboxState.tab = b.dataset.itab; route(); }); });
  root.querySelectorAll('[data-folder]').forEach(function (b) { b.addEventListener('click', function () { inboxState.folder = b.dataset.folder; inboxState.messageId = null; inboxState.tab = 'mail'; route(); }); });
  root.querySelectorAll('[data-msg]').forEach(function (b) { b.addEventListener('click', function () { inboxState.messageId = b.dataset.msg; route(); }); });
  root.querySelectorAll('[data-use-acc]').forEach(function (b) { b.addEventListener('click', function () { inboxState.accountId = b.dataset.useAcc; inboxState.messageId = null; route(); }); });
  root.querySelectorAll('[data-test-acc]').forEach(function (b) {
    b.addEventListener('click', async function () {
      await withBusy(b, async function () {
        try { const r = await apiPost('/api/email/accounts/' + b.dataset.testAcc + '/test', {}); document.getElementById('acc-action-result').innerHTML = '<div class="pill success" style="margin-top:10px">Connection OK' + (r && r.message ? ': ' + esc(r.message) : '') + '</div>'; }
        catch (e) { document.getElementById('acc-action-result').innerHTML = errorPanel(e); }
      });
    });
  });
  root.querySelectorAll('[data-sync-acc]').forEach(function (b) {
    b.addEventListener('click', async function () {
      await withBusy(b, async function () {
        try { const r = await apiPost('/api/email/accounts/' + b.dataset.syncAcc + '/sync', {}); toast('Sync complete' + (r && r.synced !== undefined ? ': ' + r.synced + ' message(s)' : ''), 'success'); route(); }
        catch (e) { document.getElementById('acc-action-result').innerHTML = errorPanel(e); }
      });
    });
  });
  const draftAction = function (attr, suffix, msg) {
    root.querySelectorAll('[' + attr + ']').forEach(function (b) {
      b.addEventListener('click', async function () {
        await withBusy(b, async function () {
          try { await apiPost('/api/email/drafts/' + b.getAttribute(attr) + '/' + suffix, {}); toast(msg, 'success'); route(); }
          catch (e) { toast(msg + ' failed: ' + e.message, 'error'); }
        });
      });
    });
  };
  draftAction('data-draft-approve', 'approve', 'Draft approved & sent');
  draftAction('data-draft-reject', 'reject', 'Draft rejected');
  draftAction('data-draft-send', 'send', 'Draft sent');
  if (selected) {
    const aiRun = async function (btn, suffix, render) {
      await withBusy(btn, async function () {
        try {
          const r = await apiPost('/api/email/messages/' + encodeURIComponent(selected.id) + '/' + suffix, {});
          render(r || {});
        } catch (e) { document.getElementById('ai-output').innerHTML = errorPanel(e); }
      });
    };
    const sb = document.getElementById('ai-summary');
    if (sb) sb.addEventListener('click', function () {
      aiRun(sb, 'summarize', function (r) {
        document.getElementById('ai-output').innerHTML = '<div class="card" style="margin-bottom:12px"><div class="micro-label">AI summary' + (r.category ? ' · ' + esc(r.category) : '') + '</div><div class="small">' + nl2br(r.summary || r.ai_summary || JSON.stringify(r)) + '</div></div>';
      });
    });
    const rb = document.getElementById('ai-reply');
    if (rb) rb.addEventListener('click', function () {
      aiRun(rb, 'draft-reply', function (r) {
        const draftId = r.draft_id || (r.draft && r.draft.id);
        document.getElementById('ai-output').innerHTML = '<div class="card" style="margin-bottom:12px"><div class="micro-label">AI reply draft' + (draftId ? ' · saved as draft #' + esc(draftId) + ' (pending approval)' : '') + '</div><div class="small" style="white-space:pre-wrap">' + esc(r.body || r.draft_body || (r.draft && r.draft.body) || JSON.stringify(r)) + '</div>' +
          '<div class="row-actions" style="margin-top:8px"><button class="btn btn-secondary btn-sm" id="ai-use-draft">Use in composer</button></div></div>';
        const use = document.getElementById('ai-use-draft');
        if (use) use.addEventListener('click', function () {
          composeModal({ to: selected.from_addr || '', subject: 'Re: ' + (selected.subject || ''), body: r.body || r.draft_body || '', in_reply_to: selected.message_id || selected.id });
        });
      });
    });
    const xb = document.getElementById('ai-extract');
    if (xb) xb.addEventListener('click', function () {
      aiRun(xb, 'extract', function (r) {
        document.getElementById('ai-output').innerHTML = '<div class="card" style="margin-bottom:12px"><div class="micro-label">Extracted</div><pre class="code">' + esc(JSON.stringify(r.extracted || r, null, 2)) + '</pre></div>';
      });
    });
    const rp = document.getElementById('msg-reply');
    if (rp) rp.addEventListener('click', function () {
      composeModal({ to: selected.from_addr || '', subject: 'Re: ' + (selected.subject || ''), in_reply_to: selected.message_id || selected.id });
    });
  }
};

/* ---------- Email (top-level section: Accounts / Inbox / Compose & Sent / Email Settings) ---------- */
ROUTES.inbox = async function () { emailState.tab = 'inbox'; location.hash = '#/email'; };

function emailProjectName(a) {
  if (a.project_id === null || a.project_id === undefined) return 'Global';
  const p = OE.projects.find(function (x) { return String(x.id) === String(a.project_id); });
  return p ? p.name : ('Project #' + a.project_id);
}
function emailTestPill(a) {
  if (a.last_test_ok === 1 || a.last_test_ok === true) return statusPill('connected');
  if (a.last_test_ok === 0 || a.last_test_ok === false) return statusPill('failed');
  return '<span class="pill">not tested</span>';
}

ROUTES.email = async function () {
  setTitle('Email');
  const tab = emailState.tab || 'accounts';
  const tabs = [['accounts', 'Accounts'], ['inbox', 'Inbox'], ['compose', 'Compose & Sent'], ['settings', 'Email Settings']];
  view().innerHTML = pageHead('Email', 'Your mailboxes, inbox, sending and per-account settings — everything email lives in this one section.',
    tab === 'inbox' ? '<button class="btn btn-primary" id="inbox-compose">Compose</button>' : '') +
    '<div class="tabs">' + tabs.map(function (t) {
      return '<button class="tab' + (tab === t[0] ? ' active' : '') + '" data-etab="' + t[0] + '">' + t[1] + '</button>';
    }).join('') + '</div><div id="email-tab-body">' + skeletonRows(5) + '</div>';
  view().querySelectorAll('[data-etab]').forEach(function (b) {
    b.addEventListener('click', function () { emailState.tab = b.dataset.etab; route(); });
  });
  if (tab === 'inbox') {
    const body = document.getElementById('email-tab-body');
    let accounts = [];
    try { accounts = asArray(await apiGet('/api/email/accounts'), ['accounts', 'items']); } catch (e) { /* workspace renders the error */ }
    body.innerHTML = '<div class="toolbar"><label for="email-acct-switch" style="font-weight:600;color:var(--text)">Mailbox</label>' +
      '<select class="input" id="email-acct-switch" style="max-width:300px;min-height:38px"><option value="all"' + (inboxState.accountId === 'all' ? ' selected' : '') + '>All accounts</option>' +
      accounts.map(function (a) { return '<option value="' + esc(a.id) + '"' + (String(inboxState.accountId) === String(a.id) ? ' selected' : '') + '>' + esc(a.label || a.email_address) + '</option>'; }).join('') + '</select>' +
      '<span class="small muted">Folders, search and the project filter work across the selected mailbox.</span></div>' +
      '<div id="email-body"></div>';
    document.getElementById('email-acct-switch').addEventListener('change', function () { inboxState.accountId = this.value; inboxState.messageId = null; route(); });
    await renderInboxWorkspace();
    return;
  }
  if (tab === 'accounts') { await renderEmailAccounts(); return; }
  if (tab === 'compose') { await renderEmailCompose(); return; }
  await renderEmailSettings();
};

async function renderEmailAccounts() {
  const body = document.getElementById('email-tab-body');
  if (!OE.projects.length) await refreshProjects();
  let accounts = [], err = null;
  try { accounts = asArray(await apiGet('/api/email/accounts'), ['accounts', 'items']); } catch (e) { err = e; }
  if (err) { body.innerHTML = errorPanel(err, 'route()'); return; }
  body.innerHTML =
    '<div class="toolbar"><span class="small muted">Add as many mailboxes as you like — each is tested, synced and bound to projects independently.</span><div class="spacer"></div><button class="btn btn-primary" id="email-add-acc">Add account</button></div>' +
    (accounts.length ? '<div class="grid grid-2">' + accounts.map(function (a) {
      return '<div class="card prov-card"><div class="prov-head"><div style="flex:1;min-width:0"><div class="prov-name">' + esc(a.label || a.email_address) + '</div>' +
        '<div class="small muted mono">' + esc(a.email_address) + '</div></div>' + emailTestPill(a) + '</div>' +
        '<div class="row-actions">' + (a.is_default ? '<span class="pill info">default</span>' : '') +
        '<span class="pill">Project: ' + esc(emailProjectName(a)) + '</span>' +
        '<span class="pill">' + (a.sync_enabled === 0 || a.sync_enabled === false ? 'sync off' : 'sync on') + '</span></div>' +
        '<div class="small muted">SMTP ' + esc(a.smtp_host) + ':' + esc(a.smtp_port) + ' · IMAP ' + esc(a.imap_host) + ':' + esc(a.imap_port) +
        '<br>Last sync: ' + (a.last_sync_at ? fmtDate(a.last_sync_at) : 'never') + (a.last_test_at ? ' · Last test: ' + fmtDate(a.last_test_at) : '') +
        (a.last_error ? '<br><span style="color:var(--danger)">Last error: ' + esc(a.last_error) + '</span>' : '') + '</div>' +
        '<div class="prov-actions"><button class="btn btn-secondary btn-sm" data-etest="' + esc(a.id) + '">Test</button>' +
        '<button class="btn btn-secondary btn-sm" data-esync="' + esc(a.id) + '">Sync</button>' +
        '<button class="btn btn-secondary btn-sm" data-eedit="' + esc(a.id) + '">Edit</button>' +
        '<button class="btn btn-secondary btn-sm" data-eopen="' + esc(a.id) + '">Open in Inbox</button>' +
        '<button class="btn btn-ghost btn-sm" data-edel="' + esc(a.id) + '">Delete</button></div>' +
        '<div data-eresult="' + esc(a.id) + '"></div></div>';
    }).join('') + '</div>'
    : emptyState('No email account connected', 'Add your first mailbox with its SMTP (sending) and IMAP (reading) settings. Passwords are stored encrypted on this machine only.', '<button class="btn btn-primary" id="email-add-acc-2">Add email account</button>'));
  const addBtn = document.getElementById('email-add-acc') || document.getElementById('email-add-acc-2');
  if (addBtn) addBtn.addEventListener('click', function () { accountModal(null); });
  const resultFor = function (id) { return body.querySelector('[data-eresult="' + id + '"]'); };
  body.querySelectorAll('[data-eedit]').forEach(function (b) {
    b.addEventListener('click', function () {
      const acct = accounts.find(function (x) { return String(x.id) === b.dataset.eedit; });
      if (acct) accountModal(acct);
    });
  });
  body.querySelectorAll('[data-eopen]').forEach(function (b) {
    b.addEventListener('click', function () { inboxState.accountId = b.dataset.eopen; inboxState.messageId = null; emailState.tab = 'inbox'; route(); });
  });
  body.querySelectorAll('[data-etest]').forEach(function (b) {
    b.addEventListener('click', async function () {
      await withBusy(b, async function () {
        try {
          const r = await apiPost('/api/email/accounts/' + b.dataset.etest + '/test', {});
          const ok = r && r.smtp && r.smtp.ok && r.imap && r.imap.ok;
          resultFor(b.dataset.etest).innerHTML = '<div class="small" style="color:var(--' + (ok ? 'success' : 'danger') + ')">SMTP: ' + (r.smtp.ok ? 'OK' : esc(r.smtp.error || 'failed')) + ' · IMAP: ' + (r.imap.ok ? 'OK' : esc(r.imap.error || 'failed')) + '</div>';
          if (ok) route();
        } catch (e) { resultFor(b.dataset.etest).innerHTML = errorPanel(e); }
      });
    });
  });
  body.querySelectorAll('[data-esync]').forEach(function (b) {
    b.addEventListener('click', async function () {
      await withBusy(b, async function () {
        try { const r = await apiPost('/api/email/accounts/' + b.dataset.esync + '/sync', {}); toast('Sync complete' + (r && r.imported !== undefined ? ': ' + r.imported + ' new' : ''), 'success'); route(); }
        catch (e) { resultFor(b.dataset.esync).innerHTML = errorPanel(e); }
      });
    });
  });
  body.querySelectorAll('[data-edel]').forEach(function (b) {
    b.addEventListener('click', async function () {
      const acct = accounts.find(function (x) { return String(x.id) === b.dataset.edel; });
      if (!(await confirmModal('Delete this email account?', 'Removes ' + (acct ? acct.email_address : 'the account') + ' and its synced mail from this machine. The mailbox itself is untouched.', 'Delete account'))) return;
      try { await apiDel('/api/email/accounts/' + b.dataset.edel); toast('Account deleted', 'success'); route(); }
      catch (e) { resultFor(b.dataset.edel).innerHTML = errorPanel(e); }
    });
  });
}

async function renderEmailCompose() {
  const body = document.getElementById('email-tab-body');
  let accounts = [], err = null;
  try { accounts = asArray(await apiGet('/api/email/accounts'), ['accounts', 'items']); } catch (e) { err = e; }
  if (err) { body.innerHTML = errorPanel(err, 'route()'); return; }
  if (!accounts.length) {
    body.innerHTML = emptyState('No email account connected', 'Connect a mailbox first — then you can compose and send from any of your accounts here.', '<button class="btn btn-primary" id="email-compose-add">Add email account</button>');
    document.getElementById('email-compose-add').addEventListener('click', function () { accountModal(null); });
    return;
  }
  const cs = emailState.compose;
  if (!cs.accountId || !accounts.some(function (a) { return String(a.id) === String(cs.accountId); })) {
    const d = accounts.find(function (a) { return a.is_default; }) || accounts[0];
    cs.accountId = String(d.id);
  }
  const acct = accounts.find(function (a) { return String(a.id) === String(cs.accountId); });
  let sent = [];
  try { sent = asArray(await apiGet('/api/email/messages' + qs({ account_id: cs.accountId, folder: 'Sent', limit: 20 })), ['messages', 'items']); } catch (e) { /* sent list is a bonus */ }
  body.innerHTML =
    '<div class="split-2fr1fr"><div class="form-card"><h3 style="margin-bottom:12px">Compose</h3>' +
    fieldHtml('cmp2-account', 'Send from', '<select class="input" id="cmp2-account">' + accounts.map(function (a) {
      return '<option value="' + esc(a.id) + '"' + (String(a.id) === String(cs.accountId) ? ' selected' : '') + '>' + esc(a.label || a.email_address) + ' &lt;' + esc(a.email_address) + '&gt;</option>';
    }).join('') + '</select>', 'Direct compose sends from the selected account immediately. Agent mail still goes through approval.') +
    fieldHtml('cmp2-to', 'To *', '<input class="input" id="cmp2-to" type="text" placeholder="name@company.com, other@company.com" value="' + escAttr(cs.to) + '">') +
    fieldHtml('cmp2-cc', 'Cc', '<input class="input" id="cmp2-cc" type="text" value="' + escAttr(cs.cc) + '">') +
    fieldHtml('cmp2-subject', 'Subject *', '<input class="input" id="cmp2-subject" value="' + escAttr(cs.subject) + '">') +
    fieldHtml('cmp2-body', 'Body *', '<textarea class="input" id="cmp2-body" rows="9">' + esc(cs.body || (acct && acct.signature ? '\n\n--\n' + acct.signature : '')) + '</textarea>') +
    '<div id="cmp2-error"></div>' +
    '<div class="row-actions" style="justify-content:flex-end"><button class="btn btn-secondary" id="cmp2-draft">Save as draft</button>' +
    '<button class="btn btn-primary" id="cmp2-send">Send</button></div></div>' +
    '<div class="card"><div class="micro-label" style="margin-bottom:8px">Sent (this account)</div>' +
    (sent.length ? sent.map(function (m) {
      return '<div class="list-row"><div style="flex:1;min-width:0"><div class="msg-subject">' + esc(m.subject || '(no subject)') + '</div>' +
        '<div class="msg-snippet">To ' + esc(asLines(m.to_addrs).join(', ') || m.to_addrs || '') + ' · ' + fmtDate(m.date) + '</div></div></div>';
    }).join('') : '<p class="small muted">Nothing sent from this account yet — sent mail appears here after a sync.</p>') +
    '</div></div>';
  const grab = function () {
    cs.to = document.getElementById('cmp2-to').value;
    cs.cc = document.getElementById('cmp2-cc').value;
    cs.subject = document.getElementById('cmp2-subject').value;
    cs.body = document.getElementById('cmp2-body').value;
    const split = function (v) { return v.split(',').map(function (s) { return s.trim(); }).filter(Boolean); };
    return { account_id: Number(cs.accountId), to: split(cs.to), cc: split(cs.cc), subject: cs.subject, body: cs.body };
  };
  document.getElementById('cmp2-account').addEventListener('change', function () { grab(); cs.accountId = this.value; route(); });
  document.getElementById('cmp2-send').addEventListener('click', async function () {
    const btn = this;
    await withBusy(btn, async function () {
      try {
        await apiPost('/api/email/compose', Object.assign(grab(), { approved: true }));
        emailState.compose = { accountId: cs.accountId, to: '', cc: '', subject: '', body: '' };
        toast('Email sent', 'success'); route();
      } catch (e) { document.getElementById('cmp2-error').innerHTML = errorPanel(e); }
    });
  });
  document.getElementById('cmp2-draft').addEventListener('click', async function () {
    const btn = this;
    await withBusy(btn, async function () {
      try { await apiPost('/api/email/drafts', grab()); toast('Draft saved — find it in Inbox → Drafts', 'success'); }
      catch (e) { document.getElementById('cmp2-error').innerHTML = errorPanel(e); }
    });
  });
}

async function renderEmailSettings() {
  const body = document.getElementById('email-tab-body');
  if (!OE.projects.length) await refreshProjects();
  let accounts = [], prefs = { ai_summaries: true, ai_drafts: true, ai_classification: true }, err = null;
  try {
    accounts = asArray(await apiGet('/api/email/accounts'), ['accounts', 'items']);
    const pr = await apiGet('/api/email/prefs');
    if (pr && pr.prefs) prefs = pr.prefs;
  } catch (e) { err = e; }
  if (err) { body.innerHTML = errorPanel(err, 'route()'); return; }
  const prefRow = function (id, label, sub, checked) {
    return '<div class="switch-row"><span><strong>' + label + '</strong><div class="small muted">' + sub + '</div></span>' +
      '<input type="checkbox" id="' + id + '"' + (checked ? ' checked' : '') + ' style="width:20px;height:20px;accent-color:var(--accent)"></div>';
  };
  body.innerHTML =
    '<div class="form-card section" style="max-width:680px"><h3 style="margin-bottom:6px">Global email preferences</h3>' +
    '<p class="small muted">These apply to every account. Turning one off disables that AI action on the server too, not just in this page.</p>' +
    prefRow('ep-summaries', 'AI summaries', 'Agents may summarise threads in the inbox.', prefs.ai_summaries) +
    prefRow('ep-drafts', 'AI reply drafts', 'Agents may draft replies (always approval-gated before sending).', prefs.ai_drafts) +
    prefRow('ep-classify', 'Reply classification', 'Incoming replies are classified (interested, objection, …).', prefs.ai_classification) +
    '<div id="ep-error"></div><button class="btn btn-primary btn-sm" id="ep-save" style="margin-top:10px">Save preferences</button></div>' +
    '<h3 style="margin:18px 0 10px">Per-account settings</h3>' +
    (accounts.length ? '<div class="grid grid-2">' + accounts.map(function (a) {
      return '<form class="form-card" data-acctform="' + esc(a.id) + '"><h3 style="margin-bottom:4px">' + esc(a.label || a.email_address) + '</h3>' +
        '<div class="small muted" style="margin-bottom:12px">' + esc(a.email_address) + ' · Last sync: ' + (a.last_sync_at ? fmtDate(a.last_sync_at) : 'never') + (a.last_error ? ' · <span style="color:var(--danger)">' + esc(a.last_error) + '</span>' : '') + '</div>' +
        fieldHtml('as-display-' + a.id, 'Display name', '<input class="input" data-f="display_name" value="' + escAttr(a.display_name || '') + '">') +
        fieldHtml('as-sig-' + a.id, 'Signature', '<textarea class="input" data-f="signature" rows="3">' + esc(a.signature || '') + '</textarea>', 'Appended to mail you compose from this account.') +
        fieldHtml('as-interval-' + a.id, 'Sync every (minutes)', '<input class="input" data-f="sync_interval_minutes" type="number" min="1" value="' + escAttr(a.sync_interval_minutes || 15) + '">') +
        fieldHtml('as-project-' + a.id, 'Bound project', '<select class="input" data-f="project_id"><option value="">Global</option>' + OE.projects.map(function (p) {
          return '<option value="' + esc(p.id) + '"' + (String(p.id) === String(a.project_id) ? ' selected' : '') + '>' + esc(p.name) + '</option>';
        }).join('') + '</select>') +
        '<div class="switch-row"><span><strong>Sync enabled</strong><div class="small muted">When off, this account never syncs.</div></span><input type="checkbox" data-f="sync_enabled"' + (a.sync_enabled === 0 || a.sync_enabled === false ? '' : ' checked') + ' style="width:20px;height:20px;accent-color:var(--accent)"></div>' +
        '<div class="switch-row"><span><strong>Default account</strong><div class="small muted">Used when no project account applies.</div></span><input type="checkbox" data-f="is_default"' + (a.is_default ? ' checked' : '') + ' style="width:20px;height:20px;accent-color:var(--accent)"></div>' +
        '<div data-asresult="' + esc(a.id) + '"></div>' +
        '<button class="btn btn-primary btn-sm" type="submit" style="margin-top:8px">Save account settings</button></form>';
    }).join('') + '</div>'
    : emptyState('No email account connected', 'Add a mailbox in the Accounts tab — its settings will appear here, separate from every other account.', ''));
  document.getElementById('ep-save').addEventListener('click', async function () {
    const btn = this;
    await withBusy(btn, async function () {
      try {
        await apiSave('/api/settings/general', { data: { email_prefs: {
          ai_summaries: document.getElementById('ep-summaries').checked,
          ai_drafts: document.getElementById('ep-drafts').checked,
          ai_classification: document.getElementById('ep-classify').checked,
        } } });
        toast('Email preferences saved', 'success');
      } catch (e) { document.getElementById('ep-error').innerHTML = errorPanel(e); }
    });
  });
  body.querySelectorAll('[data-acctform]').forEach(function (form) {
    form.addEventListener('submit', async function (e) {
      e.preventDefault();
      const id = form.dataset.acctform;
      const btn = form.querySelector('button[type="submit"]');
      const get = function (f) { return form.querySelector('[data-f="' + f + '"]'); };
      const projectVal = get('project_id').value;
      const payload = {
        display_name: get('display_name').value.trim(),
        signature: get('signature').value,
        sync_interval_minutes: Number(get('sync_interval_minutes').value) || 15,
        sync_enabled: get('sync_enabled').checked,
        is_default: get('is_default').checked,
        project_id: projectVal ? Number(projectVal) : null,
      };
      await withBusy(btn, async function () {
        try {
          await apiSave('/api/email/accounts/' + encodeURIComponent(id), payload);
          toast('Account settings saved', 'success'); route();
        } catch (err2) { form.querySelector('[data-asresult]').innerHTML = errorPanel(err2); }
      });
    });
  });
}

/* ---------- Websites ---------- */
ROUTES.websites = async function () {
  /* Flow-1: Websites moved into Project Detail -> Step 1 -> Knowledge &
     Pages. This stub only guards stale in-app links; hash deep links are
     redirected in route(). */
  location.hash = '#/projects';
};

/* ---------- Memory + Contacts ---------- */
const memoryState = { scope: '', q: '', tab: 'memories' };
ROUTES.memory = async function () {
  setTitle('Memory');
  view().innerHTML = pageHead('Memory', 'What the agents remember — searchable, scoped, and deletable.') + skeletonRows(5);
  const scopes = ['', 'global', 'project', 'agent', 'user'];
  let head = pageHead('Memory', 'What the agents remember — searchable, scoped, and deletable.') +
    '<div class="tabs"><button class="tab' + (memoryState.tab === 'memories' ? ' active' : '') + '" data-mtab="memories">Memories</button>' +
    '<button class="tab' + (memoryState.tab === 'contacts' ? ' active' : '') + '" data-mtab="contacts">Contacts</button></div>';
  if (memoryState.tab === 'contacts') {
    let contacts = [], err = null;
    try { contacts = asArray(await apiGet('/api/contacts'), ['contacts', 'items']); } catch (e) { err = e; }
    view().innerHTML = head +
      '<form id="ct-form" class="card" style="margin-bottom:16px"><div class="grid grid-3">' +
      fieldHtml('ct-name', 'Name *', '<input class="input" id="ct-name" required>') +
      fieldHtml('ct-email', 'Email', '<input class="input" id="ct-email" type="email">') +
      fieldHtml('ct-company', 'Company', '<input class="input" id="ct-company">') +
      fieldHtml('ct-role', 'Role', '<input class="input" id="ct-role">') +
      fieldHtml('ct-notes', 'Notes', '<input class="input" id="ct-notes">') +
      '<div class="field" style="display:flex;align-items:flex-end"><button class="btn btn-primary" type="submit">Add contact</button></div>' +
      '</div><div id="ct-error"></div></form>' +
      (err ? errorPanel(err, 'route()')
        : contacts.length
          ? '<div class="table-wrap"><table class="data"><thead><tr><th>Name</th><th>Email</th><th>Company</th><th>Role</th><th>Notes</th><th></th></tr></thead><tbody>' +
            contacts.map(function (c) {
              return '<tr><td><strong>' + esc(c.name) + '</strong></td><td class="mono">' + esc(c.email || '—') + '</td><td>' + esc(c.company || '—') + '</td><td>' + esc(c.role || '—') + '</td><td class="muted">' + esc(c.notes || '') + '</td>' +
                '<td><button class="btn btn-danger btn-sm" data-delct="' + esc(c.id) + '">Delete</button></td></tr>';
            }).join('') + '</tbody></table></div>'
          : emptyState('No contacts yet', 'Contacts the agents should remember — add one above, or they are created as leads and replies come in.', ''));
    view().querySelectorAll('[data-mtab]').forEach(function (b) { b.addEventListener('click', function () { memoryState.tab = b.dataset.mtab; route(); }); });
    document.getElementById('ct-form').addEventListener('submit', async function (e) {
      e.preventDefault();
      const btn = e.target.querySelector('button[type="submit"]');
      const body = { name: document.getElementById('ct-name').value.trim(), email: document.getElementById('ct-email').value.trim(), company: document.getElementById('ct-company').value.trim(), role: document.getElementById('ct-role').value.trim(), notes: document.getElementById('ct-notes').value.trim() };
      await withBusy(btn, async function () {
        try { await apiPost('/api/contacts', body); toast('Contact added', 'success'); route(); }
        catch (err2) { document.getElementById('ct-error').innerHTML = errorPanel(err2); }
      });
    });
    view().querySelectorAll('[data-delct]').forEach(function (b) {
      b.addEventListener('click', async function () {
        if (!(await confirmModal('Delete this contact?', 'This removes the contact from agent memory.', 'Delete'))) return;
        try { await apiDel('/api/contacts/' + b.dataset.delct); toast('Contact deleted', 'success'); route(); }
        catch (e) { toast('Delete failed: ' + e.message, 'error'); }
      });
    });
    return;
  }
  let memories = [], err = null;
  try { memories = asArray(await apiGet('/api/memory' + qs({ scope: memoryState.scope, q: memoryState.q, limit: 100 })), ['memories', 'items']); }
  catch (e) { err = e; }
  view().innerHTML = head +
    '<div class="toolbar">' + scopes.map(function (s) {
      return '<button class="btn btn-secondary btn-sm filter-chip" data-scope="' + s + '" aria-pressed="' + (memoryState.scope === s) + '">' + (s || 'All scopes') + '</button>';
    }).join('') +
    '<input class="input search-box" id="mem-q" type="search" placeholder="Search memory (full-text)…" value="' + escAttr(memoryState.q) + '" aria-label="Search memory">' +
    '<button class="btn btn-secondary" id="mem-search">Search</button><div class="spacer"></div>' +
    '<button class="btn btn-secondary" id="mem-summarize">Summarize scope</button></div>' +
    '<div id="mem-summary"></div>' +
    '<form id="mem-form" class="card" style="margin-bottom:16px"><div class="grid grid-3">' +
    fieldHtml('mem-scope', 'Scope', '<select class="input" id="mem-scope"><option value="global">global</option><option value="project">project</option><option value="agent">agent</option><option value="user">user</option></select>') +
    fieldHtml('mem-kind', 'Kind', '<input class="input" id="mem-kind" placeholder="e.g. fact, preference, icp">') +
    fieldHtml('mem-title', 'Title *', '<input class="input" id="mem-title" required>') +
    '</div>' +
    fieldHtml('mem-content', 'Content *', '<textarea class="input" id="mem-content" rows="3" required></textarea>', 'Stored locally with full-text search; duplicates are de-duped automatically.') +
    '<div id="mem-error"></div><button class="btn btn-primary" type="submit">Add memory</button></form>' +
    (err ? errorPanel(err, 'route()')
      : memories.length
        ? memories.map(function (mm) {
            return '<div class="card" style="margin-bottom:10px"><div class="section-head"><div><strong style="color:var(--text)">' + esc(mm.title || '(untitled)') + '</strong>' +
              ' <span class="pill info">' + esc(mm.scope || 'global') + '</span>' + (mm.kind ? ' <span class="pill">' + esc(mm.kind) + '</span>' : '') + (mm.agent ? ' <span class="pill">' + esc(mm.agent) + '</span>' : '') +
              '<div class="small muted">' + fmtDate(mm.updated_at || mm.created_at) + (mm.source ? ' · source: ' + esc(mm.source) : '') + '</div></div><div class="spacer"></div>' +
              '<button class="btn btn-danger btn-sm" data-delmem="' + esc(mm.id) + '">Delete</button></div>' +
              '<div class="small" style="white-space:pre-wrap">' + esc(mm.content || '') + '</div></div>';
          }).join('')
        : emptyState('No memories in this scope yet', 'Agents write memories as they work. Add the first one above — for example your ICP rules or tone preferences.', ''));
  view().querySelectorAll('[data-mtab]').forEach(function (b) { b.addEventListener('click', function () { memoryState.tab = b.dataset.mtab; route(); }); });
  view().querySelectorAll('[data-scope]').forEach(function (b) { b.addEventListener('click', function () { memoryState.scope = b.dataset.scope; route(); }); });
  document.getElementById('mem-search').addEventListener('click', function () { memoryState.q = document.getElementById('mem-q').value.trim(); route(); });
  document.getElementById('mem-q').addEventListener('keydown', function (e) { if (e.key === 'Enter') { memoryState.q = this.value.trim(); route(); } });
  document.getElementById('mem-summarize').addEventListener('click', async function () {
    const btn = this;
    await withBusy(btn, async function () {
      try {
        const r = await apiPost('/api/memory/summarize', { scope: memoryState.scope || 'global' });
        document.getElementById('mem-summary').innerHTML = '<div class="card" style="margin-bottom:16px"><div class="micro-label">Summary' + (r && r.scope ? ' · ' + esc(r.scope) : '') + '</div><div class="small" style="white-space:pre-wrap">' + esc((r && (r.summary || r.content)) || JSON.stringify(r)) + '</div></div>';
      } catch (e) { document.getElementById('mem-summary').innerHTML = errorPanel(e); }
    });
  });
  document.getElementById('mem-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const body = {
      scope: document.getElementById('mem-scope').value,
      kind: document.getElementById('mem-kind').value.trim(),
      title: document.getElementById('mem-title').value.trim(),
      content: document.getElementById('mem-content').value.trim(),
      owner: OE.user ? (OE.user.email || '') : '',
    };
    await withBusy(btn, async function () {
      try { await apiPost('/api/memory', body); toast('Memory saved', 'success'); route(); }
      catch (err2) { document.getElementById('mem-error').innerHTML = errorPanel(err2); }
    });
  });
  view().querySelectorAll('[data-delmem]').forEach(function (b) {
    b.addEventListener('click', async function () {
      if (!(await confirmModal('Delete this memory?', 'Agents will no longer recall it.', 'Delete'))) return;
      try { await apiDel('/api/memory/' + b.dataset.delmem); toast('Memory deleted', 'success'); route(); }
      catch (e) { toast('Delete failed: ' + e.message, 'error'); }
    });
  });
};

/* ---------- Tools catalog ---------- */
const toolsState = { category: '', statusFilter: '' };
ROUTES.tools = async function () {
  setTitle('Tools');
  view().innerHTML = pageHead('Tools', 'Everything the agents can call — with honest integration status.') + skeletonRows(5);
  let allTools = [], err = null, categories = [];
  try {
    const res = await apiGet('/api/tools');
    allTools = asArray(res, ['tools', 'items']);
    if (res && Array.isArray(res.categories)) categories = res.categories;
    if (!categories.length) categories = Array.from(new Set(allTools.map(function (t) { return t.category; }).filter(Boolean)));
  } catch (e) { err = e; }
  const counts = { integrated: 0, installable: 0, reference: 0 };
  allTools.forEach(function (t) { if (counts[t.integration_status] !== undefined) counts[t.integration_status]++; });
  const tools = allTools.filter(function (t) {
    if (toolsState.category && t.category !== toolsState.category) return false;
    if (toolsState.statusFilter === 'integrated') return t.integration_status === 'integrated';
    if (toolsState.statusFilter === 'keyless') return t.integration_status === 'integrated' && t.api_key_required === false;
    return true;
  });
  const statusChips = [['', 'All'], ['integrated', 'Integrated'], ['keyless', 'Keyless Ready']].map(function (pair) {
    return '<button class="btn btn-secondary btn-sm filter-chip" data-status-filter="' + pair[0] + '" aria-pressed="' + (toolsState.statusFilter === pair[0]) + '">' + pair[1] + '</button>';
  }).join('');
  view().innerHTML = pageHead('Tools', 'Everything the agents can call — with honest integration status. Optional external adapters report “not installed” instead of pretending to work.') +
    '<div class="toolbar"><button class="btn btn-secondary btn-sm filter-chip" data-cat="" aria-pressed="' + (!toolsState.category) + '">All categories</button>' +
    categories.map(function (c) { return '<button class="btn btn-secondary btn-sm filter-chip" data-cat="' + escAttr(c) + '" aria-pressed="' + (toolsState.category === c) + '">' + esc(c) + '</button>'; }).join('') + '</div>' +
    '<div class="toolbar">' + statusChips + '<div class="spacer"></div><span class="small muted">' + counts.integrated + ' integrated · ' + counts.installable + ' installable · ' + counts.reference + ' reference</span></div>' +
    (err ? errorPanel(err, 'route()')
      : tools.length
        ? '<div class="grid grid-3">' + tools.map(function (t) {
            const st = t.status || (t.installed === false ? 'not installed' : (t.available === false ? 'unavailable' : 'available'));
            let integPill, integAction = '';
            if (t.integration_status === 'integrated') integPill = '<span class="pill success">Integrated — Ready</span>';
            else if (t.integration_status === 'installable') { integPill = '<span class="pill warning">Installable Sidecar</span>'; integAction = '<button class="btn btn-primary btn-sm" data-install="' + escAttr(t.id) + '">Install</button>'; }
            else if (t.integration_status === 'reference') { integPill = '<span class="pill">Reference Only</span>'; const link = t.github || t.website; if (link) integAction = '<a class="btn btn-secondary btn-sm" href="' + escAttr(link) + '" target="_blank" rel="noopener">View</a>'; }
            else integPill = statusPill(st);
            return '<div class="card"><div class="section-head"><strong style="color:var(--text)">' + esc(t.name) + '</strong><div class="spacer"></div>' + integPill + '</div>' +
              (t.description ? '<p class="small muted">' + esc(t.description) + '</p>' : '') +
              '<div class="row-actions">' + (t.category ? '<span class="pill">' + esc(t.category) + '</span>' : '') +
              (t.cost_type ? '<span class="pill">' + esc(t.cost_type) + '</span>' : '') +
              (t.requires ? '<span class="pill warning">needs: ' + esc(t.requires) + '</span>' : '') + integAction + '</div>' +
              (t.detail || t.note ? '<div class="small muted" style="margin-top:8px">' + esc(t.detail || t.note) + '</div>' : '') + '</div>';
          }).join('') + '</div>'
        : emptyState('No tools in this category', 'The tools catalog is served by /api/tools. Try another category, or check back once the tools lane has landed.', '<button class="btn btn-primary" onclick="route()">Reload catalog</button>'));
  view().querySelectorAll('[data-cat]').forEach(function (b) { b.addEventListener('click', function () { toolsState.category = b.dataset.cat; route(); }); });
  view().querySelectorAll('[data-status-filter]').forEach(function (b) { b.addEventListener('click', function () { toolsState.statusFilter = b.dataset.statusFilter; route(); }); });
  view().querySelectorAll('[data-install]').forEach(function (b) {
    b.addEventListener('click', async function () {
      const toolId = b.dataset.install;
      await withBusy(b, async function () {
        try {
          const r = await apiPost('/api/tools/' + encodeURIComponent(toolId) + '/install', {});
          if (r && r.manual) {
            const mm = openModal('<div class="modal-head"><h3>Manual install</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
              '<p class="small">' + esc(r.message || 'This tool needs a manual install.') + '</p>' +
              (r.url ? '<div class="row-actions" style="margin-top:12px"><a class="btn btn-primary btn-sm" href="' + escAttr(r.url) + '" target="_blank" rel="noopener">Open official page</a></div>' : ''));
            mm.querySelectorAll('[data-close]').forEach(function (x) { x.addEventListener('click', closeModal); });
          } else if (r && r.already_installed) toast(r.message || 'Already installed', 'success');
          else if (r && r.task_id) {
            toast(r.message || 'Install started', 'success');
            (async function () { for (let i = 0; i < 30; i++) { await new Promise(function (rr) { setTimeout(rr, 2000); }); try { const tr = await apiGet('/api/tasks/' + encodeURIComponent(r.task_id)); const t = (tr && tr.task) || tr; const tst = String((t && t.status) || ''); if (['done', 'completed', 'success', 'succeeded', 'failed', 'error', 'cancelled'].indexOf(tst) >= 0) break; } catch (e) { break; } } if (parseHash().name === 'tools') route(); })();
          } else toast((r && r.message) || 'Install started', 'success');
        } catch (e) { toast('Install failed: ' + e.message, 'error'); }
      });
    });
  });
};

/* ---------- Connect / Models: provider cards, connect flows, fallback chain ---------- */
const connectState = { filter: 'all', providers: [], chain: [], active: '', pollTimer: null, pollId: null, forceRefresh: false };
const logoCache = {};

function hydrateLogos(scope) {
  (scope || document).querySelectorAll('[data-logo]').forEach(function (slot) {
    const file = slot.dataset.logo;
    if (!file || slot.dataset.done) return;
    slot.dataset.done = '1';
    if (logoCache[file]) { slot.innerHTML = logoCache[file]; return; }
    fetch('assets/logos/' + file).then(function (r) { return r.ok ? r.text() : ''; }).then(function (svg) {
      if (svg && svg.indexOf('<svg') >= 0) { logoCache[file] = svg; slot.innerHTML = svg; }
    }).catch(function () { /* initials fallback stays */ });
  });
}
function costBadge(p) {
  if (p.cost === 'free') return '<span class="pill success">Free</span>';
  if (p.cost === 'freemium') return '<span class="pill warning">Freemium — free tier available</span>';
  if (p.cost === 'paid') return '<span class="pill danger">Paid</span>';
  return '';
}
function provStatusPill(p) {
  switch (p.status) {
    case 'connected': return statusPill('connected');
    case 'not_installed': return '<span class="pill">not installed</span>';
    case 'key_saved': return '<span class="pill warning">key saved — not tested</span>';
    case 'unknown': return '<span class="pill warning">login not detected yet</span>';
    default: return statusPill('not connected');
  }
}
function provDetail(p) {
  const bits = [];
  if (p.kind === 'cli' || (p.name || '').indexOf('cli:') === 0) {
    if (p.status === 'not_installed') bits.push('Not installed on this machine.');
    else {
      if (p.version) bits.push('Version ' + p.version);
      if (p.account) bits.push('Account: ' + p.account);
      else if (p.status === 'connected') bits.push('Signed in on this machine');
    }
  } else if (p.connect_kind === 'api_key') {
    bits.push(p.key_masked ? 'Key saved: ' + p.key_masked : 'No API key saved yet');
  } else if (p.connect_kind === 'local_test') {
    bits.push(p.detail || '');
  }
  return bits.filter(Boolean).join(' · ');
}

/* ---------- Install & configure flows (P0-1) ----------
   Auto-installable CLIs install in-app (POST .../install -> task poll ->
   auto Connect). Manual-install providers (e.g. Kiro) get a download modal
   with the official link. Terminal-mode CLIs (goose/aider/continue) have no
   browser login: Connect opens a config modal (local Ollama model or an API
   key) that posts to .../configure, then connects. No terminal instructions
   appear anywhere in these flows. Backend fields (install_mode /
   installable / manual_install / download_url) win when Lane A sends them;
   the id lists below are the fallback classification. */
const TERMINAL_CLI_IDS = ['goose', 'aider', 'continue'];
const MANUAL_CLI_IDS = ['kiro', 'amazonq'];
function provInstallMode(p) {
  if (p.install_mode === 'auto' || p.install_mode === 'manual' || p.install_mode === 'terminal') return p.install_mode;
  if (p.auto_install === true || p.installable === true) return 'auto';
  if (p.manual_install === true) return 'manual';
  if (TERMINAL_CLI_IDS.indexOf(p.id) >= 0) return 'terminal';
  if (MANUAL_CLI_IDS.indexOf(p.id) >= 0) return 'manual';
  if (p.connect_kind === 'local_test') return 'manual';
  if (p.kind === 'cli') return 'auto';
  return 'manual';
}
function officialLinkFor(p) {
  if (p.download_url) return { label: 'Download ' + (p.label || p.id), url: p.download_url };
  if (p.install_url) return { label: 'Download ' + (p.label || p.id), url: p.install_url };
  const links = (p.instructions && p.instructions.links) || [];
  return links.length ? links[0] : null;
}
function flowSteps(p) {
  const steps = (p.instructions && p.instructions.steps) || [];
  return steps.filter(function (st) { return !/terminal|command line|run `|ollama pull|npm install|pip install/i.test(String(st)); });
}
function cardResultEl(providerId) {
  return document.querySelector('[data-prov-result="' + providerId + '"]');
}

async function pollInstallTask(p, taskId, resultEl) {
  const setStatus = function (t) {
    const el = resultEl ? resultEl.querySelector('[data-install-status]') : null;
    if (el) el.textContent = t;
  };
  for (let i = 0; i < 150; i++) {
    await new Promise(function (r) { setTimeout(r, 2000); });
    if (!resultEl || !document.body.contains(resultEl)) return; /* navigated away */
    let task = null;
    try { const r = await apiGet('/api/tasks/' + encodeURIComponent(taskId)); task = (r && r.task) || r; } catch (e) { continue; }
    if (!task) continue;
    const st = String(task.status || '');
    const logs = Array.isArray(task.logs) ? task.logs : [];
    const lastLog = logs.length ? (logs[logs.length - 1].message || '') : '';
    const prog = (task.progress !== undefined && task.progress !== null && task.progress !== '') ? ' — ' + String(task.progress) + '%' : '';
    setStatus('Installing ' + (p.label || p.id) + '… status: ' + st + prog + (lastLog ? ' · ' + lastLog : ''));
    if (['done', 'completed', 'success', 'succeeded'].indexOf(st) >= 0) {
      setStatus('Install finished — connecting…');
      await proceedAfterInstall(p, resultEl);
      return;
    }
    if (['failed', 'error', 'cancelled'].indexOf(st) >= 0) {
      resultEl.innerHTML = errorPanel(new Error('Install failed' + (task.error ? ': ' + task.error : '') + '. See Tasks for the install log, then try again.'));
      return;
    }
  }
  setStatus('Install is taking a while — check Tasks for progress, then press Refresh status.');
}
async function proceedAfterInstall(p, resultEl) {
  let fresh = p;
  try {
    const r = await apiGet('/api/connect/providers/' + encodeURIComponent(p.id) + '/status');
    if (r && r.provider) fresh = Object.assign({}, p, r.provider);
  } catch (e) { /* fall through with the stale card data */ }
  const idx = connectState.providers.findIndex(function (x) { return x.id === p.id; });
  if (idx >= 0) connectState.providers[idx] = fresh;
  if (fresh.status === 'not_installed') {
    if (resultEl) resultEl.innerHTML = errorPanel(new Error((p.label || p.id) + ' installed, but it was not detected yet — press Refresh status at the top, then Connect.'));
    return;
  }
  toast((p.label || p.id) + ' installed — connecting now', 'success');
  if (TERMINAL_CLI_IDS.indexOf(p.id) >= 0) { openConfigModal(fresh, resultEl); return; }
  await launchConnect(fresh, resultEl);
}
async function installAndConnect(p, resultEl) {
  if (!resultEl) return;
  resultEl.innerHTML = '<div class="small" style="display:flex;gap:8px;align-items:center"><span class="spinner" aria-hidden="true"></span><span data-install-status>Installing ' + esc(p.label || p.id) + '…</span></div>';
  try {
    const r = await apiPost('/api/connect/providers/' + encodeURIComponent(p.id) + '/install', {});
    const taskId = r ? (r.task_id !== undefined && r.task_id !== null ? r.task_id : (r.task ? r.task.id : null)) : null;
    if (taskId === null || taskId === undefined) { await proceedAfterInstall(p, resultEl); return; }
    pollInstallTask(p, taskId, resultEl);
  } catch (e) { resultEl.innerHTML = errorPanel(e); }
}

function openManualInstallModal(p) {
  const link = officialLinkFor(p);
  const steps = flowSteps(p);
  const m = openModal(
    '<div class="modal-head"><h3>Download &amp; connect ' + esc(p.label || p.id) + '</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
    '<p class="small muted">' + esc(p.label || p.id) + ' is installed from its official site (it is not distributed through the in-app installer). Download it, run the installer, then come back here and connect — no other steps are needed.</p>' +
    (link ? '<div style="margin-bottom:12px"><a class="btn btn-primary" href="' + escAttr(link.url) + '" target="_blank" rel="noopener">' + esc(link.label || 'Official download') + '</a> <span class="faint mono small">' + esc(link.url) + '</span></div>' : '') +
    (steps.length ? '<h3 style="margin-bottom:6px">Then</h3><ol class="small" style="margin:0 0 12px;padding-left:20px;line-height:1.7">' + steps.map(function (st) { return '<li>' + esc(st) + '</li>'; }).join('') + '</ol>' : '') +
    '<div id="manual-result"></div>' +
    '<div class="row-actions" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-secondary" data-close>Cancel</button>' +
    '<button type="button" class="btn btn-primary" id="manual-connect">I’ve installed it — Connect</button></div>'
  );
  m.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
  m.querySelector('#manual-connect').addEventListener('click', async function () {
    const btn = this;
    const out = document.getElementById('manual-result');
    await withBusy(btn, async function () {
      let fresh = null;
      try {
        const data = await apiGet('/api/connect/providers');
        fresh = ((data && data.providers) || []).find(function (x) { return x.id === p.id; }) || null;
      } catch (e) { /* handled below as not-detected */ }
      if (!fresh || fresh.status === 'not_installed') {
        out.innerHTML = '<div class="inline-notice"><div style="flex:1">Not detected yet — make sure the install finished, then press “I’ve installed it — Connect” again.</div></div>';
        return;
      }
      const idx = connectState.providers.findIndex(function (x) { return x.id === p.id; });
      if (idx >= 0) connectState.providers[idx] = fresh;
      closeModal();
      toast((p.label || p.id) + ' detected — connecting now', 'success');
      await route();
      const el = cardResultEl(p.id);
      if (TERMINAL_CLI_IDS.indexOf(p.id) >= 0) openConfigModal(fresh, el);
      else await launchConnect(fresh, el);
    });
  });
}

async function ollamaModelIds() {
  let models = [];
  const add = function (list) {
    (list || []).forEach(function (mm) {
      const id = typeof mm === 'object' ? (mm.id || mm.name || '') : String(mm);
      if (id && models.indexOf(id) < 0) models.push(id);
    });
  };
  const ol = connectState.providers.find(function (x) { return x.id === 'ollama'; });
  if (ol) { add(ol.free_models); if (Array.isArray(ol.models)) add(ol.models); }
  if (!models.length) {
    try {
      const r = await apiGet('/api/connect/providers/ollama');
      const prov = r && r.provider;
      if (prov) { add(prov.free_models); if (Array.isArray(prov.models)) add(prov.models); if (prov.active_model) add([prov.active_model]); }
    } catch (e) { /* defaults below */ }
  }
  if (!models.length) models = ['llama3.1'];
  return models;
}
function openConfigModal(p, resultEl) {
  const apiProviders = connectState.providers.filter(function (x) { return x.connect_kind === 'api_key'; });
  const m = openModal(
    '<div class="modal-head"><h3>Configure ' + esc(p.label || p.id) + '</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
    '<p class="small muted">' + esc(p.label || p.id) + ' has no browser sign-in — it connects through a model you choose here. Pick a free local Ollama model, or a provider API key. Nothing else is needed.</p>' +
    '<div class="segmented" role="group" aria-label="Configuration mode" style="margin-bottom:14px">' +
    '<button type="button" data-cfg-mode="ollama" class="active">Local Ollama model</button>' +
    '<button type="button" data-cfg-mode="api_key">API key</button></div>' +
    '<div id="cfg-ollama">' +
    fieldHtml('cfg-model', 'Ollama model', '<select class="input" id="cfg-model"><option value="">Loading models…</option></select>', 'Models already on this machine (from the Ollama provider) come first. Local models are free and private.') +
    fieldHtml('cfg-model-custom', 'Or type a model name', '<input class="input" id="cfg-model-custom" placeholder="e.g. llama3.1">', 'If filled in, this name is used instead of the dropdown.') +
    '</div>' +
    '<div id="cfg-apikey" hidden>' +
    fieldHtml('cfg-apiprovider', 'Provider', '<select class="input" id="cfg-apiprovider">' + (apiProviders.length ? apiProviders.map(function (x) { return '<option value="' + escAttr(x.id) + '">' + esc(x.label || x.id) + '</option>'; }).join('') : '<option value="openrouter">OpenRouter</option>') + '</select>') +
    fieldHtml('cfg-apikey-value', 'API key', '<input class="input mono" id="cfg-apikey-value" type="password" autocomplete="off" placeholder="Paste API key…">', 'Stored encrypted on this machine only.') +
    fieldHtml('cfg-apimodel', 'Model name (optional)', '<input class="input" id="cfg-apimodel" placeholder="e.g. llama-3.3-70b-versatile">', 'The model this tool should call through that provider.') +
    '</div>' +
    '<div id="cfg-error"></div>' +
    '<div class="row-actions" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-secondary" data-close>Cancel</button>' +
    '<button type="button" class="btn btn-primary" id="cfg-submit">Save &amp; Connect</button></div>'
  );
  m.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
  let mode = 'ollama';
  m.querySelectorAll('[data-cfg-mode]').forEach(function (b) {
    b.addEventListener('click', function () {
      mode = b.dataset.cfgMode;
      m.querySelectorAll('[data-cfg-mode]').forEach(function (x) { x.classList.toggle('active', x === b); });
      document.getElementById('cfg-ollama').hidden = mode !== 'ollama';
      document.getElementById('cfg-apikey').hidden = mode !== 'api_key';
    });
  });
  ollamaModelIds().then(function (models) {
    const sel = document.getElementById('cfg-model');
    if (sel) sel.innerHTML = models.map(function (id) { return '<option value="' + escAttr(id) + '">' + esc(id) + '</option>'; }).join('');
  });
  m.querySelector('#cfg-submit').addEventListener('click', async function () {
    const btn = this;
    const out = document.getElementById('cfg-error');
    await withBusy(btn, async function () {
      let body;
      if (mode === 'ollama') {
        const custom = document.getElementById('cfg-model-custom').value.trim();
        const model = custom || document.getElementById('cfg-model').value;
        if (!model) { out.innerHTML = errorPanel(new Error('Pick or type an Ollama model first.')); return; }
        body = { mode: 'ollama', model: model };
      } else {
        const key = document.getElementById('cfg-apikey-value').value.trim();
        if (!key) { out.innerHTML = errorPanel(new Error('Paste an API key first.')); return; }
        body = { mode: 'api_key', provider: document.getElementById('cfg-apiprovider').value, key: key, model: document.getElementById('cfg-apimodel').value.trim() };
      }
      try {
        await apiPost('/api/connect/providers/' + encodeURIComponent(p.id) + '/configure', body);
        closeModal();
        toast((p.label || p.id) + ' configured — connecting now', 'success');
        await connectAfterConfigure(p, resultEl);
      } catch (err) { out.innerHTML = errorPanel(err); }
    });
  });
}
async function connectAfterConfigure(p, resultEl) {
  try {
    const r = await apiPost('/api/connect/providers/' + encodeURIComponent(p.id) + '/connect', {});
    if (r && r.test && r.test.ok) { toast((p.label || p.id) + ' connected', 'success'); route(); return; }
    const st = await apiGet('/api/connect/providers/' + encodeURIComponent(p.id) + '/status');
    if (st && st.provider && st.provider.connected) { toast((p.label || p.id) + ' connected', 'success'); route(); return; }
    toast('Configuration saved for ' + (p.label || p.id) + ((r && r.message) ? ' — ' + r.message : ' — press Test on its card to verify.'), 'success');
    route();
  } catch (e) {
    if (resultEl) resultEl.innerHTML = errorPanel(e);
    else toast('Connect failed: ' + e.message, 'error');
  }
}

function providerCard(p) {
  const freeModels = Array.isArray(p.free_models) ? p.free_models : [];
  const modelOptions = freeModels.map(function (m) {
    const id = typeof m === 'object' ? m.id : String(m);
    return '<option value="' + escAttr(id) + '"' + (p.active_model === id ? ' selected' : '') + '>' + esc(id) + ' (free)</option>';
  }).join('');
  const extraOption = p.active_model && !freeModels.some(function (m) { return (typeof m === 'object' ? m.id : String(m)) === p.active_model; })
    ? '<option value="' + escAttr(p.active_model) + '" selected>' + esc(p.active_model) + '</option>' : '';
  let connectBtn = '';
  if (p.connect_kind === 'none') {
    connectBtn = '<button class="btn btn-secondary" disabled>Always available</button>';
  } else if (p.status === 'not_installed') {
    connectBtn = provInstallMode(p) === 'manual'
      ? '<button class="btn btn-primary" data-manual="' + escAttr(p.id) + '">Download &amp; Connect</button>'
      : '<button class="btn btn-primary" data-install="' + escAttr(p.id) + '">Install &amp; Connect</button>';
  } else if (p.connect_kind === 'api_key') {
    connectBtn = '<button class="btn btn-primary" data-connect="' + escAttr(p.id) + '">' + (p.status === 'connected' ? 'Update key' : 'Connect') + '</button>';
  } else if (TERMINAL_CLI_IDS.indexOf(p.id) >= 0) {
    connectBtn = '<button class="btn btn-primary" data-connect="' + escAttr(p.id) + '">Configure &amp; Connect</button>';
  } else {
    connectBtn = '<button class="btn btn-primary" data-connect="' + escAttr(p.id) + '">Connect</button>';
  }
  return '<div class="card prov-card" data-prov-card="' + escAttr(p.id) + '">' +
    '<div class="prov-head"><span class="prov-logo" data-logo="' + escAttr(p.logo || '') + '">' + (p.logo ? '' : '<span class="prov-mono">' + esc(initials(p.label || p.id)) + '</span>') + '</span>' +
    '<div style="flex:1;min-width:0"><div class="prov-name">' + esc(p.label || p.id) + '</div>' +
    '<div class="small muted">' + esc(p.badge || '') + '</div></div>' + provStatusPill(p) + '</div>' +
    '<div class="row-actions">' + costBadge(p) + (p.active ? '<span class="pill info">active now</span>' : '') + '</div>' +
    (p.cost_note ? '<div class="small muted">' + esc(p.cost_note) + '</div>' : '') +
    (provDetail(p) ? '<div class="small muted">' + esc(provDetail(p)) + '</div>' : '') +
    (freeModels.length || p.active_model
      ? '<div class="field" style="margin:0"><label for="model-' + escAttr(p.id) + '">Active model</label>' +
        '<select class="input prov-model" id="model-' + escAttr(p.id) + '" data-model-for="' + escAttr(p.id) + '">' + extraOption + modelOptions + '</select>' +
        (freeModels.length ? '<div class="helper">Best free model is selected automatically when you connect.</div>' : '') + '</div>'
      : '') +
    '<div class="prov-actions">' +
    '<button class="btn btn-secondary" data-instructions="' + escAttr(p.id) + '">Setup Instructions</button>' +
    connectBtn +
    (p.connect_kind !== 'none' && p.status !== 'not_installed' ? '<button class="btn btn-ghost btn-sm" data-test-prov="' + escAttr(p.id) + '">Test</button>' : '') +
    '</div>' +
    '<div data-prov-result="' + escAttr(p.id) + '"></div></div>';
}

function openInstructions(p) {
  const ins = p.instructions || {};
  const links = (ins.links || []).map(function (l) {
    return '<li><a href="' + escAttr(l.url) + '" target="_blank" rel="noopener">' + esc(l.label) + '</a> <span class="faint mono small">' + esc(l.url) + '</span></li>';
  }).join('');
  const steps = (ins.steps || []).map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('');
  const trouble = (ins.troubleshooting || []).map(function (s) { return '<li>' + esc(s) + '</li>'; }).join('');
  openModal(
    '<div class="modal-head"><span class="prov-logo" data-logo="' + escAttr(p.logo || '') + '">' + (p.logo ? '' : '<span class="prov-mono">' + esc(initials(p.label || p.id)) + '</span>') + '</span>' +
    '<h3>' + esc(p.label || p.id) + ' — setup</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
    '<div class="row-actions" style="margin-bottom:10px">' + costBadge(p) + '<span class="pill">' + esc(p.badge || '') + '</span>' + provStatusPill(p) + '</div>' +
    (ins.summary ? '<p>' + esc(ins.summary) + '</p>' : '') +
    (ins.installed_note ? '<div class="card" style="margin-bottom:12px"><div class="micro-label">What setup already did</div><div class="small">' + esc(ins.installed_note) + '</div></div>' : '') +
    (steps ? '<h3 style="margin-bottom:6px">Connect steps</h3><ol class="small" style="margin:0 0 12px;padding-left:20px;line-height:1.7">' + steps + '</ol>' : '') +
    (p.install_hint ? '<div class="small muted" style="margin-bottom:12px">Install: <span class="mono">' + esc(p.install_hint) + '</span></div>' : '') +
    (p.login_signal ? '<div class="small muted" style="margin-bottom:12px">How OpenExplee detects the login: ' + esc(p.login_signal) + '</div>' : '') +
    (links ? '<h3 style="margin-bottom:6px">Official links</h3><ul class="small" style="margin:0 0 12px;padding-left:20px;line-height:1.7">' + links + '</ul>' : '') +
    (trouble ? '<h3 style="margin-bottom:6px">Troubleshooting</h3><ul class="small" style="margin:0;padding-left:20px;line-height:1.7">' + trouble + '</ul>' : ''),
    { wide: true }
  );
  document.querySelectorAll('#modal-root [data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
  hydrateLogos(document.getElementById('modal-root'));
}

function openKeyModal(p) {
  const m = openModal(
    '<div class="modal-head"><h3>Connect ' + esc(p.label || p.id) + '</h3><div class="spacer"></div><button class="btn btn-ghost btn-sm" data-close>Close</button></div>' +
    '<p class="small muted">Your key is stored <strong>encrypted on this machine only</strong> and is never shown again — only its last 4 characters. After saving, OpenExplee runs one tiny real test call; the card flips to Connected only when the test passes.</p>' +
    (p.key_masked ? '<div class="small" style="margin-bottom:10px">Current key: <span class="mono">' + esc(p.key_masked) + '</span> — paste a new one to replace it.</div>' : '') +
    '<form id="key-form">' +
    fieldHtml('key-value', 'API key', '<input class="input mono" id="key-value" type="password" autocomplete="off" placeholder="Paste API key…" required>') +
    (p.id === 'cloudflare' ? fieldHtml('key-base', 'Base URL (with your account ID)', '<input class="input mono" id="key-base" type="text" placeholder="https://api.cloudflare.com/client/v4/accounts/ACCOUNT_ID/ai/v1">') : '') +
    '<div id="key-error"></div>' +
    '<div class="row-actions" style="justify-content:flex-end;margin-top:12px"><button type="button" class="btn btn-secondary" data-close>Cancel</button>' +
    '<button class="btn btn-primary" type="submit">Save &amp; test</button></div></form>'
  );
  m.querySelectorAll('[data-close]').forEach(function (b) { b.addEventListener('click', closeModal); });
  m.querySelector('#key-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const val = document.getElementById('key-value').value.trim();
    const out = document.getElementById('key-error');
    if (!val) { out.innerHTML = errorPanel(new Error('Paste a key first.')); return; }
    await withBusy(btn, async function () {
      try {
        const entry = { api_key: val };
        const baseEl = document.getElementById('key-base');
        if (baseEl && baseEl.value.trim()) entry.base_url = baseEl.value.trim();
        const body = { keys: {} }; body.keys[p.id] = entry;
        await apiPut('/api/settings/provider-keys', body);
        const r = await apiPost('/api/settings/provider-keys/' + encodeURIComponent(p.id) + '/test', {});
        if (r && r.ok) {
          closeModal();
          toast(p.label + ' connected — best free model selected', 'success');
          route();
        } else {
          out.innerHTML = errorPanel(new Error('Key saved, but the test call failed: ' + ((r && r.message) || 'unknown error')));
        }
      } catch (err) { out.innerHTML = errorPanel(err); }
    });
  });
}

function stopConnectPolling() {
  if (connectState.pollTimer) { clearInterval(connectState.pollTimer); connectState.pollTimer = null; }
  connectState.pollId = null;
}
function startConnectPolling(p, resultEl) {
  stopConnectPolling();
  connectState.pollId = p.id;
  let tries = 0;
  connectState.pollTimer = setInterval(async function () {
    tries++;
    try {
      const r = await apiGet('/api/connect/providers/' + encodeURIComponent(p.id) + '/status');
      const fresh = r && r.provider;
      if (fresh && fresh.connected) {
        stopConnectPolling();
        toast(p.label + ' connected — best free model selected', 'success');
        route();
        return;
      }
    } catch (e) { /* keep polling quietly */ }
    if (tries >= 40) {
      stopConnectPolling();
      if (resultEl) resultEl.innerHTML = '<div class="small muted">Still waiting — if you finished signing in, press “I’ve finished — check now”, or Refresh status at the top.</div>' +
        '<div class="row-actions" style="margin-top:8px"><button class="btn btn-secondary btn-sm" data-finished="' + escAttr(p.id) + '">I’ve finished — check now</button></div>';
      wireFinishedButton(p, resultEl);
    }
  }, 3000);
}
function wireFinishedButton(p, resultEl) {
  if (!resultEl) return;
  const b = resultEl.querySelector('[data-finished]');
  if (!b) return;
  b.addEventListener('click', async function () {
    await withBusy(b, async function () {
      try {
        const r = await apiPost('/api/connect/providers/' + encodeURIComponent(p.id) + '/test', {});
        if (r && r.ok) { toast(p.label + ' connected', 'success'); route(); }
        else {
          const s = await apiGet('/api/connect/providers/' + encodeURIComponent(p.id) + '/status');
          if (s && s.provider && s.provider.connected) { toast(p.label + ' connected', 'success'); route(); return; }
          resultEl.innerHTML = errorPanel(new Error('Not connected yet: ' + ((r && r.message) || 'the login was not detected. Finish the sign-in, then check again.')));
          wireFinishedButton(p, resultEl);
        }
      } catch (e) { resultEl.innerHTML = errorPanel(e); wireFinishedButton(p, resultEl); }
    });
  });
}

async function handleConnect(p, resultEl) {
  if (p.connect_kind === 'api_key') { openKeyModal(p); return; }
  if (p.status === 'not_installed') {
    if (provInstallMode(p) === 'manual') { openManualInstallModal(p); return; }
    installAndConnect(p, resultEl);
    return;
  }
  if (TERMINAL_CLI_IDS.indexOf(p.id) >= 0) { openConfigModal(p, resultEl); return; }
  await launchConnect(p, resultEl);
}

/* The pre-existing connect behaviour: CLI browser OAuth (with status
   polling) and local-provider test calls. */
async function launchConnect(p, resultEl) {
  if (!resultEl) return;
  try {
    const r = await apiPost('/api/connect/providers/' + encodeURIComponent(p.id) + '/connect', {});
    if (r && r.launched) {
      resultEl.innerHTML = '<div class="small"><strong>Waiting for browser login…</strong> ' + esc(r.message || 'Finish signing in in the browser window that opened.') + '</div>' +
        '<div class="row-actions" style="margin-top:8px"><button class="btn btn-secondary btn-sm" data-finished="' + escAttr(p.id) + '">I’ve finished — check now</button></div>';
      wireFinishedButton(p, resultEl);
      startConnectPolling(p, resultEl);
    } else if (r && r.mode === 'test') {
      if (r.test && r.test.ok) { toast(p.label + ' connected', 'success'); route(); }
      else resultEl.innerHTML = errorPanel(new Error((r.test && r.test.message) || 'Not reachable yet — start it, then try again.'));
    } else {
      resultEl.innerHTML = '<div class="small muted">' + esc((r && r.message) || '') + '</div>';
    }
  } catch (e) { resultEl.innerHTML = errorPanel(e); }
}

ROUTES.models = async function () {
  setTitle('Connect AI');
  stopConnectPolling();
  view().innerHTML = pageHead('Connect AI', 'Connect your subscription CLIs and API keys. Logins and keys never leave this machine.', '<span class="pill" id="prov-checking">checking…</span> <button class="btn btn-secondary" id="prov-refresh">Refresh status</button>') + skeletonRows(6);
  document.getElementById('prov-refresh').addEventListener('click', function () { connectState.forceRefresh = true; route(); });
  let data = null, chainData = null, err = null;
  /* P1-7: a page visit reads ONLY the cached snapshot (GET providers +
     chain). The force-refresh POST fires solely from the Refresh status
     button, which sets connectState.forceRefresh before re-routing. */
  if (connectState.forceRefresh) {
    connectState.forceRefresh = false;
    try { data = await apiPost('/api/connect/refresh', {}); }
    catch (e) { try { data = await apiGet('/api/connect/providers'); } catch (e2) { err = e2; } }
  } else {
    try { data = await apiGet('/api/connect/providers'); } catch (e) { err = e; }
  }
  try { chainData = await apiGet('/api/connect/chain'); } catch (e) { chainData = null; }
  if (err) {
    view().innerHTML = pageHead('Connect AI', '') + errorPanel(err, 'route()');
    return;
  }
  connectState.providers = (data && data.providers) || [];
  connectState.chain = (chainData && chainData.chain) || [];
  if (chainData) chainCache = { at: Date.now(), data: chainData };
  connectState.active = (chainData && chainData.active) || (data && data.active) || '';
  const activeById = {};
  connectState.chain.forEach(function (link) { if (link.active) activeById[link.id] = true; });
  connectState.providers.forEach(function (p) { p.active = !!activeById[p.id]; });

  const renderGrid = function () {
    const showFreeOnly = connectState.filter === 'free';
    const shown = connectState.providers.filter(function (p) {
      return !showFreeOnly || p.cost === 'free' || p.cost === 'freemium';
    });
    const grid = document.getElementById('prov-grid');
    grid.innerHTML = shown.length ? shown.map(providerCard).join('') : '<p class="small muted">No providers match this filter.</p>';
    document.getElementById('prov-count').textContent = 'Showing ' + shown.length + ' of ' + connectState.providers.length + ' providers';
    hydrateLogos(grid);
    grid.querySelectorAll('[data-instructions]').forEach(function (b) {
      b.addEventListener('click', function () {
        const p = connectState.providers.find(function (x) { return x.id === b.dataset.instructions; });
        if (p) openInstructions(p);
      });
    });
    grid.querySelectorAll('[data-connect]').forEach(function (b) {
      b.addEventListener('click', function () {
        const p = connectState.providers.find(function (x) { return x.id === b.dataset.connect; });
        const resultEl = grid.querySelector('[data-prov-result="' + b.dataset.connect + '"]');
        if (p) handleConnect(p, resultEl);
      });
    });
    grid.querySelectorAll('[data-install]').forEach(function (b) {
      b.addEventListener('click', function () {
        const p = connectState.providers.find(function (x) { return x.id === b.dataset.install; });
        const resultEl = grid.querySelector('[data-prov-result="' + b.dataset.install + '"]');
        if (p) installAndConnect(p, resultEl);
      });
    });
    grid.querySelectorAll('[data-manual]').forEach(function (b) {
      b.addEventListener('click', function () {
        const p = connectState.providers.find(function (x) { return x.id === b.dataset.manual; });
        if (p) openManualInstallModal(p);
      });
    });
    grid.querySelectorAll('[data-test-prov]').forEach(function (b) {
      b.addEventListener('click', async function () {
        const resultEl = grid.querySelector('[data-prov-result="' + b.dataset.testProv + '"]');
        await withBusy(b, async function () {
          try {
            const r = await apiPost('/api/connect/providers/' + encodeURIComponent(b.dataset.testProv) + '/test', {});
            if (r && r.ok) { toast('Test passed', 'success'); route(); }
            else if (resultEl) resultEl.innerHTML = errorPanel(new Error('Test failed: ' + ((r && r.message) || 'unknown')));
          } catch (e) { if (resultEl) resultEl.innerHTML = errorPanel(e); }
        });
      });
    });
    grid.querySelectorAll('[data-model-for]').forEach(function (sel) {
      sel.addEventListener('change', async function () {
        try {
          await apiPost('/api/connect/providers/' + encodeURIComponent(sel.dataset.modelFor) + '/model', { model: sel.value });
          toast('Active model updated', 'success');
        } catch (e) { toast('Model update failed: ' + e.message, 'error'); }
      });
    });
  };

  const chainOrder = connectState.chain.map(function (l) { return l.entry; });
  const chainLabel = function (entry) {
    const link = connectState.chain.find(function (l) { return l.entry === entry; });
    return link ? link.label : entry;
  };
  view().innerHTML = pageHead('Connect AI', 'Connect your subscription CLIs and API keys. Logins and keys never leave this machine.', '<button class="btn btn-secondary" id="prov-refresh">Refresh status</button>') +
    (connectState.active ? '<div class="card" style="margin-bottom:16px"><span class="micro-label">Active provider</span><div style="font-weight:700;color:var(--text)">' + esc(connectState.active) + '</div><div class="small muted">The engine walks the fallback chain below and uses the first link that is installed, connected and ready — everything else is skipped automatically.</div></div>' : '') +
    '<div class="toolbar"><div class="segmented" role="group" aria-label="Provider filter">' +
    '<button data-filter="all"' + (connectState.filter === 'all' ? ' class="active"' : '') + '>All</button>' +
    '<button data-filter="free"' + (connectState.filter === 'free' ? ' class="active"' : '') + '>Free Only</button></div>' +
    '<span class="small muted" id="prov-count"></span><div class="spacer"></div>' +
    '<span class="small muted">Free Only hides paid providers — freemium ones with a real free tier stay, badged honestly.</span></div>' +
    '<div class="grid grid-3" id="prov-grid" style="margin-bottom:24px"></div>' +
    '<div class="card section"><h3 style="margin-bottom:4px">Fallback chain</h3>' +
    '<p class="small muted">Agents try these in order; a link that is not installed or not connected is skipped automatically. Reorder with the arrows — the order saves immediately.</p>' +
    '<div id="engine-order">' + chainOrder.map(function (entry, i) {
      const link = connectState.chain.find(function (l) { return l.entry === entry; }) || {};
      return '<div class="list-row" data-order="' + escAttr(entry) + '"><span class="pill info">' + (i + 1) + '</span>' +
        '<span style="flex:1">' + esc(chainLabel(entry)) + (link.active ? ' <span class="pill success">active</span>' : '') +
        (link.usable ? '' : ' <span class="small muted">— skipped (not ready)</span>') + '</span>' +
        (link.status ? provStatusPill(link) : '') +
        '<button class="btn btn-ghost btn-sm" data-up="' + i + '" ' + (i === 0 ? 'disabled' : '') + '>↑ Up</button>' +
        '<button class="btn btn-ghost btn-sm" data-down="' + i + '" ' + (i === chainOrder.length - 1 ? 'disabled' : '') + '>↓ Down</button></div>';
    }).join('') + '</div><div id="engine-error"></div></div>' +
    '<div class="card"><div class="micro-label">Privacy</div><div class="small muted">CLI logins live in each tool’s own files on this machine — OpenExplee only runs the tools locally and checks those files to show status. API keys are stored Fernet-encrypted in the local database and are only ever displayed masked.</div></div>';
  document.getElementById('prov-refresh').addEventListener('click', function () { connectState.forceRefresh = true; route(); });
  view().querySelectorAll('[data-filter]').forEach(function (b) {
    b.addEventListener('click', function () {
      connectState.filter = b.dataset.filter;
      view().querySelectorAll('[data-filter]').forEach(function (x) { x.classList.toggle('active', x === b); });
      renderGrid();
    });
  });
  renderGrid();
  const orderState = chainOrder.slice();
  const saveOrder = async function (o) {
    try {
      await apiSave('/api/settings/engine', { priority: o });
      toast('Fallback order saved', 'success');
      route();
    } catch (e) { document.getElementById('engine-error').innerHTML = errorPanel(e); }
  };
  view().querySelectorAll('[data-up]').forEach(function (b) {
    b.addEventListener('click', function () { const i = Number(b.dataset.up); const t = orderState[i - 1]; orderState[i - 1] = orderState[i]; orderState[i] = t; saveOrder(orderState); });
  });
  view().querySelectorAll('[data-down]').forEach(function (b) {
    b.addEventListener('click', function () { const i = Number(b.dataset.down); const t = orderState[i + 1]; orderState[i + 1] = orderState[i]; orderState[i] = t; saveOrder(orderState); });
  });
};

/* ---------- Doctor / System Health ---------- */
const doctorState = { settings: null };
function diagStatusKind(st) {
  const s = String(st || '').toLowerCase();
  if (['ok', 'pass', 'passed', 'success', 'healthy'].includes(s)) return 'ok';
  if (['warning', 'warn'].includes(s)) return 'warning';
  return 'error';
}
function renderDoctor(data) {
  const checks = Array.isArray(data.checks) ? data.checks : [];
  const byKind = { ok: 0, warning: 0, error: 0 };
  checks.forEach(function (c) { byKind[diagStatusKind(c.status)]++; });
  const errs = data.overall && typeof data.overall.errors === 'number' ? data.overall.errors : byKind.error;
  const warns = data.overall && typeof data.overall.warnings === 'number' ? data.overall.warnings : byKind.warning;
  const total = errs + warns;
  const overallStatus = data.overall ? String(data.overall.status || '').toLowerCase() : '';
  const allOk = total === 0 && overallStatus !== 'error' && overallStatus !== 'warning' && overallStatus !== 'failed';
  const banner = allOk
    ? '<div class="diag-banner ok"><span class="diag-ico ok" aria-hidden="true">✓</span><div><strong>All systems OK</strong><div class="small muted">' + checks.length + ' checks passed' + (data.generated_at ? ' · checked ' + fmtDate(data.generated_at) : '') + '</div></div></div>'
    : '<div class="diag-banner ' + (errs > 0 ? 'err' : 'warn') + '"><span class="diag-ico ' + (errs > 0 ? 'error' : 'warning') + '" aria-hidden="true">' + (errs > 0 ? '×' : '!') + '</span><div><strong>' + total + (total === 1 ? ' problem needs' : ' problems need') + ' attention</strong><div class="small muted">' + errs + ' error' + (errs === 1 ? '' : 's') + ' · ' + warns + ' warning' + (warns === 1 ? '' : 's') + (data.generated_at ? ' · checked ' + fmtDate(data.generated_at) : '') + '</div></div></div>';
  const categories = [];
  checks.forEach(function (c) { const cat = c.category || 'General'; if (!categories.includes(cat)) categories.push(cat); });
  const fixIdOf = function (c) {
    if (!c.fix) return '';
    if (typeof c.fix === 'string') return c.fix;
    return c.fix.id || c.fix.fix_id || c.fix.action || '';
  };
  const checkRow = function (c) {
    const kind = diagStatusKind(c.status);
    const ico = kind === 'ok' ? '<span class="diag-ico ok" aria-hidden="true">✓</span>' : kind === 'warning' ? '<span class="diag-ico warning" aria-hidden="true">!</span>' : '<span class="diag-ico error" aria-hidden="true">×</span>';
    let detailHtml = '';
    const d = c.detail;
    if (typeof d === 'string' && d) detailHtml = '<div class="small muted">' + esc(d) + '</div>';
    else if (d && typeof d === 'object') {
      if (typeof d.message === 'string' && d.message) detailHtml += '<div class="small muted">' + esc(d.message) + '</div>';
      if (Array.isArray(d.accounts)) {
        detailHtml += d.accounts.map(function (acc) {
          const aid = acc.id || acc.account_id;
          if (!aid) return '';
          const ast = String(acc.status || acc.test_status || acc.result || '').toLowerCase();
          const needsTest = !['ok', 'passed', 'pass', 'success', 'connected', 'healthy'].includes(ast);
          return '<div class="list-row" style="padding:6px 0"><span class="small" style="flex:1">' + esc(acc.label || acc.email_address || acc.email || ('Account #' + aid)) + (ast ? ' · ' + statusPill(ast) : '') + '</span>' +
            (needsTest ? '<button class="btn btn-secondary btn-sm" data-retest="' + esc(aid) + '">Re-test</button>' : '') + '</div>';
        }).join('');
      }
    }
    const fixId = fixIdOf(c);
    return '<div class="list-row" style="align-items:flex-start">' + ico +
      '<div style="flex:1;min-width:220px"><div>' + esc(c.message || c.id || 'Check') + '</div>' +
      (c.fix_hint ? '<div class="small muted">' + esc(c.fix_hint) + '</div>' : '') + detailHtml + '</div>' +
      (fixId ? '<button class="btn btn-primary btn-sm" data-fix="' + escAttr(fixId) + '">Fix</button>' : '') + '</div>';
  };
  const settings = doctorState.settings;
  view().innerHTML = pageHead('System Health', 'Diagnostics for this OpenExplee instance — email, engine, providers and data, with one-click fixes where a safe fix exists.',
    '<button class="btn btn-secondary" id="diag-copy">Copy summary</button><button class="btn btn-secondary" id="diag-fixall">Fix all</button><button class="btn btn-primary" id="diag-run">Run diagnostics</button>') +
    banner +
    '<div id="diag-error"></div>' +
    (settings ? '<div class="card" style="margin-bottom:16px"><div class="switch-row"><div><strong>Auto-fix on startup</strong><div class="small muted">When OpenExplee starts, automatically apply safe fixes for problems the doctor finds.</div></div><label class="checkbox-row"><input type="checkbox" id="diag-autofix"' + (settings.auto_fix_on_startup ? ' checked' : '') + '> Enabled</label></div></div>' : '') +
    (categories.length
      ? categories.map(function (cat) {
          return '<div class="card section"><h3 style="margin-bottom:4px">' + esc(cat) + '</h3>' + checks.filter(function (c) { return (c.category || 'General') === cat; }).map(checkRow).join('') + '</div>';
        }).join('')
      : emptyState('No checks returned', 'The diagnostics endpoint responded without any checks. Run diagnostics to populate this page.', '<button class="btn btn-primary" onclick="route()">Run diagnostics</button>'));
  const errBox = function (e) { document.getElementById('diag-error').innerHTML = errorPanel(e); };
  document.getElementById('diag-run').addEventListener('click', async function () {
    const btn = this;
    await withBusy(btn, async function () {
      try { await apiPost('/api/diagnostics/run', {}); route(); }
      catch (e) { errBox(e); }
    });
  });
  document.getElementById('diag-fixall').addEventListener('click', async function () {
    const btn = this;
    await withBusy(btn, async function () {
      try {
        const res = await apiPost('/api/diagnostics/fix-all', {});
        toast('Fix-all complete — diagnostics refreshed', 'success');
        if (res && Array.isArray(res.checks)) renderDoctor(res);
        else route();
      } catch (e) { errBox(e); }
    });
  });
  document.getElementById('diag-copy').addEventListener('click', async function () {
    const btn = this;
    await withBusy(btn, async function () {
      try {
        let t = await apiGet('/api/diagnostics/summary');
        if (typeof t !== 'string') t = (t && (t.summary || t.text)) || JSON.stringify(t, null, 2);
        copyText(t, btn);
      } catch (e) { toast('Could not load the summary: ' + e.message, 'error'); }
    });
  });
  const autofix = document.getElementById('diag-autofix');
  if (autofix) autofix.addEventListener('change', async function () {
    try {
      const saved = await apiSave('/api/diagnostics/settings', { auto_fix_on_startup: autofix.checked });
      if (saved && typeof saved === 'object') doctorState.settings = saved;
      toast('Auto-fix on startup ' + (autofix.checked ? 'enabled' : 'disabled'), 'success');
    } catch (e) { autofix.checked = !autofix.checked; errBox(e); }
  });
  view().querySelectorAll('[data-fix]').forEach(function (b) {
    b.addEventListener('click', async function () {
      const check = checks.find(function (c) { return fixIdOf(c) === b.dataset.fix; });
      const params = check && check.fix && typeof check.fix === 'object' && check.fix.params ? check.fix.params : {};
      await withBusy(b, async function () {
        try { await apiPost('/api/diagnostics/fix/' + encodeURIComponent(b.dataset.fix), params); toast('Fix applied — re-running diagnostics', 'success'); route(); }
        catch (e) { errBox(e); }
      });
    });
  });
  view().querySelectorAll('[data-retest]').forEach(function (b) {
    b.addEventListener('click', async function () {
      await withBusy(b, async function () {
        try {
          await apiPost('/api/diagnostics/retest/email/' + encodeURIComponent(b.dataset.retest), {});
          toast('Re-test complete — refreshing diagnostics', 'success');
          try { await apiPost('/api/diagnostics/run', {}); } catch (e) { /* GET below still refreshes */ }
          route();
        } catch (e) { errBox(e); }
      });
    });
  });
}
ROUTES.doctor = async function () {
  setTitle('System Health');
  /* V2-P1-6: page head + skeleton cards render IMMEDIATELY (same pattern as
     the Dashboard) — the diagnostics fetch must not block first paint. */
  view().innerHTML = pageHead('System Health', 'Diagnostics for this OpenExplee instance.') + skeletonCards(4);
  let data;
  try { data = await apiGet('/api/diagnostics'); }
  catch (e) { view().innerHTML = pageHead('System Health', '') + errorPanel(e, 'route()'); return; }
  if (data && data.diagnostics && Array.isArray(data.diagnostics.checks)) data = data.diagnostics;
  try { doctorState.settings = await apiGet('/api/diagnostics/settings'); }
  catch (e) { doctorState.settings = null; }
  renderDoctor(data || {});
};

/* ---------- Deployment / Monitoring ---------- */
ROUTES.deployment = async function () {
  setTitle('Deployment');
  view().innerHTML = pageHead('Deployment', 'Run OpenExplee yourself — and check this instance’s live system status.') + skeletonRows(5);
  const settled = await Promise.allSettled([apiGet('/api/system/health'), apiGet('/api/system/stats'), apiGet('/api/system/engine-status')]);
  const health = settled[0].status === 'fulfilled' ? settled[0].value : null;
  const stats = settled[1].status === 'fulfilled' ? settled[1].value : null;
  const engine = settled[2].status === 'fulfilled' ? settled[2].value : null;
  const cmdBlock = function (title, cmd) {
    return '<div class="card" style="margin-bottom:12px"><div class="section-head"><h3>' + esc(title) + '</h3><div class="spacer"></div><button class="btn btn-secondary btn-sm" data-copy="' + escAttr(cmd) + '">Copy</button></div><pre class="code">' + esc(cmd) + '</pre></div>';
  };
  view().innerHTML = pageHead('Deployment', 'Run OpenExplee yourself — and check this instance’s live system status.') +
    '<div class="grid grid-3 section">' +
    '<div class="stat-card"><div class="micro-label">API health</div><div style="margin-top:6px">' + (health ? statusPill(health.status || 'ok') : statusPill('offline')) + '</div><div class="small muted">' + (health ? esc(health.version ? 'v' + health.version : (health.message || 'reported by /api/system/health')) : 'Health endpoint unreachable') + '</div></div>' +
    '<div class="stat-card"><div class="micro-label">Local Engine</div><div style="margin-top:6px">' + (engine ? statusPill(engine.connected ? 'connected' : (engine.status || 'reported')) : statusPill('offline')) + '</div><div class="small muted">' + (engine ? esc(engine.provider || engine.engine_name || engine.engine || '') : 'Engine status endpoint unreachable') + '</div></div>' +
    '<div class="stat-card"><div class="micro-label">Database / data dir</div><div class="small mono" style="margin-top:6px">' + esc((stats && (stats.data_dir || stats.db_path)) || (health && health.data_dir) || 'not reported') + '</div><div class="small muted">' + (stats ? 'Users: ' + fmtNum(stats.users) + ' · Projects: ' + fmtNum(stats.projects) + ' · Tasks: ' + fmtNum(stats.tasks) : '') + '</div></div></div>' +
    '<div id="dep-error">' + (settled[0].status === 'rejected' ? errorPanel(settled[0].reason, 'route()') : '') + '</div>' +
    '<h3 style="margin-bottom:12px">Option 1 — Docker (recommended)</h3>' +
    cmdBlock('Docker Compose', 'git clone https://github.com/openexplee/openexplee.git\ncd openexplee\ncp .env.example .env   # set OPENEXPLEE_SECRET_KEY\ndocker compose up -d\n# Open http://localhost:8000 and create your account') +
    '<h3 style="margin:20px 0 12px">Option 2 — systemd service (bare metal / VPS)</h3>' +
    cmdBlock('systemd unit', 'sudo cp deploy/openexplee.service /etc/systemd/system/\nsudo systemctl daemon-reload\nsudo systemctl enable --now openexplee\nsudo systemctl status openexplee\n# Unit runs: .venv/bin/python run.py  (uvicorn on the configured host/port)') +
    '<h3 style="margin:20px 0 12px">Option 3 — Local run</h3>' +
    cmdBlock('Python venv', 'python3.12 -m venv .venv\n.venv/bin/pip install -r requirements.txt\n.venv/bin/python run.py\n# Defaults: http://127.0.0.1:8000 — override with OPENEXPLEE_HOST / OPENEXPLEE_PORT') +
    '<div class="card"><h3 style="margin-bottom:6px">System status (raw)</h3>' +
    '<pre class="code">' + esc(JSON.stringify({ health: health, engine: engine, stats: stats }, null, 2)) + '</pre>' +
    '<button class="btn btn-secondary btn-sm" onclick="route()">Refresh status</button></div>';
  view().querySelectorAll('[data-copy]').forEach(function (b) {
    b.addEventListener('click', function () { copyText(b.dataset.copy, b); });
  });
};

/* ---------- Settings ---------- */
ROUTES.settings = async function () {
  setTitle('Settings');
  const u = OE.user || {};
  view().innerHTML = pageHead('Settings', 'Account, defaults and data retention.') + skeletonRows(4);
  let settings = {}, err = null;
  try { settings = await apiGet('/api/settings'); if (settings && settings.settings) settings = settings.settings; }
  catch (e) { err = e; }
  const ret = settings.retention || {};
  view().innerHTML = pageHead('Settings', 'Account, defaults and data retention.') +
    (err && err.status !== 404 ? errorPanel(err, 'route()') : '') +
    (err && err.status === 404 ? '<div style="margin-bottom:16px">' + errorPanel(err) + '</div>' : '') +
    appearanceHtml() +
    '<div style="max-width:680px">' +
    '<div class="form-card section"><h3 style="margin-bottom:6px">Account</h3>' +
    '<p class="small muted" style="margin-top:0">Signed in as <strong>' + esc(u.email || '') + '</strong>. Email accounts for sending/receiving live in the <a href="#/email">Email section</a> — this card is only your OpenExplee login.</p>' +
    '<form id="acct-email-form">' + fieldHtml('acct-email', 'New login email', '<input class="input" id="acct-email" type="email" value="' + escAttr(u.email || '') + '" autocomplete="email">') +
    fieldHtml('acct-email-pw', 'Current password', '<input class="input" id="acct-email-pw" type="password" autocomplete="current-password">') +
    '<div id="acct-email-result"></div><button class="btn btn-secondary btn-sm" type="submit">Change email</button></form>' +
    '<form id="acct-pw-form" style="margin-top:20px">' + fieldHtml('acct-pw-current', 'Current password', '<input class="input" id="acct-pw-current" type="password" autocomplete="current-password">') +
    fieldHtml('acct-pw-new', 'New password', '<input class="input" id="acct-pw-new" type="password" autocomplete="new-password">', 'At least 8 characters. Changing it signs out your other sessions; this one stays signed in.') +
    '<div id="acct-pw-result"></div><button class="btn btn-secondary btn-sm" type="submit">Change password</button></form></div>' +
    '<form id="set-form" class="form-card section"><h3 style="margin-bottom:12px">General</h3>' +
    fieldHtml('set-name', 'Name', '<input class="input" id="set-name" value="' + escAttr(settings.name || u.name || '') + '" autocomplete="name">') +
    fieldHtml('set-limit', 'Default daily outreach limit', '<input class="input" id="set-limit" type="number" min="1" value="' + escAttr(settings.default_daily_limit || 40) + '">', 'Applied to new sequences unless a segment overrides it.') +
    '<div class="switch-row"><span><strong>Agent heartbeat</strong><div class="small muted">Every 15 min: priority replies → send approved → write drafts → prospect.</div></span><input type="checkbox" id="set-heartbeat" ' + (settings.heartbeat_enabled === false ? '' : 'checked') + ' style="width:20px;height:20px;accent-color:var(--accent)"></div>' +
    '<h3 style="margin:20px 0 12px">Data retention</h3>' +
    fieldHtml('set-ret-tasks', 'Keep task logs (days)', '<input class="input" id="set-ret-tasks" type="number" min="1" value="' + escAttr(ret.task_logs_days || 30) + '">') +
    fieldHtml('set-ret-cache', 'Keep search cache (days)', '<input class="input" id="set-ret-cache" type="number" min="1" value="' + escAttr(ret.search_cache_days || 7) + '">') +
    fieldHtml('set-ret-mem', 'Memory expiry (days, 0 = never)', '<input class="input" id="set-ret-mem" type="number" min="0" value="' + escAttr(ret.memory_days !== undefined ? ret.memory_days : 0) + '">') +
    '<div id="set-error"></div><button class="btn btn-primary" type="submit">Save settings</button></form>' +
    '<div class="card section"><h3 style="margin-bottom:6px">Engine &amp; keys</h3><p class="small muted">Provider keys, CLI connect status and engine priority live on one screen:</p><a class="btn btn-secondary btn-sm" href="#/models">Open Connect / Models</a></div>' +
    '<div class="card" style="border-color:var(--danger-border)"><h3 style="margin-bottom:6px;color:var(--danger)">Danger zone</h3>' +
    '<p class="small muted">Logging out ends this browser session. Account and data deletion are performed by the backend — if the endpoint is unavailable, this panel says so instead of pretending.</p>' +
    '<div class="row-actions"><button class="btn btn-secondary" id="set-logout">Log out</button>' +
    '<button class="btn btn-danger" id="set-delete">Delete my account &amp; data</button></div><div id="danger-result" style="margin-top:10px"></div></div></div>';
  document.getElementById('acct-email-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const out = document.getElementById('acct-email-result');
    await withBusy(btn, async function () {
      try {
        const r = await apiPut('/api/auth/account/email', {
          email: document.getElementById('acct-email').value.trim(),
          current_password: document.getElementById('acct-email-pw').value,
        });
        if (r && r.user) { OE.user = r.user; showApp(); }
        out.innerHTML = '<div class="small" style="color:var(--success);margin:8px 0">Login email updated — use the new email next time you sign in.</div>';
        toast('Login email changed', 'success');
      } catch (err) { out.innerHTML = errorPanel(err); }
    });
  });
  document.getElementById('acct-pw-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const out = document.getElementById('acct-pw-result');
    await withBusy(btn, async function () {
      try {
        const r = await apiPut('/api/auth/account/password', {
          current_password: document.getElementById('acct-pw-current').value,
          new_password: document.getElementById('acct-pw-new').value,
        });
        document.getElementById('acct-pw-current').value = '';
        document.getElementById('acct-pw-new').value = '';
        out.innerHTML = '<div class="small" style="color:var(--success);margin:8px 0">Password changed.' + (r && r.revoked_sessions ? ' ' + r.revoked_sessions + ' other session(s) were signed out.' : '') + '</div>';
        toast('Password changed', 'success');
      } catch (err) { out.innerHTML = errorPanel(err); }
    });
  });
  document.getElementById('set-form').addEventListener('submit', async function (e) {
    e.preventDefault();
    const btn = e.target.querySelector('button[type="submit"]');
    const body = {
      name: document.getElementById('set-name').value.trim(),
      default_daily_limit: Number(document.getElementById('set-limit').value) || 40,
      heartbeat_enabled: document.getElementById('set-heartbeat').checked,
      retention: {
        task_logs_days: Number(document.getElementById('set-ret-tasks').value) || 30,
        search_cache_days: Number(document.getElementById('set-ret-cache').value) || 7,
        memory_days: Number(document.getElementById('set-ret-mem').value) || 0,
      },
    };
    await withBusy(btn, async function () {
      try { await apiSave('/api/settings', body); toast('Settings saved', 'success'); }
      catch (err2) { document.getElementById('set-error').innerHTML = errorPanel(err2); }
    });
  });
  document.getElementById('set-logout').addEventListener('click', async function () {
    try { await apiPost('/api/auth/logout'); } catch (e) { /* ignore */ }
    OE.user = null; showAuth();
  });
  document.getElementById('set-delete').addEventListener('click', async function () {
    if (!(await confirmModal('Delete account and all data?', 'This permanently deletes your projects, leads, memories, email accounts and settings on this instance. This cannot be undone.', 'Delete everything'))) return;
    try {
      await apiDel('/api/auth/me');
      OE.user = null; showAuth(); toast('Account deleted', 'success');
    } catch (e) {
      document.getElementById('danger-result').innerHTML = errorPanel(e);
    }
  });
};

/* ---------- Boot ---------- */
wireShell();
bootApp();
