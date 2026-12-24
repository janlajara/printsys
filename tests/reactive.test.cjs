// Run with: node tests/reactive.test.cjs
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const events = {};
const components = {};
const document = { addEventListener: (name, callback) => { events[name] = callback; } };
const location = { href: 'http://localhost/admin/' };
const processed = [];
vm.runInNewContext(readFileSync(join(__dirname, '../core/static/core/reactive.js'), 'utf8'), {
    document, Alpine: { data: (name, component) => { components[name] = component; } },
    URL, window: { location }, htmx: { process: element => processed.push(element) },
});
events['alpine:init']();
const fields = {
    start_date: { value: '2026-01-01' }, end_date: { value: '2026-12-21' }, category: { value: '' },
};
const tabs = components.reportTabs();
tabs.$el = {
    dataset: { report: 'history', mode: 'export', summarySize: '6', historySize: '8' },
    querySelector: () => ({ elements: fields }),
};
tabs.$nextTick = callback => callback();
tabs.init();
assert.equal(tabs.exportMode, true);
assert.equal(tabs.requestedMode, 'export');
let submissions = 0;
tabs.toggleExport({ form: { requestSubmit: () => { submissions += 1; } } });
assert.equal(tabs.requestedMode, 'dashboard');
assert.equal(submissions, 1);
// The rendered mode changes after the successful response, not before it.
assert.equal(tabs.exportMode, true);
const applied = { start_date: '2026-01-01', end_date: '2026-12-21', category: '' };
tabs.update({ report: 'history', mode: 'dashboard', summary_size: 6, history_size: 8, filters: applied });
assert.equal(tabs.exportMode, false);
assert.equal(tabs.filtersDirty, false);
fields.category.value = '2';
// Paging an applied report must not enable download with unapplied form edits.
tabs.update({ report: 'history', mode: 'export', summary_size: 6, history_size: 8, filters: applied });
assert.equal(tabs.filtersDirty, true);
tabs.update({ report: 'history', mode: 'export', summary_size: 6, history_size: 8,
    filters: { ...applied, category: '2' } });
assert.equal(tabs.filtersDirty, false);
console.log('Passed Export mode, form submission, and unapplied-filter state checks.');

const tableRegion = components.reactiveRegion();
tableRegion.$el = { dataset: { errorMessage: 'The table could not be updated. Please try again.' } };
tableRegion.finish({ detail: { xhr: { status: 500 } } });
assert.equal(tableRegion.error, 'The table could not be updated. Please try again.');
tableRegion.error = '';
tableRegion.finish({ detail: { xhr: { status: 200 } } });
assert.equal(tableRegion.error, '');
console.log('Passed shared table request-error handling checks.');

// After updating one report, controls in its sibling must use current applied state.
const attributes = {};
const sizeSelect = {
    dataset: { panel: 'history', pageParameter: 'history_page', sizeParameter: 'history_size' },
    getAttribute: name => attributes[name],
    setAttribute: (name, value) => { attributes[name] = value; },
};
const pageAttributes = {};
const pageLink = {
    dataset: { panel: 'history', pageParameter: 'history_page', page: '2' },
    getAttribute: name => pageAttributes[name],
    setAttribute: (name, value) => { pageAttributes[name] = value; },
};
document.querySelectorAll = selector => selector === '[data-ui-table-size]' ? [sizeSelect]
    : selector === '[data-ui-pagination]' ? [pageLink] : [];
location.href = 'http://localhost/admin/?summary_page=2&history_page=3&summary_size=25&history_size=8&category=7&report=summary';
events['htmx:afterSwap']();
const sizeUrl = new URL(attributes['hx-get'], location.href);
assert.equal(sizeUrl.searchParams.get('summary_page'), '2');
assert.equal(sizeUrl.searchParams.get('summary_size'), '25');
assert.equal(sizeUrl.searchParams.get('category'), '7');
assert.equal(sizeUrl.searchParams.get('history_page'), '1');
assert.equal(sizeUrl.searchParams.has('history_size'), false);
assert.equal(sizeUrl.searchParams.get('panel'), 'history');
assert.equal(sizeUrl.searchParams.get('report'), 'history');
const pageUrl = new URL(pageAttributes['hx-get'], location.href);
assert.equal(pageUrl.searchParams.get('summary_page'), '2');
assert.equal(pageUrl.searchParams.get('summary_size'), '25');
assert.equal(pageUrl.searchParams.get('history_page'), '2');
assert.equal(pageUrl.searchParams.get('history_size'), '8');
assert.equal(processed.length, 2);
console.log('Passed shared dashboard paging and page-size state synchronization checks.');
