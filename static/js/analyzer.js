/* Analyzer pages: file drop zone, viewer tabs and zoom. */
(function () {
  'use strict';
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  /* Drop zone: show chosen file name, allow drag and drop */
  var dz = $('[data-dropzone]');
  if (dz) {
    var input = $('input[type=file]', dz), title = $('[data-dz-title]', dz);
    var show = function () {
      if (input.files && input.files[0]) {
        var f = input.files[0];
        title.textContent = f.name + ' (' + (f.size / 1024 < 1024 ? Math.round(f.size / 1024) + ' KB' : (f.size / 1048576).toFixed(1) + ' MB') + ')';
        dz.classList.add('has-file');
        if (f.size > 10 * 1024 * 1024) HL.toast('That file is over 10 MB. Choose a smaller one.', 'error');
      }
    };
    input.addEventListener('change', show);
    ['dragenter', 'dragover'].forEach(function (ev) { dz.addEventListener(ev, function (e) { e.preventDefault(); dz.classList.add('drag'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { dz.addEventListener(ev, function () { dz.classList.remove('drag'); }); });
    dz.addEventListener('drop', function (e) {
      e.preventDefault();
      if (e.dataTransfer.files.length) { input.files = e.dataTransfer.files; show(); }
    });
  }

  /* Viewer: tabs + zoom */
  var viewer = $('[data-viewer]');
  if (viewer) {
    var frame = $('[data-frame]', viewer), label = $('[data-zoom-label]', viewer);
    var type = viewer.dataset.type, base = viewer.dataset.src, zoom = 100;
    var tabs = $$('[data-tab]', viewer), panes = $$('[data-pane]', viewer);
    tabs.forEach(function (t) {
      t.addEventListener('click', function () {
        tabs.forEach(function (x) { x.classList.toggle('active', x === t); });
        panes.forEach(function (p) { p.hidden = p.dataset.pane !== t.dataset.tab; });
        $('[data-zoom-controls]', viewer).style.visibility = t.dataset.tab === 'doc' ? 'visible' : 'hidden';
      });
    });
    function apply() {
      label.textContent = zoom + '%';
      frame.src = type === 'pdf' ? base + '#zoom=' + zoom : base + '?zoom=' + zoom;
    }
    $$('[data-zoom]', viewer).forEach(function (b) {
      b.addEventListener('click', function () {
        zoom = Math.min(200, Math.max(50, zoom + parseInt(b.dataset.zoom, 10)));
        apply();
      });
    });
  }
})();
