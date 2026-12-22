/* Keep native admin search, filters and actions around a shared reactive table. */
(() => {
    const syncControls = () => {
        const region = document.querySelector('[data-ui-admin-list]');
        if (!region) return;
        const current = new URL(window.location.href);
        document.querySelectorAll('.object-tools a[href]').forEach(link => {
            const url = new URL(link.href, current);
            if (url.pathname !== current.pathname + 'add/') return;
            if (current.search) url.searchParams.set('_changelist_filters', current.search.slice(1));
            else url.searchParams.delete('_changelist_filters');
            link.href = url.pathname + url.search;
        });
        const search = region.querySelector('#changelist-search');
        if (search) {
            search.action = current.pathname;
            search.querySelector('[name="q"]').setAttribute('aria-label', region.dataset.searchLabel);
            search.querySelectorAll('input[type="hidden"]').forEach(input => input.remove());
            for (const [name, value] of current.searchParams) {
                if (name === 'q' || name === 'p') continue;
                const input = document.createElement('input');
                input.type = 'hidden';
                input.name = name;
                input.value = value;
                search.append(input);
            }
            search.setAttribute('hx-get', current.pathname);
            search.setAttribute('hx-target', region.dataset.resultsTarget);
            search.setAttribute('hx-swap', 'outerHTML');
            htmx.process(search);
        }
        region.querySelectorAll('#changelist-filter a[href]').forEach(link => {
            if (link.getAttribute('href').startsWith('#')) return;
            const url = new URL(link.href, current);
            for (const key of ['q', 'o', 'page_size']) {
                if (current.searchParams.has(key)) url.searchParams.set(key, current.searchParams.get(key));
                else url.searchParams.delete(key);
            }
            url.searchParams.delete('p');
            link.href = url.pathname + url.search;
        });
    };

    const initActions = () => {
        const region = document.querySelector('[data-ui-admin-list]');
        if (!region) return;
        const checkboxes = region.querySelectorAll('tr input.action-select');
        if (checkboxes.length && window.Actions && region.querySelector('button[name="index"]')) {
            window.Actions(checkboxes, { parent: region.querySelector('.result-list-wrapper') });
        }
    };

    document.addEventListener('DOMContentLoaded', syncControls);
    document.addEventListener('htmx:pushedIntoHistory', syncControls);
    document.addEventListener('htmx:afterSwap', event => {
        syncControls();
        const region = document.querySelector('[data-ui-admin-list]');
        if (!region || event.detail.target?.id !== region.dataset.resultsTarget.slice(1)) return;
        initActions();
    });
    document.addEventListener('htmx:historyRestore', () => {
        syncControls();
        initActions();
    });
})();
