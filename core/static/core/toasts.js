/* Shared success toasts for Django redirects and reactive action responses. */
(() => {
    const active = new Set();
    function show({title = 'Success', message = ''} = {}) {
        const region = document.getElementById('ui-toast-region');
        if (!region || !message) return;
        const toast = document.createElement('div');
        toast.className = 'ui-toast';
        const icon = document.createElement('span');
        icon.className = 'ui-toast-icon';
        icon.textContent = '✓';
        icon.setAttribute('aria-hidden', 'true');
        const copy = document.createElement('div');
        copy.className = 'ui-toast-copy';
        const heading = document.createElement('p');
        heading.className = 'ui-toast-title';
        heading.textContent = title;
        const body = document.createElement('p');
        body.className = 'ui-toast-message';
        body.textContent = message;
        copy.append(heading, body);
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'ui-toast-close';
        close.setAttribute('aria-label', 'Dismiss notification');
        close.textContent = '×';
        const progress = document.createElement('div');
        progress.className = 'ui-toast-progress';
        progress.setAttribute('aria-hidden', 'true');
        toast.append(icon, copy, close, progress);
        let remaining = 5000, started, timer;
        const reasons = new Set();
        const entry = {dismiss() {
            clearTimeout(timer);
            active.delete(entry);
            toast.remove();
        }};
        function resume(reason) {
            reasons.delete(reason);
            if (reasons.size) return;
            started = performance.now();
            timer = setTimeout(entry.dismiss, remaining);
            toast.classList.remove('ui-toast-paused');
        }
        function pause(reason) {
            if (!reasons.size) {
                clearTimeout(timer);
                remaining = Math.max(0, remaining - (performance.now() - started));
            }
            reasons.add(reason);
            toast.classList.add('ui-toast-paused');
        }
        toast.addEventListener('mouseenter', () => pause('hover'));
        toast.addEventListener('mouseleave', () => resume('hover'));
        toast.addEventListener('focusin', () => pause('focus'));
        toast.addEventListener('focusout', event => {
            if (!toast.contains(event.relatedTarget)) resume('focus');
        });
        close.addEventListener('click', entry.dismiss);
        active.add(entry);
        region.prepend(toast);
        while (active.size > 3) active.values().next().value.dismiss();
        resume('initial');
    }
    function consume() {
        document.querySelectorAll('[data-ui-toast-message]').forEach(seed => {
            show({title: seed.dataset.uiToastTitle || 'Success', message: seed.textContent.trim()});
            seed.remove();
        });
    }
    document.addEventListener('ui-toast', event => show(event.detail));
    document.addEventListener('DOMContentLoaded', consume);
    document.addEventListener('htmx:afterSwap', consume);
})();
