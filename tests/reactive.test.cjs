// Run with: node tests/reactive.test.cjs
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');

const events = {};
const components = {};
const document = { addEventListener: (name, callback) => { events[name] = callback; } };
vm.runInNewContext(readFileSync(join(__dirname, '../core/static/core/reactive.js'), 'utf8'), {
    document, Alpine: { data: (name, component) => { components[name] = component; } },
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
