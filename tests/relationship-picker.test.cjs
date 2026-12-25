const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');

function node(tag = 'div') {
  return {tag, children: [], listeners: {}, attributes: {}, hidden: false, textContent: '', value: '', checked: false,
    setAttribute(k,v) {this.attributes[k]=v;}, removeAttribute(k) {delete this.attributes[k];},
    append(...nodes) {this.children.push(...nodes);}, replaceChildren(...nodes) {this.children=nodes;},
    addEventListener(k,fn) {(this.listeners[k]??=[]).push(fn);},
    dispatchEvent(e) {this.fire(e.type,e);}, fire(k,e={}) {(this.listeners[k]||[]).forEach(fn=>fn({target:this,preventDefault(){},...e}));},
    focus() {this.focused=true;}, click() {this.fire('click');},
    contains(target) {return target===this||this.children.some(n=>n.contains?.(target));},
    querySelector() {return this.children.find(n=>n.tag==='label')?.children[0];},
  };
}
function host(mode) {
  const e=node();e.dataset={mode,searchUrl:'http://localhost:8000/admin/core/user/relationships/roles/'};
  const map={};for(const key of ['picker-ui','picker-selected','picker-open','picker-dialog','picker-dropdown','picker-search','chip-search','picker-results','chip-results','picker-error','chip-error','picker-more','chip-more','picker-apply','picker-done','picker-fallback','picker-status'])map[key]=node();
  const cancel=node(),native=node('select');native.options=[{value:'1',text:'Stock operator',selected:true}];
  native.add=o=>native.options.push(o);Object.defineProperty(native,'selectedOptions',{get:()=>native.options.filter(o=>o.selected)});
  map['picker-dialog'].showModal=function(){this.open=true;};map['picker-dialog'].close=function(){this.open=false;this.fire('close');};
  e.querySelector=s=>s==='select'?native:map[s.slice(6,-1)];e.querySelectorAll=()=>[cancel];
  e.contains=target=>target===e||Object.values(map).includes(target);
  return {e,map,cancel,native};
}
const chips=host('chips'),list=host('list'),events={},timers=[];
chips.e.dataset.fieldTrigger='true';
let failures=false,fetches=[];
const context={
  document:{readyState:'complete',querySelectorAll:()=>[chips.e,list.e],createElement:node,addEventListener(k,fn){(events[k]??=[]).push(fn);}},
  Event:class {constructor(type){this.type=type;}},
  Option:class {constructor(text,value){this.text=text;this.value=value;this.selected=false;}},
  URL,AbortController,location:{href:'http://localhost:8000/admin/auth/group/1/change/'},
  setTimeout:fn=>{timers.push(fn);return timers.length;},clearTimeout(){},
  fetch:async(url,options)=>{fetches.push({url:String(url),options});if(failures)throw new Error('Network unavailable');return {ok:true,headers:{get:()=> 'application/json'},json:async()=>({results:[{id:'1',label:'Stock operator',detail:''},{id:'2',label:'<img src=x onerror=alert(1)>',detail:'Literal text only'}],more:false})};},
};
vm.runInNewContext(readFileSync('core/static/core/relationship_picker.js','utf8'),context);
const settle=async()=>{await new Promise(resolve=>setImmediate(resolve));};
(async()=>{
  assert.equal(list.map['picker-fallback'].hidden,true);
  list.map['picker-open'].click();await settle();assert.equal(list.map['picker-dialog'].open,true);
  let choice=list.map['picker-results'].children[1].children[0];choice.checked=true;choice.fire('change');
  assert.equal(list.native.selectedOptions.length,1,'Manage edits are staged');
  list.cancel.click();assert.equal(list.native.selectedOptions.length,1,'Cancel discards staged choices');
  list.map['picker-open'].click();await settle();choice=list.map['picker-results'].children[1].children[0];choice.checked=true;choice.fire('change');list.map['picker-apply'].click();
  assert.equal(list.native.selectedOptions.length,2);assert.equal(list.map['picker-dialog'].open,false);assert.equal(list.map['picker-status'].textContent,'Unsaved changes');
  assert.equal(list.map['picker-selected'].children[1].children[0].textContent,'<img src=x onerror=alert(1)>');
  chips.map['picker-ui'].fire('click',{target:{closest:()=>null}});await settle();
  assert.equal(chips.map['picker-open'].attributes['aria-expanded'],'true','Clicking the chip field opens its selector');
  chips.map['picker-done'].click();
  chips.map['picker-ui'].fire('click',{target:{closest:()=>chips.map['picker-open']}});
  assert.equal(chips.map['picker-dropdown'].hidden,true,'Button clicks do not reopen the field selector');
  chips.map['picker-open'].click();await settle();choice=chips.map['chip-results'].children[1].children[0];choice.checked=true;choice.fire('change');
  assert.equal(chips.native.selectedOptions.length,2,'Chips update the native form payload');choice.fire('change');assert.equal(chips.native.selectedOptions.length,2,'Choices cannot duplicate');
  chips.map['picker-selected'].children[1].children[1].click();assert.equal(chips.native.selectedOptions.length,1);
  chips.map['chip-search'].value='Stock';chips.map['chip-search'].fire('input');timers.at(-1)();await settle();assert(fetches.at(-1).url.includes('q=Stock'));
  chips.e.fire('keydown',{key:'Escape'});assert.equal(chips.map['picker-dropdown'].hidden,true);assert.equal(chips.map['picker-open'].attributes['aria-expanded'],'false');
  failures=true;chips.map['picker-open'].click();await settle();assert.equal(chips.map['chip-error'].hidden,false);assert.equal(chips.native.selectedOptions.length,1);
  assert(fetches.every(r=>!r.options.method),'Widget never submits assignment changes to the server');
  console.log('Passed relationship picker staging/cancel/apply, chip selection/removal, safe labels, duplicates, search, Escape, network failure and parent-form-only submission.');
})().catch(error=>{console.error(error);process.exitCode=1;});
