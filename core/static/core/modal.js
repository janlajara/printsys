/* Reusable HTMX dialog lifecycle; no page-specific form or model assumptions. */
(() => {
    const requests = new WeakMap();
    const modalFor = event => (event.detail.target || event.detail.requestConfig?.target)
        ?.closest?.('[data-ui-modal]');
    const setError = (modal, message) => {
        const error = modal.querySelector('[data-ui-modal-error]');
        error.textContent = message;
        error.hidden = !message;
    };

    document.addEventListener('htmx:beforeRequest', event => {
        const modal = modalFor(event);
        if (!modal) return;
        requests.set(modal, event.detail.xhr);
        setError(modal, '');
        modal.setAttribute('aria-busy', 'true');
        if (!modal.open) {
            modal.querySelector('[data-ui-modal-body]').replaceChildren();
            modal.querySelector('[data-ui-modal-title]').textContent = 'Details';
            delete modal.dataset.size;
            modal.showModal();
        }
    });
    document.addEventListener('htmx:beforeSwap', event => {
        if (modalFor(event) && event.detail.xhr.status === 422) {
            event.detail.shouldSwap = true;
            event.detail.isError = false;
        }
    });
    document.addEventListener('htmx:afterSwap', event => {
        const modal = modalFor(event);
        if (!modal?.open) return;
        const content = modal.querySelector('[data-modal-title]');
        if (content) {
            modal.querySelector('[data-ui-modal-title]').textContent = content.dataset.modalTitle;
            modal.dataset.size = content.dataset.modalSize || '';
        }
        modal.querySelector('[data-ui-modal-body] input:not([type="hidden"]):not(:disabled):not([readonly]), [data-ui-modal-body] textarea:not(:disabled):not([readonly]), [data-ui-modal-body] select:not(:disabled)')?.focus();
    });
    document.addEventListener('htmx:afterRequest', event => {
        const modal = modalFor(event);
        if (!modal || requests.get(modal) !== event.detail.xhr) return;
        requests.delete(modal);
        modal.setAttribute('aria-busy', 'false');
        const status = event.detail.xhr.status;
        if (modal.open && (status === 0 || (status >= 400 && status !== 422))) {
            setError(modal, 'Unable to complete this request. Please try again.');
        }
    });
    document.addEventListener('ui-modal-saved', event => {
        const modal = document.getElementById(event.detail.modalId || 'ui-modal');
        if (modal?.open) modal.close();
    });
    document.addEventListener('click', event => {
        const trigger = event.target.closest('[data-ui-modal-close]');
        const modal = trigger?.closest('[data-ui-modal]');
        if (modal) {
            event.preventDefault();
            modal.close();
        }
    });
    document.addEventListener('close', event => {
        const modal = event.target;
        if (!modal.matches?.('[data-ui-modal]')) return;
        requests.get(modal)?.abort();
        requests.delete(modal);
        modal.setAttribute('aria-busy', 'false');
        modal.querySelector('[data-ui-modal-body]').replaceChildren();
    }, true);
})();
