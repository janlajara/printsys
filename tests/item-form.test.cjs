const { readFileSync } = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
let listener;
let children = [];
const container = {
    querySelectorAll: () => [{ name: 'kvfield-attributes_Brand', value: 'Kept brand' }],
    replaceChildren: () => { children = []; },
    append: field => children.push(field),
};
vm.runInNewContext(readFileSync('core/static/core/item_form.js', 'utf8'), {
    document: {
        addEventListener: (_, fn) => { listener = fn; },
        getElementById: () => ({ textContent: JSON.stringify({1: ['Brand', '<script>key</script>']}) }),
        querySelector: () => container,
        createElement: tag => ({ tag, children: [], append(...items) { this.children.push(...items); } }),
    },
});
listener({ target: { matches: () => true, value: '1' } });
assert.equal(children.length, 2);
assert.equal(children[0].children[1].value, 'Kept brand');
assert.equal(children[1].children[0].textContent, '<script>key</script>');
assert.equal(children[0].children[0].htmlFor, children[0].children[1].id);
listener({ target: { matches: () => true, value: '' } });
assert.equal(children.length, 1);
assert.match(children[0].textContent, /Select a category/);
console.log('Passed category attribute creation, labels, retained values and safe text handling.');
