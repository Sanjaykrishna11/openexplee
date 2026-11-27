/* OpenExplee API helper — session cookie auth, honest errors. */
'use strict';

class ApiError extends Error {
  constructor(status, detail, path) {
    super(detail || ('HTTP ' + status));
    this.status = status;
    this.detail = detail;
    this.path = path;
  }
}

const OE = {
  user: null,
  projects: [],
  currentProjectId: null,
  engine: null,
  onUnauthorized: null,
};

function _storedProject() {
  try { return localStorage.getItem('oe_project_id'); } catch (e) { return null; }
}
function _storeProject(id) {
  try {
    if (id) localStorage.setItem('oe_project_id', String(id));
    else localStorage.removeItem('oe_project_id');
  } catch (e) { /* private mode */ }
}
OE.currentProjectId = _storedProject();
OE.setProject = function (id) { OE.currentProjectId = id ? String(id) : null; _storeProject(OE.currentProjectId); };
OE.currentProject = function () {
  return OE.projects.find(function (p) { return String(p.id) === String(OE.currentProjectId); }) || null;
};

async function api(method, path, body, opts) {
  opts = opts || {};
  const init = { method: method, credentials: 'include', headers: {} };
  if (body !== undefined && body !== null) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch (e) {
    throw new ApiError(0, 'Network error — is the OpenExplee server running? (' + e.message + ')', path);
  }
  if (res.status === 401 && !opts.allow401) {
    if (typeof OE.onUnauthorized === 'function') OE.onUnauthorized();
    throw new ApiError(401, 'Session expired — please log in again.', path);
  }
  const text = await res.text();
  let data = null;
  if (text) { try { data = JSON.parse(text); } catch (e) { data = text; } }
  if (!res.ok) {
    let detail = '';
    if (data && typeof data === 'object') detail = data.detail || data.message || data.error || '';
    if (Array.isArray(detail)) detail = detail.map(function (d) { return (d.loc ? d.loc.join('.') + ': ' : '') + (d.msg || ''); }).join('; ');
    if (!detail) detail = typeof data === 'string' && data ? data.slice(0, 300) : ('Request failed (HTTP ' + res.status + ')');
    throw new ApiError(res.status, String(detail), path);
  }
  return data;
}
const apiGet = function (p) { return api('GET', p); };
const apiPost = function (p, b) { return api('POST', p, b === undefined ? {} : b); };
const apiPut = function (p, b) { return api('PUT', p, b || {}); };
const apiPatch = function (p, b) { return api('PATCH', p, b || {}); };
const apiDel = function (p) { return api('DELETE', p); };

/* Save-with-PUT, fall back to PATCH — different lanes pick one; both are real calls. */
async function apiSave(path, body) {
  try { return await apiPut(path, body); }
  catch (e) { if (e.status === 405) return apiPatch(path, body); throw e; }
}

/* Normalise list responses: array | {items|results|data|leads|...: [...]} */
function asArray(res, keys) {
  if (Array.isArray(res)) return res;
  if (res && typeof res === 'object') {
    const ks = keys || ['items', 'results', 'data', 'rows', 'list'];
    for (const k of ks) if (Array.isArray(res[k])) return res[k];
    for (const k of Object.keys(res)) if (Array.isArray(res[k])) return res[k];
  }
  return [];
}
function qs(params) {
  const parts = [];
  for (const k of Object.keys(params || {})) {
    const v = params[k];
    if (v !== undefined && v !== null && v !== '') parts.push(encodeURIComponent(k) + '=' + encodeURIComponent(v));
  }
  return parts.length ? ('?' + parts.join('&')) : '';
}
function projectQs(extra) {
  const p = Object.assign({}, extra || {});
  if (OE.currentProjectId && p.project_id === undefined) p.project_id = OE.currentProjectId;
  return qs(p);
}
