const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const listeners={};let document;
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.hidden=false;this.textContent='';}
 append(...children){for(const child of children){child.parent=this;this.children.push(child);}}
 replaceChildren(...children){this.children=[];this.append(...children);}
 setAttribute(key,value){this.attrs[key]=value;if(key==='id')this.id=value;}
 getAttribute(key){return this.attrs[key];}
 querySelectorAll(selector){return this.children.flatMap(c=>[...(selector==='[data-ui-expand]'&&'data-ui-expand' in c.attrs?[c]:[]),...c.querySelectorAll(selector)]);}
 closest(selector){return selector==='[data-ui-expand]'&&'data-ui-expand' in this.attrs?this:this.parent?.closest(selector);}
 focus(){document.activeElement=this;}
}
const root=new Element('root');
function find(id,node=root){if(node.id===id)return node;for(const child of node.children){const match=find(id,child);if(match)return match;}}
document={activeElement:null,createElement:tag=>new Element(tag),addEventListener:(name,fn)=>listeners[name]=fn,getElementById:find,querySelectorAll:s=>root.querySelectorAll(s)};
const context={document,window:{},Node:Element};vm.runInNewContext(fs.readFileSync('core/static/core/accordion.js','utf8'),context);
const container=new Element('div');root.append(container);const checkbox=new Element('input');
const rows=[{key:'employee-a',label:'Employee A',expandable:true,cells:['8 h',checkbox],detail:new Element('div')},{key:'rest-b',label:'Rest',expandable:false,cells:['—',''],detail:null}];
const render=items=>context.window.PrintsysAccordion.render({container,id:'attendance',label:'Attendance',columns:[{label:'Employee'},{label:'Hours',numeric:true},{label:'Select'}],rows:items});
render(rows);let trigger=find('attendance-employee-a-trigger');assert.equal(trigger.getAttribute('aria-expanded'),'false');assert.equal(find('attendance-employee-a-detail').hidden,true);
listeners.click({target:trigger});assert.equal(find('attendance-employee-a-detail').hidden,false);
listeners.click({target:checkbox});assert.equal(find('attendance-employee-a-detail').hidden,false);
trigger.focus();render(rows.slice().reverse());assert.equal(find('attendance-employee-a-detail').hidden,false);assert.equal(document.activeElement.id,'attendance-employee-a-trigger');assert.equal(find('attendance-rest-b-trigger'),undefined);
listeners.click({target:find('attendance-employee-a-trigger')});assert.equal(find('attendance-employee-a-detail').hidden,true);
render([rows[1]]);assert.equal(find('attendance-employee-a-detail'),undefined);
console.log('Passed accordion expansion, independent selection, stable-key reorder, focus restoration, collapse and non-expandable-row checks.');
