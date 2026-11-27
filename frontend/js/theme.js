/* OpenExplee theme system — "geist" (default) and "editorial".

   The boot script in index.html sets <html data-theme="..."> from
   localStorage before first paint, so there is no flash of the wrong theme.
   This file wires every [data-theme-opt] switcher (sidebar footer +
   Settings → Appearance), persists the choice locally AND to the account
   settings API (GET/PUT /api/settings/general, key "theme"), and syncs the
   account choice on login. Switching is instant: only the data-theme
   attribute changes; chart colors are CSS var() references and follow. */
'use strict';

const OE_THEMES = ['geist', 'editorial'];

function currentTheme() {
  return document.documentElement.dataset.theme === 'editorial' ? 'editorial' : 'geist';
}

function paintThemeOpts() {
  const cur = currentTheme();
  document.querySelectorAll('[data-theme-opt]').forEach(function (b) {
    b.setAttribute('aria-checked', String(b.dataset.themeOpt === cur));
  });
}

function setTheme(name, opts) {
  opts = opts || {};
  if (OE_THEMES.indexOf(name) === -1) name = 'geist';
  document.documentElement.dataset.theme = name;
  try { localStorage.setItem('oe_theme', name); } catch (e) { /* private mode */ }
  paintThemeOpts();
  if (opts.save !== false && typeof OE !== 'undefined' && OE.user) {
    /* Fire-and-forget: local state is already correct; the account copy is
       a cross-device convenience, never a blocker. */
    apiSave('/api/settings/general', { data: { theme: name } }).catch(function () {});
  }
}

async function syncThemeFromServer() {
  try {
    const r = await apiGet('/api/settings/general');
    const t = r && r.general && r.general.theme;
    if (OE_THEMES.indexOf(t) !== -1 && t !== currentTheme()) setTheme(t, { save: false });
    else paintThemeOpts();
  } catch (e) { paintThemeOpts(); }
}

/* Switcher markup — shared by the sidebar footer and Settings → Appearance.
   Swatches are plain spans (flat colours only): theme canvas + accent dot. */
function themeOptionsHtml(large) {
  const cur = currentTheme();
  const opt = function (name, label, desc, bg, dot) {
    return '<button type="button" class="theme-opt' + (large ? ' theme-opt-lg' : '') + '" role="radio" aria-checked="' + (cur === name) + '" data-theme-opt="' + name + '" title="Switch to the ' + label + ' theme">' +
      '<span class="theme-swatch" style="background:' + bg + '"><i style="background:' + dot + '"></i></span>' +
      '<span class="theme-opt-text"><strong>' + label + '</strong>' + (desc ? '<span>' + desc + '</span>' : '') + '</span></button>';
  };
  return '<div class="theme-switch" role="radiogroup" aria-label="Interface theme">' +
    opt('geist', 'Geist', large ? 'Clean zinc and teal, Geist type. Follows your system dark mode.' : '', '#FAFAFA', '#0B8F7A') +
    opt('editorial', 'Editorial', large ? 'Warm paper and ink, DM Sans with serif display headings.' : '', '#F7F6F2', '#EF765C') +
    '</div>';
}

function appearanceHtml() {
  return '<div class="card section" style="max-width:680px"><h3 style="margin-bottom:6px">Appearance</h3>' +
    '<p class="small muted" style="margin:0 0 12px">Choose the interface theme. It applies instantly, is saved to your account, and follows you across devices.</p>' +
    themeOptionsHtml(true) + '</div>';
}

/* One delegated listener drives every switcher instance, present and future. */
document.addEventListener('click', function (e) {
  const b = e.target.closest ? e.target.closest('[data-theme-opt]') : null;
  if (b) { e.preventDefault(); setTheme(b.dataset.themeOpt); }
});
document.addEventListener('DOMContentLoaded', paintThemeOpts);
