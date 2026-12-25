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
    const dialog = document.getElementById('ui-modal');
    const names = ['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
    let returnFocus = null;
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
    const button = (text, fn, label=text) => {
        const b=node('button',text,{type:'button',class:'ui-button','aria-label':label});
        b.addEventListener('click',()=>{if(!b.closest('[data-ui-modal]'))returnFocus=b;fn();});return b;
    };
    function changed() {
        form.elements.configuration.value = JSON.stringify(groups);
        document.querySelector('[data-dirty]').hidden=false;
        render();
    }
    function close() { dialog.close(); returnFocus?.focus(); }
    function modal(title, fields, save, destructive=false, size='') {
        dialog.dataset.size=size;
        dialog.querySelector('[data-ui-modal-title]').textContent=title;
        const body=dialog.querySelector('[data-ui-modal-body]');body.replaceChildren();
        const editor=node('form',undefined,{class:'tk-config-fields'});
        fields.forEach(f=>editor.append(f));
        const error=node('p','',{class:'ui-field-error',role:'alert'});editor.append(error);
        const actions=node('div',undefined,{class:'ui-actions ui-modal-actions'});
        actions.append(button('Cancel',close),node('button',destructive?'Delete':'Save',{type:'submit',class:'ui-button '+(destructive?'ui-button-danger':'ui-button-primary')}));editor.append(actions);
        editor.addEventListener('submit',event=>{event.preventDefault();try{const focusLabel=returnFocus?.getAttribute('aria-label');save(new FormData(editor));close();changed();const buttons=[...form.querySelectorAll('button')];(buttons.find(b=>b.getAttribute('aria-label')===focusLabel)||form.querySelector('[data-config-add]'))?.focus();}catch(e){error.textContent=e.message;}});
        body.append(editor);if(!dialog.open)dialog.showModal();editor.querySelector('input,select,button')?.focus();
    }
    function field(label, name, value='', type='text', options=null) {
        const wrapper=node('label',label,type==='checkbox'?{class:'tk-config-check'}:{});let input;
        if(options){input=node('select',undefined,{name,class:'ui-input'});options.forEach(([v,text])=>input.append(node('option',text,{value:v})));input.value=value;}
        else {input=node('input',undefined,{name,type,class:type==='checkbox'?'ui-checkbox':'ui-input'});if(type==='checkbox')input.checked=!!value;else input.value=value;if(type==='time')input.step='1';}
        if(type==='checkbox')wrapper.prepend(input);else wrapper.append(input);return wrapper;
    }
    function remove(list,index,label) {modal('Delete '+label,[node('p','Delete this '+label+' from the staged schedule?')],()=>list.splice(index,1),true);}
    function editGroup(index) {
        const old=groups[index]||{name:'',weekdays:[],rest_day:false,periods:[],rules:[]};
        const checks=node('fieldset',undefined,{class:'tk-config-days'});checks.append(node('legend','Days'));
        names.forEach((name,i)=>{const label=node('label',name.slice(0,3)),check=node('input',undefined,{type:'checkbox',name:'days',value:i,'aria-label':name});check.checked=old.weekdays.includes(i);label.prepend(check);checks.append(label);});
        modal(index===groups.length?'Add days':'Update days',[field('Name','name',old.name),checks,field('Rest days','rest',old.rest_day,'checkbox')],data=>{
            const name=String(data.get('name')).trim(),weekdays=data.getAll('days').map(Number),rest_day=data.has('rest');
            if(!name||!weekdays.length)throw new Error('Enter a name and select weekdays.');
            if(groups.some((g,i)=>i!==index&&g.weekdays.some(d=>weekdays.includes(d))))throw new Error('These weekdays already belong to another group.');
            if(rest_day&&(old.periods.length||old.rules.length))throw new Error('Remove periods and rules before making a rest group.');
            groups[index]={...old,name,weekdays,rest_day};
        },false,'compact');
    }
    function editPeriod(group,index) {
        const list=group.periods,old=list[index]||{kind:'work',start_seconds:0,end_seconds:0};
        const pair=node('div',undefined,{class:'tk-config-time-pair'});
        const startColumn=node('div',undefined,{class:'tk-config-time-column'});
        const endColumn=node('div',undefined,{class:'tk-config-time-column'});
        startColumn.append(field('Start','start',time(old.start_seconds),'time'),field('Start on next day','start_next',old.start_seconds>=86400,'checkbox'));
        endColumn.append(field('End','end',time(old.end_seconds),'time'),field('End on next day','end_next',old.end_seconds>=86400,'checkbox'));
        pair.append(startColumn,endColumn);
        modal('Time period',[field('Status','kind',old.kind,'text',[['work','Worked'],['paid','Paid break'],['unpaid','Unpaid break']]),pair],data=>{
            const a=parseTime(data.get('start'))+(data.has('start_next')?86400:0),b=parseTime(data.get('end'))+(data.has('end_next')?86400:0);
            if(!Number.isFinite(a)||!Number.isFinite(b)||b<=a)throw new Error('End must follow start; use next-day options for overnight periods.');
            list[index]={kind:data.get('kind'),start_seconds:a,end_seconds:b};
        },false,'compact');
    }
    function editRule(group,index) {
        const list=group.rules,old=list[index]||{operation:'first_in',anchor:'midnight',start_seconds:18000,end_seconds:25200,target_seconds:25200};
        modal('Adjustment rule',[field('Punch','operation',old.operation,'text',[['first_in','Shift start IN'],['final_out','Final OUT'],['in','Any IN'],['out','Any OUT']]),field('Times relative to','anchor',old.anchor,'text',[['midnight','Local midnight'],['shift_end','Shift end']]),node('p','For Shift end, enter durations after the end; 02:00 means two hours. Target 00:00 means the scheduled end.',{class:'ui-muted'}),field('Window start','start',time(old.start_seconds),'time'),field('Window start +1 day','start_next',old.start_seconds>=86400,'checkbox'),field('Window end (inclusive)','end',time(old.end_seconds),'time'),field('Window end +1 day','end_next',old.end_seconds>=86400,'checkbox'),field('Target time or offset','target',time(old.target_seconds),'time'),field('Target +1 day','target_next',old.target_seconds>=86400,'checkbox')],data=>{
            const a=parseTime(data.get('start'))+(data.has('start_next')?86400:0),b=parseTime(data.get('end'))+(data.has('end_next')?86400:0),target=parseTime(data.get('target'))+(data.has('target_next')?86400:0);
            if(![a,b,target].every(Number.isFinite)||b<a)throw new Error('Enter valid times; end must not precede start.');
            list[index]={operation:data.get('operation'),anchor:data.get('anchor'),start_seconds:a,end_seconds:b,target_seconds:target};
        });
    }
    function subtable(group,key,title) {
        const section=node('section'),head=node('div',undefined,{class:'ui-panel-heading'});head.append(node('h3',title));
        if(!readonly)head.append(button('Add',()=>key==='periods'?editPeriod(group,group[key].length):editRule(group,group[key].length)));
        section.append(head);
        group[key].forEach((p,i)=>{
            const row=node('div',undefined,{class:'ui-panel-heading'});
            const text=key==='periods'?`${{work:'Worked',paid:'Paid break',unpaid:'Unpaid break'}[p.kind]} · ${time(p.start_seconds)}${p.start_seconds>=86400?' (+1 day)':''}–${time(p.end_seconds)}${p.end_seconds>=86400?' (+1 day)':''}`:`${{first_in:"Shift start IN",final_out:"Final OUT",in:"Any IN",out:"Any OUT"}[p.operation]} · ${p.anchor==='shift_end'?'After shift end':'Local time'} · ${durationTime(p.start_seconds)}–${durationTime(p.end_seconds)} → ${durationTime(p.target_seconds)}`;
            row.append(node('span',text));if(!readonly){const actions=node('div',undefined,{class:'tk-config-toolbar'});actions.append(button('✎',()=>key==='periods'?editPeriod(group,i):editRule(group,i),'Update '+title),button('×',()=>remove(group[key],i,title),'Delete '+title));row.append(actions);}section.append(row);
        });return section;
    }
    let nextKey=0;
    function render() {
        const rows=groups.map((group,index)=>{
            group._ui_key ??= String(nextKey++);
            const actions=node('div',undefined,{class:'tk-config-toolbar'});
            if(!readonly)actions.append(button('✎',()=>editGroup(index),'Update days '+group.name),button('×',()=>remove(groups,index,'day group'),'Delete days '+group.name));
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
