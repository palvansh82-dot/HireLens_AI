/* HireLens AI – shared UI behaviour: toasts, back button, sidebar, forms, count-up. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var meta = $('meta[name="csrf-token"]');
  var HL = window.HL = { reduce: reduce, csrf: meta ? meta.content : '' };

  /* fetch wrapper that always sends the CSRF token */
  HL.fetch = function (url, opts) {
    opts = opts || {};
    opts.credentials = 'same-origin';
    opts.headers = Object.assign({ 'X-CSRF-Token': HL.csrf }, opts.headers || {});
    return fetch(url, opts);
  };

  /* Toasts */
  var ICON = {
    success: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>',
    error: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>',
    info: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>'
  };
  function dismiss(t) {
    if (!t || t.dataset.closing) return;
    t.dataset.closing = '1';
    t.classList.add('out');
    setTimeout(function () { t.remove(); }, reduce ? 0 : 220);
  }
  function arm(t) {
    var close = $('.toast-close', t);
    if (close) close.addEventListener('click', function () { dismiss(t); });
    setTimeout(function () { dismiss(t); }, t.classList.contains('toast-error') ? 8000 : 5000);
  }
  HL.toast = function (message, type) {
    type = type || 'info';
    var box = $('#toasts');
    if (!box) return;
    var t = document.createElement('div');
    t.className = 'toast toast-' + type;
    t.setAttribute('role', 'status');
    var icon = document.createElement('span'); icon.className = 'toast-icon'; icon.innerHTML = ICON[type] || ICON.info;
    var p = document.createElement('p'); p.textContent = message;
    var b = document.createElement('button'); b.type = 'button'; b.className = 'toast-close'; b.setAttribute('aria-label', 'Dismiss'); b.textContent = '×';
    t.appendChild(icon); t.appendChild(p); t.appendChild(b);
    box.appendChild(t); arm(t);
  };
  $$('.toast').forEach(arm);

  /* Back buttons: go back if the previous page is ours, otherwise use the fallback URL */
  $$('[data-back]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var sameSite = document.referrer && new URL(document.referrer).origin === location.origin;
      if (sameSite && history.length > 1) history.back(); else location.href = btn.dataset.back;
    });
  });

  /* Sidebar (mobile) */
  $$('[data-sidebar-open]').forEach(function (b) { b.addEventListener('click', function () { document.body.classList.add('nav-open'); }); });
  $$('[data-sidebar-close]').forEach(function (b) { b.addEventListener('click', function () { document.body.classList.remove('nav-open'); }); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') document.body.classList.remove('nav-open'); });

  /* Forms: loading state on submit, confirm for destructive actions */
  $$('form[data-loading]').forEach(function (form) {
    form.addEventListener('submit', function () {
      var btn = $('button[type="submit"]', form);
      if (!btn) return;
      setTimeout(function () { btn.classList.add('is-loading'); btn.disabled = true; }, 0);
    });
  });
  $$('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (e) { if (!window.confirm(form.dataset.confirm)) e.preventDefault(); });
  });
  window.addEventListener('pageshow', function (e) { // restore buttons after back/forward cache
    if (e.persisted) $$('.is-loading').forEach(function (b) { b.classList.remove('is-loading'); b.disabled = false; });
  });

  /* Show/hide password */
  $$('[data-toggle-password]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var input = document.getElementById(btn.dataset.togglePassword);
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
      btn.classList.toggle('on', show);
    });
  });

  /* Password strength meter (hint only; the server enforces the rules) */
  $$('[data-strength-for]').forEach(function (meter) {
    var input = document.getElementById(meter.dataset.strengthFor);
    var bars = $$('i', meter);
    input.addEventListener('input', function () {
      var v = input.value, score = 0;
      if (v.length >= 8) score++;
      if (/[A-Za-z]/.test(v) && /\d/.test(v)) score++;
      if (v.length >= 12) score++;
      if (/[^A-Za-z0-9]/.test(v) && v.length >= 8) score++;
      meter.dataset.level = v ? score : 0;
      bars.forEach(function (b, i) { b.classList.toggle('on', i < score && v.length > 0); });
    });
  });

  /* Number count-up (skipped when the person prefers reduced motion) */
  $$('[data-count]').forEach(function (el) {
    var target = parseFloat(el.dataset.count), dec = parseInt(el.dataset.decimals || '0', 10);
    if (isNaN(target) || reduce) return;
    var start = null, dur = 900;
    el.textContent = (0).toFixed(dec);
    function frame(ts) {
      if (start === null) start = ts;
      var t = Math.min((ts - start) / dur, 1), eased = 1 - Math.pow(1 - t, 3);
      el.textContent = (target * eased).toFixed(dec);
      if (t < 1) requestAnimationFrame(frame); else el.textContent = target.toFixed(dec);
    }
    setTimeout(function () { requestAnimationFrame(frame); }, 150 + (parseInt((el.closest('.stat') || {style: {}}).style.getPropertyValue ? el.closest('.stat').style.getPropertyValue('--i') : 0, 10) || 0) * 90);
  });
})();
