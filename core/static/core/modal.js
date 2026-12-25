/* Reusable HTMX dialog lifecycle; no page-specific form or model assumptions. */
(() => {
    const requests = new WeakMap();
    const localEditors = new WeakMap();
    const modalFor = event => (event.detail.target || event.detail.requestConfig?.target)
        ?.closest?.('[data-ui-modal]');
    const setError = (modal, message) => {
        const error = modal.querySelector('[data-ui-modal-error]');
        error.textContent = message;
        error.hidden = !message;
    };

    // Local staged forms share the same shell, rendering partials and close lifecycle.
    globalThis.PrintsysModal = {
        openLocal({template, title, size='', values={}, message='', onSubmit, restoreFocus,
                   modalId='ui-modal'}) {
            const modal=document.getElementById(modalId);
            const source=document.getElementById(template);
            if(!modal || !source)throw new Error('The local editor template is unavailable.');
            if(requests.has(modal))throw new Error('Wait for the current dialog request to finish.');
            const opener=document.activeElement;
            const content=source.content.cloneNode(true);
            const editor=content.querySelector('[data-ui-local-form]');
            if(!editor)throw new Error('The template must contain a shared local editor form.');
            for(const control of editor.elements){
                if(!Object.prototype.hasOwnProperty.call(values,control.name))continue;
                const value=values[control.name];
                if(control.type==='checkbox')control.checked=Array.isArray(value)?value.map(String).includes(control.value):Boolean(value);
                else control.value=value ?? '';
            }
            const copy=editor.querySelector('[data-ui-local-message]');
            if(copy)copy.textContent=message;
            const errors=editor.querySelector('[data-ui-local-errors]');
            editor.addEventListener('submit',event=>{
                event.preventDefault();
                if(!editor.reportValidity())return;
                try{
                    onSubmit(new FormData(editor));
                    modal.close();
                }catch(error){
                    errors.textContent=error.message || String(error);
                    errors.hidden=false;
                    errors.focus();
                }
            });
            setError(modal,'');
            modal.setAttribute('aria-busy','false');
            modal.querySelector('[data-ui-modal-title]').textContent=title;
            modal.dataset.size=size;
            modal.querySelector('[data-ui-modal-body]').replaceChildren(content);
            localEditors.set(modal,{restoreFocus:restoreFocus || (()=>opener?.isConnected?opener:null)});
            if(!modal.open)modal.showModal();
            editor.querySelector('input:not([type="hidden"]):not(:disabled):not([readonly]), select:not(:disabled), textarea:not(:disabled):not([readonly]), button')?.focus();
            return editor;
        }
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
        const local=localEditors.get(modal);
        localEditors.delete(modal);
        local?.restoreFocus()?.focus();
    }, true);
})();
