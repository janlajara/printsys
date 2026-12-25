/* Stage nested edits locally; only the parent Save persists the configuration. */
(() => {
    document.addEventListener('click',event=>{
        if(!event.target.closest('.tk-settings')||event.target.closest('a,button,input,select,textarea,label'))return;
        event.target.closest('tr')?.querySelector('a.ui-table-link')?.click();
    });
    const form = document.querySelector('[data-shift-editor]');
    if (!form) return;
    let groups = JSON.parse(document.getElementById('tk-shift-configuration').textContent);
    if (!Array.isArray(groups)) groups = [];
    const readonly = form.dataset.readonly === 'true';
    const holder = form.querySelector('[data-schedule-groups]');
    const names = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
    const node = (tag, text, attrs={}) => {
        const element = document.createElement(tag);
        if (text !== undefined) element.textContent = text;
        Object.entries(attrs).forEach(([key,value]) => element.setAttribute(key,value));
        return element;
    };
    const time = value => {
        const hours = Math.floor((value % 86400) / 3600), minutes = Math.floor(value % 3600 / 60), seconds = value % 60;
        return [hours,minutes,seconds].map(v=>String(v).padStart(2,'0')).join(':');
    };
    const durationTime = value => [Math.floor(value/3600),Math.floor(value%3600/60),value%60].map(v=>String(v).padStart(2,'0')).join(':');
    const parseTime = value => value.split(':').map(Number).reduce((sum,value)=>sum*60+value,0)*(value.split(':').length===2?60:1);
    const button = (text, fn, id) => {
        const b=node('button',text,{type:'button',class:'ui-button',id});
        b.addEventListener('click',fn);return b;
    };
    function icon(icon, label, id, action) {
        const b=document.getElementById('tk-'+icon+'-icon').content.firstElementChild.cloneNode(true);
        b.id=id;b.setAttribute('aria-label',label);b.title=label;
        b.addEventListener('click',action);return b;
    }
    function changed() {
        form.elements.configuration.value = JSON.stringify(groups);
        document.querySelector('[data-dirty]').hidden=false;
        render();
    }
    function open(template,title,values,save,size='',message='') {
        const returnId=document.activeElement?.id;
        window.PrintsysModal.openLocal({template,title,values,size,message,
            onSubmit(data){save(data);changed();},
            restoreFocus:()=>document.getElementById(returnId)||form.querySelector('[data-config-add]')});
    }
    function remove(list,index,label) {
        open('tk-delete-editor','Delete '+label,{},()=>list.splice(index,1),'compact','Delete this '+label+' from the staged schedule?');
    }
    function editGroup(index) {
        const old=groups[index]||{name:'',weekdays:[],rest_day:false,periods:[],rules:[]};
        open('tk-days-editor',index===groups.length?'Add days':'Update days',
            {name:old.name,days:old.weekdays,rest:old.rest_day},data=>{
            const name=String(data.get('name')).trim(),weekdays=data.getAll('days').map(Number),rest_day=data.has('rest');
            if(!name||!weekdays.length)throw new Error('Enter a name and select weekdays.');
            if(groups.some((g,i)=>i!==index&&g.weekdays.some(d=>weekdays.includes(d))))throw new Error('These weekdays already belong to another group.');
            if(rest_day&&(old.periods.length||old.rules.length))throw new Error('Remove periods and rules before making a rest group.');
            groups[index]={...old,name,weekdays,rest_day};
        },'compact');
    }
    function editPeriod(group,index) {
        const list=group.periods,old=list[index]||{kind:'work',start_seconds:0,end_seconds:0};
        open('tk-period-editor','Time period',
            {kind:old.kind,start:time(old.start_seconds),start_next:old.start_seconds>=86400,
             end:time(old.end_seconds),end_next:old.end_seconds>=86400},data=>{
            const a=parseTime(data.get('start'))+(data.has('start_next')?86400:0),b=parseTime(data.get('end'))+(data.has('end_next')?86400:0);
            if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a)throw new Error('End must follow start; use next-day options for overnight periods.');
            list[index]={kind:data.get('kind'),start_seconds:a,end_seconds:b};
        },'compact');
    }
    function editRule(group,index) {
        const list=group.rules,old=list[index]||{operation:'first_in',anchor:'midnight',start_seconds:18000,end_seconds:25200,target_seconds:25200};
        open('tk-rule-editor','Adjustment rule',
            {operation:old.operation,anchor:old.anchor,start:time(old.start_seconds),start_next:old.start_seconds>=86400,
             end:time(old.end_seconds),end_next:old.end_seconds>=86400,target:time(old.target_seconds),target_next:old.target_seconds>=86400},data=>{
            const a=parseTime(data.get('start'))+(data.has('start_next')?86400:0),b=parseTime(data.get('end'))+(data.has('end_next')?86400:0),target=parseTime(data.get('target'))+(data.has('target_next')?86400:0);
            if(![a,b,target].every(Number.isFinite)||b<a)throw new Error('Enter valid times; end must not precede start.');
            list[index]={operation:data.get('operation'),anchor:data.get('anchor'),start_seconds:a,end_seconds:b,target_seconds:target};
        });
    }
    function subtable(group,key,title) {
        const section=node('section'),head=node('div',undefined,{class:'ui-panel-heading'});head.append(node('h3',title));
        if(!readonly)head.append(button('Add',()=>key==='periods'?editPeriod(group,group[key].length):editRule(group,group[key].length),'tk-'+group._ui_key+'-'+key+'-add'));
        section.append(head);
        group[key].forEach((p,i)=>{
            const row=node('div',undefined,{class:'ui-panel-heading'});
            const text=key==='periods'?`${{work:'Worked',paid:'Paid break',unpaid:'Unpaid break'}[p.kind]} · ${time(p.start_seconds)}${p.start_seconds>=86400?' (+1 day)':''}–${time(p.end_seconds)}${p.end_seconds>=86400?' (+1 day)':''}`:`${{first_in:"Shift start IN",final_out:"Final OUT",in:"Any IN",out:"Any OUT"}[p.operation]} · ${p.anchor==='shift_end'?'After shift end':'Local time'} · ${durationTime(p.start_seconds)}–${durationTime(p.end_seconds)} → ${durationTime(p.target_seconds)}`;
            row.append(node('span',text));if(!readonly){const actions=node('div',undefined,{class:'tk-config-toolbar'});actions.append(icon('edit','Update '+title,'tk-'+group._ui_key+'-'+key+'-'+i+'-edit',()=>key==='periods'?editPeriod(group,i):editRule(group,i)),icon('delete','Delete '+title,'tk-'+group._ui_key+'-'+key+'-'+i+'-delete',()=>remove(group[key],i,title)));row.append(actions);}section.append(row);
        });return section;
    }
    let nextKey=0;
    function render() {
        const rows=groups.map((group,index)=>{
            group._ui_key ??= String(nextKey++);
            const actions=node('div',undefined,{class:'tk-config-toolbar'});
            if(!readonly)actions.append(icon('edit','Update days '+group.name,'tk-'+group._ui_key+'-edit',()=>editGroup(index)),icon('delete','Delete days '+group.name,'tk-'+group._ui_key+'-delete',()=>remove(groups,index,'day group')));
            const details=node('div',undefined,{class:'tk-group-details'});
            if(!group.rest_day)details.append(subtable(group,'periods','Time periods'),subtable(group,'rules','Adjustment rules'));
            const periods=group.periods||[],ordered=periods.slice().sort((a,b)=>a.start_seconds-b.start_seconds);
            const span=group.rest_day?'Rest day':ordered.length?time(ordered[0].start_seconds)+'–'+time(ordered[ordered.length-1].end_seconds):'—';
            const hours=periods.filter(p=>p.kind!=='unpaid').reduce((total,p)=>total+p.end_seconds-p.start_seconds,0)/3600;
            return {key:group._ui_key,label:group.weekdays.map(d=>names[d]).join(', '),expandable:!group.rest_day,
                    cells:[span,hours?Number(hours.toFixed(2))+' h':'—',actions],detail:details};
        });
        window.PrintsysAccordion.render({container:holder,id:'tk-days',label:'Shift day groups',
            columns:[{label:'Days'},{label:'Schedule'},{label:'Counted hours',numeric:true},{label:'Actions'}],rows});
    }
    form.querySelector('[data-config-add="group"]')?.addEventListener('click',()=>editGroup(groups.length));
    form.addEventListener('input',()=>{document.querySelector('[data-dirty]').hidden=false;});
    form.addEventListener('submit',()=>{form.elements.configuration.value=JSON.stringify(groups);});
    render();
})();
