// Run with: node tests/tabs.test.cjs
const { readFileSync } = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
let keydown;
const selected = [];
const focused = [];
const tabs = [0, 1, 2].map(index => ({
    focus: () => focused.push(index), click: () => selected.push(index),
    closest: () => group,
}));
const group = { querySelectorAll: () => tabs };
vm.runInNewContext(readFileSync('core/static/core/tabs.js', 'utf8'), {
    document: { addEventListener(name, handler) { assert.equal(name, 'keydown'); keydown = handler; } },
});
function press(key, index) {
    let prevented = false;
    keydown({ key, target: tabs[index], preventDefault() { prevented = true; } });
    return prevented;
}
assert.equal(press('ArrowRight', 2), true);
assert.equal(press('ArrowLeft', 0), true);
assert.equal(press('Home', 1), true);
assert.equal(press('End', 0), true);
assert.equal(press('Tab', 0), false);
assert.deepEqual(selected, [0, 2, 0, 2]);
assert.deepEqual(focused, selected);
keydown({ key: 'ArrowRight', target: { closest: () => null } });
console.log('Passed shared tab arrow keys, wrapping, Home/End, and unrelated-control checks.');
