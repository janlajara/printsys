// Run with: node tests/modal.test.cjs
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const events = {};
const error = { textContent: '', hidden: true };
const title = { textContent: '' };
let cleared = 0;
let focused = 0;
let aborted = 0;
const body = { replaceChildren: () => { cleared += 1; }, closest: () => modal };
const modal = {
    dataset: {},
    open: false, attributes: {},
    setAttribute(name, value) { this.attributes[name] = value; },
    matches: selector => selector === '[data-ui-modal]',
    showModal() { this.open = true; },
    close() { this.open = false; events.close({ target: this }); },
    querySelector(selector) {
        if (selector === '[data-ui-modal-error]') return error;
        if (selector === '[data-ui-modal-title]') return title;
        if (selector === '[data-ui-modal-body]') return body;
        if (selector === '[data-modal-title]') return { dataset: { modalTitle: 'Edit record' } };
        return { focus: () => { focused += 1; } };
    },
};
vm.runInNewContext(readFileSync(join(__dirname, '../core/static/core/modal.js'), 'utf8'), {
    document: {
        addEventListener: (name, callback) => { events[name] = callback; },
        getElementById: id => id === 'ui-modal' ? modal : null,
    },
    WeakMap,
});
const request = status => ({ detail: { target: body, xhr: { status, abort: () => { aborted += 1; } } } });
const opened = request(200);
events['htmx:beforeRequest'](opened);
assert.equal(modal.open, true);
assert.equal(modal.attributes['aria-busy'], 'true');
assert.equal(cleared, 1);
events['htmx:afterSwap'](opened);
assert.equal(title.textContent, 'Edit record');
assert.equal(focused, 1);
events['htmx:afterRequest'](opened);
assert.equal(modal.attributes['aria-busy'], 'false');

const invalid = request(422);
events['htmx:beforeRequest'](invalid);
events['htmx:beforeSwap'](invalid);
assert.equal(invalid.detail.shouldSwap, true);
assert.equal(invalid.detail.isError, false);
events['htmx:afterRequest'](invalid);
assert.equal(modal.open, true);
assert.equal(error.hidden, true);

const failed = request(500);
events['htmx:beforeRequest'](failed);
events['htmx:afterRequest'](failed);
assert.equal(error.hidden, false);
assert.match(error.textContent, /try again/);
assert.equal(modal.open, true);
events['ui-modal-saved']({ detail: { modalId: 'ui-modal' } });
assert.equal(modal.open, false);

const first = request(200);
const latest = request(200);
events['htmx:beforeRequest'](first);
events['htmx:beforeRequest'](latest);
events['htmx:afterRequest'](first);
assert.equal(modal.attributes['aria-busy'], 'true');
events.click({ target: { closest: () => ({ closest: () => modal }) }, preventDefault() {} });
assert.equal(modal.open, false);
assert.equal(aborted, 1);
assert.equal(modal.attributes['aria-busy'], 'false');
console.log('Passed reusable modal loading, validation, failures, success, cancellation, and request race checks.');
