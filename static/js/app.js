/* Research Hub: small progressive enhancements. Every feature also works without JS. */
(function () {
  'use strict';

  function getCookie(name) {
    var match = document.cookie.match(new RegExp('(?:^|; )' + name + '=([^;]*)'));
    return match ? decodeURIComponent(match[1]) : '';
  }

  // Dark / light theme toggle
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
      document.dispatchEvent(new CustomEvent('rh:themechange', { detail: next }));
    });
  }

  // Copy-to-clipboard buttons: <button data-copy-target="#id">
  document.querySelectorAll('[data-copy-target]').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var target = document.querySelector(btn.getAttribute('data-copy-target'));
      if (!target || !navigator.clipboard) return;
      navigator.clipboard.writeText(target.textContent.trim()).then(function () {
        var original = btn.innerHTML;
        btn.innerHTML = '<i class="bi bi-check2"></i> Copied';
        setTimeout(function () { btn.innerHTML = original; }, 1500);
      });
    });
  });

  // Confirm dangerous inline forms: <form data-confirm="Are you sure?">
  document.querySelectorAll('form[data-confirm]').forEach(function (form) {
    form.addEventListener('submit', function (event) {
      if (!window.confirm(form.getAttribute('data-confirm'))) event.preventDefault();
    });
  });

  // Task board drag and drop. Falls back to the Move buttons without JS.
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
        if (empty) empty.classList.toggle('d-none', count > 0);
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
        var body = new URLSearchParams({ status: status });
        fetch(card.getAttribute('data-move-url'), {
          method: 'POST',
          headers: { 'X-CSRFToken': getCookie('csrftoken'), 'Accept': 'application/json' },
          body: body,
          credentials: 'same-origin'
        }).then(function (r) { return r.json(); }).then(function (data) {
          if (!data.ok) throw new Error(data.error || 'failed');
          col.querySelector('[data-cards]').appendChild(card);
          card.querySelectorAll('[data-move-status]').forEach(function (b) {
            b.closest('form').classList.toggle('d-none', b.value === status);
          });
          card.classList.toggle('opacity-75', status === 'done');
          updateCounts();
        }).catch(function () { window.location.reload(); });
      });
    });
  }
})();
