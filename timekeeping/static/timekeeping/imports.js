/* Small enhancements around native forms and the shared accordion/table/modal. */
(() => {
    const editor=document.querySelector('[data-format-editor]');
    if(editor){
        const dirty=document.querySelector('[data-format-dirty]');
        editor.addEventListener('input',()=>{dirty.hidden=false;});
        function relevantFields(){
            const combined=editor.elements.timestamp_mode.value==='combined';
            const directed=editor.elements.direction_mode.value==='column';
            ['timestamp_column','timestamp_pattern'].forEach(name=>{editor.elements[name].closest('.ui-field').hidden=!combined;});
            ['date_column','time_column','date_pattern','time_pattern'].forEach(name=>{editor.elements[name].closest('.ui-field').hidden=combined;});
            ['direction_column','in_values','out_values'].forEach(name=>{editor.elements[name].closest('.ui-field').hidden=!directed;});
        }
        editor.addEventListener('change',relevantFields);relevantFields();
    }
    const preview=document.querySelector('[data-import-preview]');
    if(!preview)return;
    const submit=preview.querySelector('[data-import-submit]');
    const selection=[...preview.querySelectorAll('[data-ui-row-select]')];
    const newCheckbox=selection.find(c=>c.value==='new');
    const dates=preview.querySelector('[data-new-dates]');
    const acknowledge=preview.querySelector('[data-skip-ack]');
    const storageKey='timekeeping-import-'+preview.dataset.batchToken;
    const blocked=JSON.parse(document.getElementById('tk-existing-report-ranges').textContent);
    if(preview.dataset.restoreSelection==='true'){
        try{
            const saved=JSON.parse(sessionStorage.getItem(storageKey)||'null');
            if(saved){
                selection.forEach(c=>{if(!c.disabled)c.checked=saved.selected.includes(c.value);});
                if(dates){dates.querySelector('[name="new_start"]').value=saved.start||'';dates.querySelector('[name="new_end"]').value=saved.end||'';}
                if(acknowledge)acknowledge.checked=!!saved.acknowledge;
            }
        }catch(_){/* Native forms still work when storage is unavailable. */}
    }
    function update(){
        selection.forEach(check=>{
            const result=check.closest('tr').querySelector('[data-impact-result]');
            result.textContent=check.checked?result.dataset.selectedResult:check.value.startsWith('report-')?'No update':check.value==='new'?'Logs only':check.value==='outside'?'Outside range':'Skipped';
        });
        let datesValid=true;
        if(dates){
            const creating=!!newCheckbox?.checked;
            dates.hidden=!creating;
            dates.querySelectorAll('input').forEach(input=>{input.required=creating;input.disabled=!creating;});
            if(creating){
                const start=dates.querySelector('[name="new_start"]'),end=dates.querySelector('[name="new_end"]');
                let error='';
                if(!start.value||!end.value)error='Start date and end date are required.';
                else if(end.value<start.value)error='End date must be on or after start date.';
                else if((Date.parse(end.value)-Date.parse(start.value))/86400000>366)error='Select at most 367 dates.';
                else if(start.value>dates.dataset.minimum||end.value<dates.dataset.maximum)error='The range must cover all uncovered punch work dates.';
                else if(blocked.some(r=>start.value<=r.end&&end.value>=r.start))error='This range overlaps an existing report.';
                datesValid=!error;
                const message=dates.querySelector('[data-new-date-error]');
                message.textContent=error;message.hidden=!error;
            }
        }
        try{sessionStorage.setItem(storageKey,JSON.stringify({selected:selection.filter(c=>c.checked).map(c=>c.value),
            start:dates?.querySelector('[name="new_start"]').value,end:dates?.querySelector('[name="new_end"]').value,acknowledge:!!acknowledge?.checked}));}catch(_){}
        submit.disabled=!datesValid || !!(acknowledge&&!acknowledge.checked);
    }
    preview.addEventListener('change',event=>{
        if(event.target===newCheckbox&&newCheckbox.checked){
            const trigger=newCheckbox.closest('tr').querySelector('[data-ui-expand]');
            if(trigger.getAttribute('aria-expanded')!=='true')trigger.click();
        }
        update();
    });
    preview.addEventListener('input',update);
    if(newCheckbox?.checked){
        const trigger=newCheckbox.closest('tr').querySelector('[data-ui-expand]');
        if(trigger.getAttribute('aria-expanded')!=='true')trigger.click();
    }
    update();
})();
