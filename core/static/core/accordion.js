/* Shared semantic accordion table: native triggers; selection/actions never toggle rows. */
(() => {
    const expanded = new Set();
    function restore(scope) {
        scope.querySelectorAll?.('[data-ui-expand]').forEach(button => {
            const panel = document.getElementById(button.getAttribute('aria-controls'));
            if (!panel) return;
            button.setAttribute('aria-expanded', String(expanded.has(button.id)));
            panel.hidden = !expanded.has(button.id);
        });
    }
    document.addEventListener('click', event => {
        const trigger = event.target.closest('[data-ui-expand]');
        if (!trigger) return;
        expanded.has(trigger.id) ? expanded.delete(trigger.id) : expanded.add(trigger.id);
        restore(document);
    });
    document.addEventListener('htmx:afterSwap', () => restore(document));
    document.addEventListener('ui-accordion-rendered', () => restore(document));
    const element = (tag, text, className) => {
        const el = document.createElement(tag);
        if (text !== undefined) el.textContent = text;
        if (className) el.className = className;
        return el;
    };
    window.PrintsysAccordion = {
        render({container, id, label, columns, rows}) {
            const previous = document.activeElement?.id;
            const table = element('table', undefined, 'ui-table');table.setAttribute('aria-label', label);
            const thead = element('thead'), headings = element('tr');
            columns.forEach(c=>{const th=element('th',c.label,c.numeric?'ui-number':'');th.scope='col';headings.append(th);});thead.append(headings);table.append(thead);
            const body=element('tbody');
            rows.forEach(row=>{
                const tr=element('tr'),th=element('th');th.scope='row';
                const detailId=id+'-'+row.key+'-detail',triggerId=id+'-'+row.key+'-trigger';
                if(row.expandable){const trigger=element('button',row.label,'ui-table-link');trigger.type='button';trigger.id=triggerId;trigger.setAttribute('data-ui-expand','');trigger.setAttribute('aria-controls',detailId);trigger.setAttribute('aria-expanded','false');th.append(trigger);}else th.textContent=row.label;
                tr.append(th);
                row.cells.forEach((cell,i)=>{const td=element('td',undefined,columns[i+1]?.numeric?'ui-number':'');if(cell instanceof Node)td.append(cell);else td.textContent=cell;tr.append(td);});
                body.append(tr);
                if(row.expandable){const details=element('tr');details.id=detailId;details.hidden=true;const cell=element('td');cell.colSpan=columns.length;if(row.detail instanceof Node)cell.append(row.detail);details.append(cell);body.append(details);}
            });
            if(!rows.length){const tr=element('tr'),td=element('td','No records to show.','ui-empty-state');td.colSpan=columns.length;tr.append(td);body.append(tr);}
            table.append(body);container.replaceChildren(table);restore(container);
            if(previous)document.getElementById(previous)?.focus();
        }
    };
})();
