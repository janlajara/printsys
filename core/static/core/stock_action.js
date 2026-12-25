/* Live stock quantities/prices; the server validates and saves using Decimal. */
(() => {
    const number = n => n.toLocaleString(undefined, {maximumFractionDigits: 10});
    const money = (n, precise = false) => '₱' + n.toLocaleString(undefined, {
        minimumFractionDigits: 2, maximumFractionDigits: precise ? 10 : 2,
    });
    function update(form) {
        const config = JSON.parse(form.querySelector('#stock-action-config').textContent);
        const fields = form.elements;
        if (!config.packUnit) {
            fields.pack_quantity.disabled = true;
            fields.pack_quantity.value = '';
        }
        const packs = Math.max(0, Number(fields.pack_quantity.value) || 0);
        const units = Math.max(0, Number(fields.individual_quantity.value) || 0);
        const size = config.packUnit ? config.packSize : 1;
        const total = packs * (config.packUnit ? size : 0) + units;
        const breakdown = n => config.packUnit
            ? `${number(Math.floor(n / size))} ${Math.floor(n / size) === 1 ? config.packUnit : config.packPlural} + ${number(n % size)} ${n % size === 1 ? config.individualUnit : config.individualPlural}`
            : `${number(n)} ${n === 1 ? config.individualUnit : config.individualPlural}`;
        form.querySelector('[data-stock-quantity]').textContent = breakdown(total);
        const after = config.total + (config.action === 'Deposit' ? total : -total);
        form.querySelector('[data-stock-after]').textContent = after < 0 ? 'Exceeds current stock' : breakdown(after);
        if (!fields.unit_price) return;
        const individualOnly = units > 0 && packs === 0;
        const packOption = [...fields.price_unit.options].find(option => option.value === 'pack');
        if (packOption) packOption.disabled = individualOnly;
        if (individualOnly && fields.price_unit.value === 'pack') {
            if (fields.unit_price.value !== '') {
                fields.unit_price.value = Number((Number(fields.unit_price.value) / size).toFixed(10));
            }
            fields.price_unit.value = 'individual';
        }
        const value = fields.unit_price.value;
        const price = Number(value);
        const valid = value !== '' && Number.isFinite(price) && price >= 0;
        const individual = fields.price_unit.value === 'pack' ? price / size : price;
        form.querySelector('[data-stock-equivalent]').textContent = valid
            ? (config.packUnit ? `${money(individual * size, true)} / ${config.packUnit} = ` : '') + `${money(individual, true)} / ${config.individualUnit}`
            : 'Enter a price to see its equivalent.';
        form.querySelector('[data-stock-worth]').textContent = valid ? money(individual * total) : '—';
    }
    document.addEventListener('input', event => {
        const form = event.target.closest('[data-stock-action]');
        if (form) update(form);
    });
    document.addEventListener('change', event => {
        const form = event.target.closest('[data-stock-action]');
        if (!form) return;
        if (event.target.name === 'price_unit' && form.elements.unit_price.value !== '') {
            const config = JSON.parse(form.querySelector('#stock-action-config').textContent);
            const factor = event.target.value === 'pack' ? config.packSize : 1 / config.packSize;
            form.elements.unit_price.value = Number((Number(form.elements.unit_price.value) * factor).toFixed(10));
        }
        update(form);
    });
    const init = () => document.querySelectorAll('[data-stock-action]').forEach(update);
    document.addEventListener('htmx:afterSwap', init);
    document.addEventListener('DOMContentLoaded', init);
})();
