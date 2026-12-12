/**
 * MaterialHub Workspace UX helpers
 * - Button loading states
 */
(function () {
  function initLoadingButtons() {
    document.addEventListener('submit', function (e) {
      const form = e.target;
      if (!(form instanceof HTMLFormElement)) return;
      const btn = form.querySelector('button[type="submit"], input[type="submit"]');
      if (!btn || btn.disabled || btn.classList.contains('mh-loading')) return;
      btn.classList.add('mh-loading');
      btn.disabled = true;
      const original = btn.innerHTML;
      btn.dataset.originalHtml = original;
      if (btn.tagName === 'BUTTON') {
        btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> ' + (btn.textContent.trim() || 'Working…');
      }
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    initLoadingButtons();
  });
})();
