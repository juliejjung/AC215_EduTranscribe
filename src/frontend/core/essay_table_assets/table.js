export default function(component) {
    const {data, parentElement, setTriggerValue} = component;
    const root = parentElement.querySelector('.essay-table-root');
    root.replaceChildren();
    const rows = data.rows;
    const getScroller = () => {
        for(let el=parentElement.host.parentElement; el; el=el.parentElement) {
            if(/auto|scroll/.test(getComputedStyle(el).overflowY) && el.scrollHeight>el.clientHeight+1) return el;
        }
        return document.scrollingElement;
    };
    let restoreFrame=0, stopRestore=()=>{};
    const table = document.createElement('table');
    table.setAttribute('aria-label', 'Writing samples');
    const header = document.createElement('thead');
    const heading = document.createElement('tr');
    const fields = [['paper',''],['student','Student ID'],['task','Task'],['preview','Transcription preview'],['pages','Pages'],['transcription','Text status'],['review','Review status']];
    if (rows.some(row => 'priority' in row)) fields.push(['priority','Priority']);
    fields.push(['action','']);
    for (const [field,label] of fields) {
        const cell = document.createElement('th');
        cell.className = field; cell.scope = 'col'; cell.textContent = label;
        if (field === 'action') cell.setAttribute('aria-label','Open essay');
        if (field === 'paper') cell.setAttribute('aria-label','Writing scan');
        heading.append(cell);
    }
    header.append(heading);
    const body = document.createElement('tbody');
    table.append(header,body);
    const end = document.createElement('div'); end.className = 'list-end';
    const count = document.createElement('span'); count.setAttribute('aria-live','polite');
    const more = document.createElement('button'); more.textContent = 'Load more'; more.className='load-more';
    end.append(count,more);
    const scroll=document.createElement('div');scroll.className='table-scroll';
    scroll.setAttribute('role','region');scroll.setAttribute('aria-label','Writing table; scroll horizontally for more columns');scroll.tabIndex=0;
    scroll.append(table);root.append(scroll,end);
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
                        button.textContent='Opening…';button.setAttribute('aria-busy','true');
                        setTriggerValue('open',{record_id:row.record_id,visible,index:rows.indexOf(row),neighbors:rows.slice(rows.indexOf(row)+1,rows.indexOf(row)+4).concat(rows.slice(Math.max(0,rows.indexOf(row)-3),rows.indexOf(row)).reverse()).map(r=>r.record_id),offset:tr.getBoundingClientRect().top,scroll:getScroller().scrollTop});
                    };
                    td.append(button);
                } else if (['transcription','review','priority'].includes(field) && row[field] != null) {
                    // status as a coloured pill; text stays plain text, never HTML
                    const pill = document.createElement('span');
                    pill.className = `pill pill--${(data.tones || {})[row[field]] || 'neutral'}`;
                    pill.textContent = String(row[field]); td.append(pill);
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
    const restore=data.restore;
    let anchorIndex=restore ? rows.findIndex(row=>row.record_id===restore.record_id) : -1;
    if(restore && anchorIndex<0) {
        for(const id of restore.neighbors || []) {anchorIndex=rows.findIndex(row=>row.record_id===id);if(anchorIndex>=0)break;}
        if(anchorIndex<0)anchorIndex=Math.min(Number(restore.index)||0,rows.length-1);
    }
    append(Math.max(25, Math.min(Number(data.initial_visible)||25,rows.length),anchorIndex+1));
    // No iframe or fixed-height grid: this observes the normal page viewport.
    const observer = new IntersectionObserver(entries => {
        if (entries.some(entry => entry.isIntersecting) && visible < rows.length) append();
    }, {rootMargin:'0px 0px 160px 0px'});
    observer.observe(end);
    if(restore && globalThis.__eduRestoredScrollToken!==restore.token) {
        const started=performance.now();let stableSince=started;
        const scroller=getScroller(),oldBehavior=scroller.style.scrollBehavior,oldAnchor=scroller.style.overflowAnchor;
        scroller.style.scrollBehavior='auto';scroller.style.overflowAnchor='none';
        let done=false;
        const finish=(acknowledge=true)=>{
            if(done)return;done=true;cancelAnimationFrame(restoreFrame);
            scroller.style.scrollBehavior=oldBehavior;scroller.style.overflowAnchor=oldAnchor;
            for(const name of ['wheel','touchstart','pointerdown','keydown'])document.removeEventListener(name,cancel,true);
            globalThis.__eduRestoredScrollToken=restore.token;
            if(acknowledge)setTriggerValue('restored',{token:restore.token,visible});
        };
        const cancel=()=>finish(false);
        for(const name of ['wheel','touchstart','pointerdown','keydown'])document.addEventListener(name,cancel,{capture:true,passive:true});
        const tick=()=>{
            if(done)return;
            const anchor=body.rows[anchorIndex];
            const top=scroller===document.scrollingElement ? 0 : scroller.getBoundingClientRect().top;
            const offset=Math.max(top+12,Math.min(Number(restore.offset)||top+12,window.innerHeight-80));
            const target=anchor ? scroller.scrollTop+anchor.getBoundingClientRect().top-offset : Number(restore.scroll)||0;
            const clamped=Math.max(0,Math.min(target,scroller.scrollHeight-scroller.clientHeight));
            if(Math.abs(scroller.scrollTop-clamped)>1){scroller.scrollTop=clamped;stableSince=performance.now();}
            // Cloud navigation and layout can reset scroll after the first paint.
            // A bounded stable interval handles those later resets before acknowledging.
            const now=performance.now();
            if((now-started>=650 && now-stableSince>=400) || now-started>=2500)finish();
            else restoreFrame=requestAnimationFrame(tick);
        };
        restoreFrame=requestAnimationFrame(tick);
        stopRestore=()=>{
            done=true;cancelAnimationFrame(restoreFrame);
            scroller.style.scrollBehavior=oldBehavior;scroller.style.overflowAnchor=oldAnchor;
            for(const name of ['wheel','touchstart','pointerdown','keydown'])document.removeEventListener(name,cancel,true);
        };
    }
    return () => {observer.disconnect();stopRestore();cancelAnimationFrame(restoreFrame);};
}
