/* OpenExplee UI helpers — escaping, toasts, modals, shared state renderers. */
'use strict';

function esc(s) {
  if (s === null || s === undefined) return '';
  return String(s).replace(/[&<>"']/g, function (c) {
    return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
  });
}
function escAttr(s) { return esc(s); }
function nl2br(s) { return esc(s).replace(/\n/g, '<br>'); }
function fmtDate(s) {
  if (!s) return '—';
  const d = new Date(s);
  if (isNaN(d.getTime())) return esc(String(s));
  return d.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}
function fmtNum(n) {
  if (n === null || n === undefined || n === '') return '—';
  const v = Number(n);
  return isNaN(v) ? esc(String(n)) : v.toLocaleString();
}
function initials(name) {
  const parts = String(name || '?').trim().split(/\s+/);
  return (parts[0][0] || '?').toUpperCase() + (parts[1] ? parts[1][0].toUpperCase() : '');
}
function parseJsonField(v, fallback) {
  if (v === null || v === undefined) return fallback;
  if (typeof v !== 'string') return v;
  try { return JSON.parse(v); } catch (e) { return fallback; }
}
function asLines(v) {
  const arr = parseJsonField(v, null);
  if (Array.isArray(arr)) return arr.map(String);
  if (typeof v === 'string' && v.trim()) return v.split('\n').map(function (s) { return s.trim(); }).filter(Boolean);
  return [];
}

function toast(message, kind) {
  const root = document.getElementById('toasts');
  const el = document.createElement('div');
  el.className = 'toast' + (kind ? ' ' + kind : '');
  el.setAttribute('role', 'status');
  el.textContent = message;
  root.appendChild(el);
  setTimeout(function () { el.remove(); }, kind === 'error' ? 7000 : 4000);
}

/* Modal: openModal(html, {wide}) -> element; closeModal() */
function openModal(html, opts) {
  opts = opts || {};
  const root = document.getElementById('modal-root');
  root.innerHTML = '<div class="modal-backdrop"><div class="modal' + (opts.wide ? ' wide' : '') + '" role="dialog" aria-modal="true">' + html + '</div></div>';
  const bd = root.firstElementChild;
  bd.addEventListener('mousedown', function (e) { if (e.target === bd) closeModal(); });
  const first = bd.querySelector('input,textarea,select,button');
  if (first) first.focus();
  return bd.querySelector('.modal');
}
function closeModal() { document.getElementById('modal-root').innerHTML = ''; }
document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeModal(); });

function confirmModal(title, bodyText, confirmLabel) {
  return new Promise(function (resolve) {
    const m = openModal(
      '<div class="modal-head"><h3>' + esc(title) + '</h3></div>' +
      '<p class="muted">' + esc(bodyText) + '</p>' +
      '<div class="row-actions" style="justify-content:flex-end;margin-top:16px">' +
      '<button class="btn btn-secondary" data-act="cancel">Cancel</button>' +
      '<button class="btn btn-danger" data-act="ok">' + esc(confirmLabel || 'Confirm') + '</button></div>'
    );
    m.querySelector('[data-act="cancel"]').addEventListener('click', function () { closeModal(); resolve(false); });
    m.querySelector('[data-act="ok"]').addEventListener('click', function () { closeModal(); resolve(true); });
  });
}

/* Disable a button + spinner text while an async action runs. */
async function withBusy(btn, fn) {
  if (!btn) return fn();
  const old = btn.textContent;
  btn.disabled = true; btn.textContent = 'Working…';
  try { return await fn(); }
  finally { btn.disabled = false; btn.textContent = old; }
}

/* Status -> pill class + label (semantic colors only). */
function statusKind(status) {
  const s = String(status || '').toLowerCase();
  if (['done', 'completed', 'active', 'connected', 'verified', 'found', 'sent', 'approved', 'ready', 'indexed', 'ok', 'healthy', 'interested', 'meeting', 'meetings'].includes(s)) return 'success';
  if (['running', 'searching', 'syncing', 'indexing', 'in_progress', 'info'].includes(s)) return 'info';
  if (['pending', 'pending_approval', 'queued', 'draft', 'warmup', 'warning', 'paused'].includes(s)) return 'warning';
  if (['failed', 'error', 'rejected', 'bounced', 'cancelled', 'not found', 'not_found', 'offline'].includes(s)) return 'danger';
  return '';
}
function statusPill(status) {
  if (status === null || status === undefined || status === '') return '<span class="pill">—</span>';
  const kind = statusKind(status);
  return '<span class="pill ' + kind + '">' + esc(String(status).replace(/_/g, ' ')) + '</span>';
}

function skeletonCards(n) {
  let h = '<div class="grid grid-4">';
  for (let i = 0; i < (n || 4); i++) h += '<div class="skel-card"><div class="skeleton" style="width:55%"></div><div class="skeleton" style="width:80%;min-height:28px"></div><div class="skeleton" style="width:40%"></div></div>';
  return h + '</div>';
}
function skeletonRows(n) {
  let h = '<div class="skel-card">';
  for (let i = 0; i < (n || 5); i++) h += '<div class="skeleton"></div>';
  return h + '</div>';
}

/* Honest backend-unavailable / error panel — never fake data. */
function errorPanel(err, retryFnName) {
  const is404 = err && err.status === 404;
  const title = is404 ? 'Backend module unavailable' : 'Something went wrong';
  const detail = err ? (err.path ? err.path + ' — ' : '') + (err.message || String(err)) : 'Unknown error';
  return '<div class="error-panel" role="alert"><div style="flex:1;min-width:220px">' +
    '<div class="ep-title">' + title + '</div>' +
    '<div class="small">' + (is404 ? 'This endpoint is not available yet — the backend lane for it may still be landing. No data has been faked in its place. ' : '') + esc(detail) + '</div></div>' +
    (retryFnName ? '<button class="btn btn-secondary btn-sm" onclick="' + retryFnName + '">Retry</button>' : '') +
    '</div>';
}
function emptyState(title, text, btnHtml) {
  return '<div class="empty-state"><div class="es-title">' + esc(title) + '</div><p>' + esc(text) + '</p>' + (btnHtml || '') + '</div>';
}
function fieldHtml(id, label, inputHtml, helper) {
  return '<div class="field"><label for="' + id + '">' + esc(label) + '</label>' + inputHtml +
    (helper ? '<div class="helper">' + esc(helper) + '</div>' : '') + '</div>';
}
function copyText(text, btn) {
  const done = function () { toast('Copied to clipboard', 'success'); };
  if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(text).then(done, function () { toast('Copy failed — select the text manually', 'error'); });
  else {
    const ta = document.createElement('textarea');
    ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand('copy'); done(); } catch (e) { toast('Copy failed — select the text manually', 'error'); }
    ta.remove();
  }
  if (btn) { const o = btn.textContent; btn.textContent = 'Copied'; setTimeout(function () { btn.textContent = o; }, 1500); }
}
