const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const events = {}, timers = new Map();
let now = 0, timerId = 0;
function element() {
    const e = {children:[],listeners:{},classList:{add(){},remove(){}},textContent:'',
        setAttribute(){}, append(...nodes){nodes.forEach(n=>n.parent=this);this.children.push(...nodes);},
        prepend(node){node.parent=this;this.children.unshift(node);},
        remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this);},
        addEventListener(name,fn){this.listeners[name]=fn;}, contains(node){return node===this||this.children.includes(node);}};
    return e;
}
const region = element();
let seeds = [{dataset:{},textContent:'<img src=x onerror=alert(1)>',remove(){seeds=[];}}];
vm.runInNewContext(readFileSync('core/static/core/toasts.js','utf8'),{
    document:{getElementById:()=>region,createElement:element,addEventListener:(n,fn)=>events[n]=fn,querySelectorAll:()=>seeds},
    performance:{now:()=>now},setTimeout:(fn,delay)=>{timers.set(++timerId,{fn,delay});return timerId;},clearTimeout:id=>timers.delete(id),Set,
});
events.DOMContentLoaded();
assert.equal(region.children.length,1);
assert.equal(region.children[0].children[1].children[1].textContent,'<img src=x onerror=alert(1)>');
events['htmx:afterSwap']();assert.equal(region.children.length,1);
let toast=region.children[0];now=1000;toast.listeners.mouseenter();assert.equal(timers.size,0);
now=3000;toast.listeners.focusin();toast.listeners.mouseleave();assert.equal(timers.size,0);
toast.listeners.focusout({relatedTarget:null});assert.equal([...timers.values()][0].delay,4000);
[...timers.values()][0].fn();assert.equal(region.children.length,0);
for(let i=0;i<4;i++)events['ui-toast']({detail:{title:'Saved',message:String(i)}});
assert.equal(region.children.length,3);
assert.equal(region.children[0].children[1].children[1].textContent,'3');
region.children[0].children[2].listeners.click();assert.equal(region.children.length,2);
console.log('Passed toast duration, combined hover/focus pause, dismiss, stacking, safe text and one-time message consumption.');
