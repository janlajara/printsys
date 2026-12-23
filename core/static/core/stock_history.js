/* Keep edits attached to movement IDs when refreshed rows change formset indexes. */
(() => {
    const pending = new Map();
    const value = field => field.type === 'checkbox' ? field.checked
        : field.multiple ? [...field.selectedOptions].map(option => option.value) : field.value;
    const initial = field => field.type === 'checkbox' ? field.defaultChecked
        : field.tagName === 'SELECT'
            ? (field.multiple ? [...field.options].filter(option => option.defaultSelected).map(option => option.value)
                : ([...field.options].find(option => option.defaultSelected) || field.options[0])?.value || '')
            : field.defaultValue;
    const fields = root => [...root.querySelectorAll('input[name], select[name], textarea[name]')];
    function identity(field, root) {
        const match = field.name.match(/^(.*)-(\d+)-(.+)$/);
        if (!match || field.type === 'hidden') return null;
        const id = root.querySelector(`input[name="${match[1]}-${match[2]}-id"]`)?.value;
        return id ? `${id}:${match[3]}` : null;
    }
    document.addEventListener('htmx:beforeSwap', event => {
        const root = event.detail.target;
        if (!root?.matches?.('[data-stock-history]') || event.detail.xhr.status !== 200) return;
        const edits = new Map();
        fields(root).forEach(field => {
            const key = identity(field, root);
            if (key && JSON.stringify(value(field)) !== JSON.stringify(initial(field))) edits.set(key, value(field));
        });
        pending.set(root.id, edits);
    });
    document.addEventListener('htmx:afterSwap', () => {
        pending.forEach((edits, id) => {
            const root = document.getElementById(id);
            if (!root) return;
            fields(root).forEach(field => {
                const key = identity(field, root);
                if (!edits.has(key)) return;
                const saved = edits.get(key);
                if (field.type === 'checkbox') field.checked = saved;
                else if (field.multiple) [...field.options].forEach(option => { option.selected = saved.includes(option.value); });
                else field.value = saved;
            });
            pending.delete(id);
        });
    });
})();
