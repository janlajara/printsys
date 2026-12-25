/* Shared list/chips relationship picker. Native select remains the form value. */
(() => {
  function init(root = document) {
    root.querySelectorAll('[data-relationship-picker]').forEach(host => {
      if (host.dataset.ready) return;
      host.dataset.ready = 'true';
      const native = host.querySelector('select'), ui = host.querySelector('[data-picker-ui]');
      if (!native || native.disabled) return;
      const isList = host.dataset.mode === 'list';
      const selected = host.querySelector('[data-picker-selected]'), open = host.querySelector('[data-picker-open]');
      const modal = host.querySelector('[data-picker-dialog]'), dropdown = host.querySelector('[data-picker-dropdown]');
      const search = host.querySelector(isList ? '[data-picker-search]' : '[data-chip-search]');
      const results = host.querySelector(isList ? '[data-picker-results]' : '[data-chip-results]');
      const error = host.querySelector(isList ? '[data-picker-error]' : '[data-chip-error]');
      const more = host.querySelector(isList ? '[data-picker-more]' : '[data-chip-more]');
      const labels = new Map([...native.options].map(o => [o.value, {label: o.text, detail: ''}]));
      let staged = new Set(), page = 1, controller, timer, currentRows = [];
      const values = () => new Set([...native.selectedOptions].map(o => o.value));
      const text = (tag, value, cls) => { const n = document.createElement(tag); n.textContent = value; if (cls) n.className = cls; return n; };
      function commit(next) {
        for (const id of next) if (![...native.options].some(o => o.value === id)) native.add(new Option(labels.get(id)?.label || id, id));
        [...native.options].forEach(o => o.selected = next.has(o.value));
        native.dispatchEvent(new Event('change', {bubbles: true}));
        host.querySelector('[data-picker-status]').textContent = 'Unsaved changes'; paint();
      }
      function paint() {
        selected.replaceChildren(); const chosen = [...values()];
        if (!chosen.length) selected.append(text('span', 'None selected', 'ui-muted'));
        const limit = isList ? chosen.length : 3;
        chosen.slice(0, limit).forEach(id => {
          const row = text('span', '', isList ? 'ui-picker-row' : 'ui-access-pill'), copy = text('span', labels.get(id)?.label || id);
          if (isList && labels.get(id)?.detail) copy.append(text('small', labels.get(id).detail, 'ui-muted'));
          const remove = text('button', '×', 'ui-picker-remove'); remove.type = 'button'; remove.setAttribute('aria-label', 'Remove ' + (labels.get(id)?.label || id));
          remove.addEventListener('click', () => { const next = values(); next.delete(id); commit(next); open.focus(); }); row.append(copy, remove); selected.append(row);
        });
        if (!isList && chosen.length > limit) { const expand = text('button', '+' + (chosen.length - limit) + ' more', 'ui-picker-add'); expand.type = 'button'; expand.addEventListener('click', () => open.click()); selected.append(expand); }
      }
      function showRows() {
        results.replaceChildren(); if (!currentRows.length) results.append(text('p', 'No matches found.', 'ui-muted'));
        currentRows.forEach(record => {
          const row = document.createElement('label'); row.className = 'ui-picker-option'; const check = document.createElement('input'); check.type = 'checkbox'; check.checked = staged.has(record.id);
          const copy = text('span', record.label); if (record.detail) copy.append(text('small', record.detail, 'ui-muted'));
          check.addEventListener('change', () => { if (check.checked) staged.add(record.id); else staged.delete(record.id); if (!isList) commit(staged); }); row.append(check, copy); results.append(row);
        });
      }
      async function load(append = false) {
        controller?.abort(); controller = new AbortController(); const active = controller; error.hidden = true; results.setAttribute('aria-busy', 'true');
        if (!append) { page = 1; currentRows = []; }
        try {
          const url = new URL(host.dataset.searchUrl, location.href); url.searchParams.set('q', search.value); url.searchParams.set('page', page);
          const response = await fetch(url, {credentials: 'same-origin', signal: active.signal, headers: {'Accept': 'application/json'}});
          if (!response.ok || !response.headers.get('content-type')?.includes('application/json')) throw new Error('Choices could not be loaded. Close and reopen to retry.');
          const body = await response.json(); if (controller !== active) return;
          for (const record of body.results) labels.set(record.id, record); currentRows = append ? [...currentRows, ...body.results] : body.results;
          more.hidden = !body.more; showRows(); paint();
        } catch (e) { if (e.name !== 'AbortError') { error.textContent = e.message; error.hidden = false; } }
        finally { if (controller === active) results.removeAttribute('aria-busy'); }
      }
      function close() { controller?.abort(); clearTimeout(timer); if (isList && modal.open) modal.close(); dropdown.hidden = true; open.setAttribute('aria-expanded', 'false'); open.focus(); }
      open.setAttribute('aria-haspopup', 'dialog'); open.setAttribute('aria-expanded', 'false');
      open.addEventListener('click', () => { staged = values(); search.value = ''; if (isList) modal.showModal(); else dropdown.hidden = false; open.setAttribute('aria-expanded', 'true'); load(); search.focus(); });
      if (host.dataset.fieldTrigger === 'true') {
        ui.addEventListener('click', event => { if (!event.target.closest('button')) open.click(); });
      }
      host.querySelectorAll('[data-picker-cancel]').forEach(b => b.addEventListener('click', close));
      modal.addEventListener('close', () => { controller?.abort(); clearTimeout(timer); open.setAttribute('aria-expanded', 'false'); open.focus(); });
      host.querySelector('[data-picker-apply]').addEventListener('click', () => { commit(staged); close(); }); host.querySelector('[data-picker-done]').addEventListener('click', close);
      more.addEventListener('click', () => { page++; load(true); }); search.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => load(), 180); });
      search.addEventListener('keydown', e => { if (e.key === 'ArrowDown') { e.preventDefault(); results.querySelector('input')?.focus(); } });
      host.addEventListener('keydown', e => { if (e.key === 'Escape' && !dropdown.hidden) { e.preventDefault(); close(); } });
      document.addEventListener('pointerdown', e => { if (!isList && !dropdown.hidden && !host.contains(e.target)) close(); });
      host.querySelector('[data-picker-fallback]').hidden = true; ui.hidden = false; paint();
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => init()); else init();
  document.addEventListener('htmx:afterSwap', e => init(e.target));
})();
