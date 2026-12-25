// The same modal controller handles server forms and staged, template-based forms.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const events={};let editor,submitted=0,focused='',valid=true;
const opener={isConnected:true,focus(){focused='opener';}};
function makeEditor(){
 const controls=[{name:'name',type:'text',value:'',focus(){focused='name';}},
  {name:'days',type:'checkbox',value:'1',checked:false},
  {name:'days',type:'checkbox',value:'2',checked:false},
  {name:'kind',type:'select-one',value:'work'}];
 const errors={hidden:true,textContent:'',focus(){focused='errors';}},message={textContent:''};
 return {elements:controls,errors,message,reportValidity:()=>valid,
  querySelector(s){return s==='[data-ui-local-errors]'?errors:s==='[data-ui-local-message]'?message:controls[0];},
  addEventListener(name,fn){assert.equal(name,'submit');this.submit=()=>fn({preventDefault(){}});}};
}
const body={replaceChildren(content){this.content=content;}};
const serverError={textContent:'old error',hidden:false},title={textContent:''};
const modal={open:false,dataset:{},attributes:{},setAttribute(k,v){this.attributes[k]=v;},
 matches:()=>true,showModal(){this.open=true;},close(){this.open=false;events.close({target:this});},
 querySelector(s){return s==='[data-ui-modal-title]'?title:s==='[data-ui-modal-error]'?serverError:s==='[data-ui-modal-body]'?body:null;}};
const template={content:{cloneNode(){editor=makeEditor();return {querySelector:()=>editor};}}};
const context={document:{activeElement:opener,getElementById:id=>id==='ui-modal'?modal:id==='editor'?template:null,
 addEventListener:(name,fn)=>events[name]=fn},FormData:class {constructor(form){this.form=form;}get(name){return this.form.elements.find(c=>c.name===name)?.value;}},WeakMap};
vm.runInNewContext(fs.readFileSync('core/static/core/modal.js','utf8'),context);
function open(overrides={}){return context.PrintsysModal.openLocal({template:'editor',title:'Edit period',size:'compact',
 values:{name:'<unsafe>',days:[2],kind:'paid'},message:'<img src=x>',onSubmit(){submitted++;},...overrides});}
open();assert.equal(modal.open,true);assert.equal(modal.dataset.size,'compact');assert.equal(title.textContent,'Edit period');
assert.equal(editor.elements[0].value,'<unsafe>');assert.equal(editor.message.textContent,'<img src=x>');
assert.equal(editor.elements[1].checked,false);assert.equal(editor.elements[2].checked,true);assert.equal(editor.elements[3].value,'paid');
assert.equal(serverError.hidden,true);assert.equal(focused,'name');
valid=false;editor.submit();assert.equal(submitted,0);assert.equal(modal.open,true);
valid=true;editor.submit();assert.equal(submitted,1);assert.equal(modal.open,false);assert.equal(focused,'opener');assert.equal(body.content,undefined);
open({onSubmit(){throw new Error('End must follow start.');}});editor.submit();assert.equal(modal.open,true);
assert.equal(editor.errors.hidden,false);assert.equal(editor.errors.textContent,'End must follow start.');assert.equal(focused,'errors');
assert.equal(editor.elements[0].value,'<unsafe>','Validation retains the staged form');
events.click({target:{closest:()=>({closest:()=>modal})},preventDefault(){}});assert.equal(modal.open,false);assert.equal(submitted,1);
let resolved=0;open({restoreFocus:()=>({focus(){resolved++;}})});modal.close();assert.equal(resolved,1,'Escape/close restores a replacement trigger');
assert.throws(()=>context.PrintsysModal.openLocal({template:'missing'}),/unavailable/);
console.log('Passed local modal initial values, safe text, native/domain validation, Cancel, cleanup and focus restoration.');
