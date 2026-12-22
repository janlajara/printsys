// Run with: node tests/admin-table.test.cjs
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const events = {};
const input = { value: 'Unapplied search', setAttribute(name, value) { this[name] = value; } };
const hidden = [];
const attributes = {};
const search = {
    querySelector: () => input,
    querySelectorAll: () => [...hidden],
    append: element => hidden.push(element),
    setAttribute: (name, value) => { attributes[name] = value; },
};
const parent = {};
const checkbox = {};
const calls = [];
const addLink = { href: 'http://localhost/admin/inventory/item/add/?_changelist_filters=q%3DOld' };
const region = {
    dataset: { resultsTarget: '#items-results', searchLabel: 'Search items' },
    querySelector: selector => selector === '#changelist-search' ? search
        : selector === '.result-list-wrapper' ? parent : {},
    querySelectorAll: selector => selector === 'tr input.action-select' ? [checkbox] : [],
};
vm.runInNewContext(readFileSync(join(__dirname, '../core/static/core/admin_table.js'), 'utf8'), {
    URL,
    document: {
        addEventListener: (name, callback) => { events[name] = callback; },
        querySelector: selector => {
            assert.equal(selector, '[data-ui-admin-list]', 'Table updates must leave the header breadcrumbs untouched');
            return region;
        },
        querySelectorAll: () => [addLink],
        createElement: () => {
            const element = { remove: () => hidden.splice(hidden.indexOf(element), 1) };
            return element;
        },
    },
    window: {
        location: { href: 'http://localhost/admin/inventory/item/?q=Paper&p=2&page_size=10&category__id__exact=1' },
        Actions: (checkboxes, options) => calls.push({ checkboxes, options }),
    },
    htmx: { process() {} },
});
events.DOMContentLoaded();
assert.equal(input.value, 'Unapplied search');
assert.equal(input['aria-label'], 'Search items');
assert.equal(attributes['hx-target'], '#items-results');
assert.equal(attributes['hx-get'], '/admin/inventory/item/');
assert.deepEqual(hidden.map(field => [field.name, field.value]), [['page_size', '10'], ['category__id__exact', '1']]);
events['htmx:afterSwap']({ detail: { target: { id: 'items-results' } } });
assert.equal(calls.length, 1);
assert.equal(calls[0].options.parent, parent);
assert.equal(calls[0].checkboxes[0], checkbox);
events['htmx:historyRestore']();
assert.equal(calls.length, 2);
assert.equal(hidden.length, 2);
assert.equal(new URL(addLink.href, 'http://localhost').searchParams.get('_changelist_filters'),
    'q=Paper&p=2&page_size=10&category__id__exact=1');
events['htmx:pushedIntoHistory']();
console.log('Passed preserved search/filter state and Unfold bulk-action initialization checks.');
