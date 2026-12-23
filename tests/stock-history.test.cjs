const {readFileSync}=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const events={};
function field(index,key,val,defaultValue=val,type='text') {return {name:`movements-${index}-${key}`,value:val,defaultValue,type,tagName:'INPUT'};}
function root(rows,inputs){return {id:'item-stock-history',matches:()=>true,querySelectorAll:()=>inputs,
    querySelector:selector=>{const index=selector.match(/movements-(\d+)-id/)[1];return {value:rows[index]};}};}
const old=root({0:'11',1:'10'},[field(0,'quantity','99','2'),field(1,'quantity','3'),{...field(1,'DELETE','on',undefined,'checkbox'),checked:true,defaultChecked:false}]);
const fresh=root({0:'12',1:'11',2:'10'},[field(0,'quantity','1'),field(1,'quantity','2'),field(2,'quantity','4'),{...field(2,'DELETE','on',undefined,'checkbox'),checked:false,defaultChecked:false}]);
vm.runInNewContext(readFileSync('core/static/core/stock_history.js','utf8'),{document:{addEventListener:(n,fn)=>events[n]=fn,getElementById:()=>fresh},Map,JSON});
events['htmx:beforeSwap']({detail:{target:old,xhr:{status:200}}});events['htmx:afterSwap']();
assert.equal(fresh.querySelectorAll()[0].value,'1');
assert.equal(fresh.querySelectorAll()[1].value,'99');
assert.equal(fresh.querySelectorAll()[2].value,'4');
assert.equal(fresh.querySelectorAll()[3].checked,true);
events['htmx:beforeSwap']({detail:{target:old,xhr:{status:500}}});
fresh.querySelectorAll()[1].value='5';events['htmx:afterSwap']();assert.equal(fresh.querySelectorAll()[1].value,'5');
console.log('Passed row reindexing, dirty edit/deletion preservation, fresh unedited data, and failed-refresh handling.');
