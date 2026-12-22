/* Rebuild category attributes with text nodes; retain values for common keys. */
document.addEventListener('change', event => {
    if (!event.target.matches('[data-ui-item-category], #id_category')) return;
    const script = document.getElementById('item-category-attributes');
    const container = document.querySelector('.ui-attributes[data-ui-item-attributes]');
    if (!script || !container) return;
    const keys = JSON.parse(script.textContent)[event.target.value] || [];
    const values = Object.fromEntries([...container.querySelectorAll('input')]
        .map(input => [input.name.slice('kvfield-attributes_'.length), input.value]));
    container.replaceChildren();
    keys.forEach((key, index) => {
        const field = document.createElement('div');
        field.className = 'ui-attribute-field';
        const label = document.createElement('label');
        label.textContent = key;
        const input = document.createElement('input');
        input.type = 'text';
        input.name = 'kvfield-attributes_' + key;
        input.id = 'id_attributes-' + index;
        input.className = 'ui-input';
        input.value = values[key] || '';
        label.htmlFor = input.id;
        field.append(label, input);
        container.append(field);
    });
    if (!keys.length) {
        const help = document.createElement('p');
        help.className = 'ui-form-help';
        help.textContent = event.target.value ? 'This category has no attributes.' : 'Select a category to enter attributes.';
        container.append(help);
    }
});
