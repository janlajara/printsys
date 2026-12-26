const {readFileSync} = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
function node() {return {children:[],attributes:{},textContent:'',append(...v){this.children.push(...v)},replaceChildren(...v){this.children=v},setAttribute(k,v){this.attributes[k]=v},removeAttribute(k){delete this.attributes[k]}};}
const rows=node(),inherited=node(),status=node(),handlers={},requests=[];
const controls={groups:{selectedOptions:[]},roles:{selectedOptions:[]},is_active:{checked:true},is_superuser:{checked:false}};
const form={querySelector(s){return controls[s.match(/name="([^"]+)"/)[1]]},addEventListener(k,fn){handlers[k]=fn}};
const host={...node(),dataset:{accessPreview:'/preview/',userId:'1'},closest:()=>form,querySelector:s=>({'[data-access-rows]':rows,'[data-access-inherited]':inherited,'[data-access-status]':status})[s]};
const context={document:{readyState:'complete',querySelectorAll:()=>[host],createElement:node,addEventListener(){}},location:{href:'http://localhost/admin/'},URL,AbortController,
 fetch:(url,options)=>new Promise(resolve=>requests.push({url,options,resolve}))};
vm.runInNewContext(readFileSync('core/static/core/user_access.js','utf8'),context);
const settle=()=>new Promise(resolve=>setImmediate(resolve));
function respond(index,body,ok=true){requests[index].resolve({ok,headers:{get:()=> 'application/json'},json:async()=>body});}
(async()=>{
 respond(0,{rows:[],inherited:[]});await settle();assert.equal(rows.children[0].children[0].textContent,'No permissions assigned');
 controls.groups.selectedOptions=[{value:'2'}];handlers.change({target:{name:'groups'}});
 controls.roles.selectedOptions=[{value:'3'}];handlers.change({target:{name:'roles'}});
 assert(requests[1].options.signal.aborted);assert.equal(requests[2].url.searchParams.get('groups'),'2');assert.equal(requests[2].url.searchParams.get('roles'),'3');
 respond(2,{rows:[{label:'Items',level:'Read',sources:'<unsafe>'}],inherited:[{role:'Reader',group:'Team'}]});await settle();
 assert.equal(rows.children[0].children[2].textContent,'<unsafe>');assert.equal(inherited.children[0].textContent,'Reader · via Team');
 respond(1,{rows:[],inherited:[]});await settle();assert.equal(rows.children[0].children[0].textContent,'Items','Stale requests cannot replace current permissions');
 controls.roles.selectedOptions=[];handlers.change({target:{name:'roles'}});respond(3,{},false);await settle();assert.equal(rows.children[0].children[0].textContent,'Preview unavailable');
 handlers.change({target:{name:'groups'}});respond(4,{rows:[],inherited:[]});await settle();assert.equal(inherited.children[0].textContent,'No inherited roles');
 const groupHost={...host,dataset:{accessPreview:'/preview/'},querySelector:s=>s==='[data-access-inherited]'?null:host.querySelector(s),closest:()=>({...form,querySelector:s=>s.includes('roles')?{selectedOptions:[{value:'7'}]}:null})};
 context.document.querySelectorAll=()=>[groupHost];
 vm.runInNewContext(readFileSync('core/static/core/user_access.js','utf8'),context);
 const groupIndex=requests.length-1;
 assert.equal(requests[groupIndex].url.searchParams.get('roles'),'7');
 assert.equal(requests[groupIndex].url.searchParams.has('user'),false);
 assert.equal(requests[groupIndex].url.searchParams.has('groups'),false);
 respond(groupIndex,{rows:[{label:'Items',level:'Read',sources:'Group role'}],inherited:[]});await settle();
 assert.equal(rows.children[0].children[2].textContent,'Group role','Groups reuse the renderer without inherited role fields');
 assert(requests.every(r=>!r.options.method),'Preview never submits assignments');
 console.log('Passed live access preview, pending values, stale response protection, safe labels, empty and failure states.');
})().catch(error=>{console.error(error);process.exitCode=1});
