/* Research Hub: small progressive enhancements. Every feature also works without JS. */
(function () {
  'use strict';

  function getCookie(name) {
    var match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
    return match ? decodeURIComponent(match[1]) : '';
  }

  // --- Dark / light theme toggle ----------------------------------------
  var toggle = document.getElementById('themeToggle');
  function syncIcon() {
    if (!toggle) return;
    var dark = document.documentElement.getAttribute('data-bs-theme') === 'dark';
    var icon = toggle.querySelector('i');
    if (icon) icon.className = dark ? 'bi bi-sun' : 'bi bi-moon-stars';
  }
  if (toggle) {
    syncIcon();
    toggle.addEventListener('click', function () {
      var next = document.documentElement.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-bs-theme', next);
      try { localStorage.setItem('rh-theme', next); } catch (e) {}
      syncIcon();
    });
  }

  // --- Mobile sidebar ------------------------------------------------------
  document.querySelectorAll('[data-sidebar-open]').forEach(function (btn) {
    btn.addEventListener('click', function () { document.body.classList.add('sidebar-open'); });
  });
  document.querySelectorAll('[data-sidebar-close]').forEach(function (el) {
    el.addEventListener('click', function () { document.body.classList.remove('sidebar-open'); });
  });

  // --- Toast messages: auto-dismiss ---------------------------------------
  function dismiss(toast) {
    if (!toast || toast.classList.contains('leaving')) return;
    toast.classList.add('leaving');
    setTimeout(function () { toast.remove(); }, 350);
  }
  document.querySelectorAll('.rh-toast').forEach(function (toast, i) {
    toast.style.animationDelay = (i * 90) + 'ms';
    var close = toast.querySelector('.rh-toast-close');
    if (close) close.addEventListener('click', function () { dismiss(toast); });
    setTimeout(function () { dismiss(toast); }, 5000 + i * 90);
  });

  // --- Staggered entrance animation ----------------------------------------
  document.querySelectorAll('.stagger').forEach(function (group) {
    Array.prototype.forEach.call(group.children, function (child, i) {
      child.style.setProperty('--i', Math.min(i, 14));
    });
  });

  // --- Count-up numbers: <span data-count-to="12"> -------------------------
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.querySelectorAll('[data-count-to]').forEach(function (el) {
    var target = parseInt(el.getAttribute('data-count-to'), 10) || 0;
    if (reduce || target === 0) { el.textContent = target; return; }
    var start = null, duration = 900;
    function step(ts) {
      if (!start) start = ts;
      var p = Math.min((ts - start) / duration, 1);
      el.textContent = Math.round(target * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(step);
    }
    el.textContent = '0';
    requestAnimationFrame(step);
  });

  // --- "/" focuses the search box ------------------------------------------
  document.addEventListener('keydown', function (e) {
    if (e.key !== '/' || /input|textarea|select/i.test(document.activeElement.tagName)) return;
    var box = document.querySelector('.top-search input');
    if (box) { e.preventDefault(); box.focus(); }
  });

  // --- File drop zone shows the chosen file name ---------------------------
  document.querySelectorAll('.drop-zone').forEach(function (zone) {
    var input = zone.querySelector('input[type=file]');
    var label = zone.querySelector('[data-file-name]');
    if (!input) return;
    ['dragenter', 'dragover'].forEach(function (ev) { zone.addEventListener(ev, function () { zone.classList.add('dragover'); }); });
    ['dragleave', 'drop'].forEach(function (ev) { zone.addEventListener(ev, function () { zone.classList.remove('dragover'); }); });
    input.addEventListener('change', function () {
      if (label && input.files.length) label.textContent = input.files[0].name;
    });
  });

  // --- Confirm dangerous inline forms: <form data-confirm="Are you sure?"> --
  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      if (!window.confirm(form.getAttribute('data-confirm'))) event.preventDefault();
    });
  });

  // --- Simple show/hide toggles: <button data-toggle="#id"> ----------------
  document.querySelectorAll('[data-toggle]').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      e.preventDefault();
      var target = document.querySelector(btn.getAttribute('data-toggle'));
      if (!target) return;
      target.hidden = !target.hidden;
      var field = !target.hidden && target.querySelector('textarea, input:not([type=hidden])');
      if (field) field.focus();
    });
  });

  // --- Task board drag and drop (falls back to the move buttons) -----------
  var board = document.querySelector('[data-kanban]');
  if (board) {
    var dragged = null;
    board.querySelectorAll('.task-card[draggable=true]').forEach(function (card) {
      card.addEventListener('dragstart', function (e) {
        dragged = card;
        card.classList.add('dragging');
        e.dataTransfer.effectAllowed = 'move';
      });
      card.addEventListener('dragend', function () {
        card.classList.remove('dragging');
        dragged = null;
      });
    });

    function updateCounts() {
      board.querySelectorAll('.kanban-col').forEach(function (col) {
        var count = col.querySelectorAll('.task-card').length;
        var badge = col.querySelector('[data-count]');
        if (badge) badge.textContent = count;
        var empty = col.querySelector('[data-empty]');
        if (empty) empty.hidden = count > 0;
      });
    }

    board.querySelectorAll('.kanban-col').forEach(function (col) {
      col.addEventListener('dragover', function (e) {
        if (!dragged) return;
        e.preventDefault();
        col.classList.add('drag-over');
      });
      col.addEventListener('dragleave', function () { col.classList.remove('drag-over'); });
      col.addEventListener('drop', function (e) {
        e.preventDefault();
        col.classList.remove('drag-over');
        if (!dragged || dragged.closest('.kanban-col') === col) return;
        var card = dragged;
        var status = col.getAttribute('data-status');
        fetch(card.getAttribute('data-move-url'), {
          method: 'POST',
          headers: { 'X-CSRFToken': getCookie('csrftoken'), 'Accept': 'application/json' },
          body: new URLSearchParams({ status: status }),
          credentials: 'same-origin'
        }).then(function (r) { return r.json(); }).then(function (data) {
          if (!data.ok) throw new Error(data.error || 'failed');
          col.querySelector('[data-cards]').appendChild(card);
          card.querySelectorAll('[data-move-status]').forEach(function (b) {
            b.closest('form').hidden = b.value === status;
          });
          card.classList.toggle('is-done', status === 'done');
          updateCounts();
        }).catch(function () { window.location.reload(); });
      });
    });
  }
})();
