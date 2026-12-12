export default function(component) {
    const {data, parentElement, setTriggerValue} = component;
    const root = parentElement.querySelector('.essay-table-root');
    root.replaceChildren();
    const rows = data.rows;
    const scroller = parentElement.host.closest('[data-testid="stMain"]') || document.scrollingElement;
    let restoreFrame=0;
    const table = document.createElement('table');
    table.setAttribute('aria-label', 'Writing samples');
    const header = document.createElement('thead');
    const heading = document.createElement('tr');
    const fields = [['paper','Writing'],['student','Student ID'],['task','Task'],['preview','Transcription preview'],['pages','Pages'],['transcription','Text status'],['review','Review status']];
    if (rows.some(row => 'priority' in row)) fields.push(['priority','Priority']);
    fields.push(['action','']);
    for (const [field,label] of fields) {
        const cell = document.createElement('th');
        cell.className = field; cell.scope = 'col'; cell.textContent = label;
        if (field === 'action') cell.setAttribute('aria-label','Open essay');
        heading.append(cell);
    }
    header.append(heading);
    const body = document.createElement('tbody');
    table.append(header,body);
    const end = document.createElement('div'); end.className = 'list-end';
    const count = document.createElement('span'); count.setAttribute('aria-live','polite');
    const more = document.createElement('button'); more.textContent = 'Load more'; more.className='load-more';
    end.append(count,more); root.append(table,end);
    let visible = 0;
    let pending = false;
    const append = (limit=25) => {
        const fragment = document.createDocumentFragment();
        const stop = Math.min(rows.length, visible + limit);
        while (visible < stop) {
            const row = rows[visible++];
            const tr = document.createElement('tr'); tr.dataset.recordId = row.record_id;
            for (const [field] of fields) {
                const td = document.createElement('td'); td.className = field;
                if (field === 'paper') {
                    const img = document.createElement('img'); img.src=data.paper;
                    img.alt=''; img.className='paper-icon'; td.append(img);
                } else if (field === 'action') {
                    const button = document.createElement('button'); button.textContent='Open';
                    button.setAttribute('aria-label',`Open Student ${row.student}, ${row.task}`);
                    button.onclick = () => {
                        if (pending) return;
                        pending = true;
                        root.querySelectorAll('button').forEach(b => b.disabled=true);
                        button.textContent='Opening…';
                        setTriggerValue('open',{record_id:row.record_id,visible,offset:tr.getBoundingClientRect().top,scroll:scroller.scrollTop});
                    };
                    td.append(button);
                } else {td.textContent = String(row[field] ?? '—');}
                if (field === 'priority') {
                    td.title = {High:'Classifier recommends earlier review. This is guidance, not a grade.',Standard:'Not prioritized by the classifier. Still available for review.','Not assessed':'No verified classifier score. Review manually when needed.'}[row.priority] || '';
                    if (row.priority === 'High') td.classList.add('priority-high');
                }
                tr.append(td);
            }
            fragment.append(tr);
        }
        body.append(fragment);
        count.textContent = `${visible} of ${rows.length} essays`;
        more.hidden = visible >= rows.length;
    };
    more.onclick = () => append();
    append(Math.max(25, Math.min(Number(data.initial_visible)||25,rows.length)));
    // No iframe or fixed-height grid: this observes the normal page viewport.
    const observer = new IntersectionObserver(entries => {
        if (entries.some(entry => entry.isIntersecting) && visible < rows.length) append();
    }, {rootMargin:'0px 0px 160px 0px'});
    observer.observe(end);
    if(data.restore) {
        restoreFrame=requestAnimationFrame(()=>{
            const anchor=[...body.rows].find(row=>row.dataset.recordId===data.restore.record_id);
            if(anchor)scroller.scrollTop+=anchor.getBoundingClientRect().top-data.restore.offset;
            else scroller.scrollTop=Number(data.restore.scroll)||0;
        });
    }
    return () => {observer.disconnect();cancelAnimationFrame(restoreFrame);};
}
