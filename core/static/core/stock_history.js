/* Live correction impact. Audited stock validation remains on the server. */
(() => {
    const update = form => {
        const config = JSON.parse(form.querySelector('#movement-correction-config').textContent);
        const sign = form.elements.movement_type.value === 'DEPOSIT' ? 1 : -1;
        const total = config.total - config.oldSigned + Number(form.elements.quantity.value || 0) * config.packSize * sign;
        const fmt = n => n.toLocaleString();
        form.querySelector('[data-correction-stock]').textContent = total < 0 ? 'Insufficient stock'
            : config.packUnit && config.itemPackSize > 1
                ? `${fmt(Math.floor(total / config.itemPackSize))} ${Math.floor(total / config.itemPackSize) === 1 ? config.packUnit : config.packPlural} + ${fmt(total % config.itemPackSize)} ${total % config.itemPackSize === 1 ? config.individualUnit : config.individualPlural}`
                : `${fmt(total)} ${total === 1 ? config.individualUnit : config.individualPlural}`;
    };
    ['input', 'change'].forEach(name => document.addEventListener(name, event => {
        const form = event.target.closest('[data-movement-correction]');
        if (form) update(form);
    }));
    const init = () => document.querySelectorAll('[data-movement-correction]').forEach(update);
    document.addEventListener('DOMContentLoaded', init);
    document.addEventListener('htmx:afterSwap', init);
})();
