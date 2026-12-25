/* Read-only preview of the current form's pending access assignments. */
(() => {
  function init(root = document) {
    root.querySelectorAll('[data-user-access-preview]').forEach(host => {
      if (host.dataset.previewReady) return;
      const form = host.closest('form');
      if (!form) return;
      host.dataset.previewReady = 'true';
      const rows = host.querySelector('[data-access-rows]');
      const inherited = host.querySelector('[data-access-inherited]');
      const status = host.querySelector('[data-access-status]');
      let controller;
      function text(tag, value, className) {
        const node = document.createElement(tag);
        node.textContent = value;
        if (className) node.className = className;
        return node;
      }
      function empty(message) {
        const row = document.createElement('tr'), cell = text('td', message, 'ui-muted');
        cell.colSpan = 3; row.append(cell); rows.replaceChildren(row);
      }
      async function refresh() {
        controller?.abort();
        const active = new AbortController(); controller = active;
        const url = new URL(host.dataset.userAccessPreview, location.href);
        for (const name of ['groups', 'roles']) {
          for (const option of form.querySelector(`select[name="${name}"]`)?.selectedOptions || []) url.searchParams.append(name, option.value);
        }
        if (host.dataset.userId) url.searchParams.set('user', host.dataset.userId);
        url.searchParams.set('active', form.querySelector('[name="is_active"]')?.checked === false ? '' : '1');
        url.searchParams.set('superuser', form.querySelector('[name="is_superuser"]')?.checked ? '1' : '');
        status.textContent = 'Updating preview…'; host.setAttribute('aria-busy', 'true');
        try {
          const response = await fetch(url, {credentials: 'same-origin', signal: active.signal, headers: {'Accept': 'application/json'}});
          if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw new Error('Preview unavailable');
          const body = await response.json();
          if (controller !== active) return;
          rows.replaceChildren();
          for (const grant of body.rows) {
            const row = document.createElement('tr');
            for (const value of [grant.label, grant.level, grant.sources]) row.append(text('td', value));
            rows.append(row);
          }
          if (!body.rows.length) empty('No permissions assigned');
          inherited.replaceChildren();
          for (const grant of body.inherited) inherited.append(text('span', grant.role + ' · via ' + grant.group, 'ui-access-pill'));
          if (!body.inherited.length) inherited.append(text('span', 'No inherited roles', 'ui-muted'));
          status.textContent = 'Preview · Save to apply changes';
        } catch (error) {
          if (controller !== active || error.name === 'AbortError') return;
          empty('Preview unavailable'); inherited.replaceChildren(text('span', 'Preview unavailable', 'ui-muted'));
          status.textContent = 'Could not update preview. Change an assignment to retry.';
        } finally {
          if (controller === active) host.removeAttribute('aria-busy');
        }
      }
      form.addEventListener('change', event => {
        if (['groups', 'roles', 'is_active', 'is_superuser'].includes(event.target.name)) refresh();
      });
      refresh();
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => init()); else init();
  document.addEventListener('htmx:afterSwap', event => init(event.target));
})();
