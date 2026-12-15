export default function({data,parentElement,setTriggerValue}) {
    const root=parentElement.querySelector('.viewer');root.replaceChildren();
    // Browser memory contains view preferences only, never student pages/notes.
    const views=globalThis.__eduImageViews || (globalThis.__eduImageViews=new Map());
    const view=views.get(data.view_id) || {zoom:1,angle:0,left:0,top:0,tool:'comment',sticker:'⭐'};
    view.tool ||= 'comment';view.sticker ||= '⭐';
    views.delete(data.view_id);views.set(data.view_id,view);
    while(views.size>32)views.delete(views.keys().next().value);
    const annotations=data.annotations || [];
    const panel=document.createElement('div');panel.className='toolbox';
    const tools=document.createElement('div');tools.className='tools';tools.role='toolbar';tools.setAttribute('aria-label','Annotation tools');
    const palette=document.createElement('div');palette.className='sticker-palette';palette.setAttribute('aria-label','Choose a sticker');
    const toolbar=document.createElement('div');toolbar.className='toolbar';toolbar.role='toolbar';toolbar.setAttribute('aria-label','Handwriting image controls');
    const stage=document.createElement('div');stage.className='stage';
    const viewport=document.createElement('div');viewport.className='viewport';viewport.tabIndex=0;viewport.setAttribute('role','region');viewport.setAttribute('aria-label','Handwriting image. Choose a tool to comment, draw or move.');
    const surface=document.createElement('div');surface.className='surface';
    const sheet=document.createElement('div');sheet.className='sheet';
    const canvas=document.createElement('canvas');canvas.role='img';canvas.setAttribute('aria-label','Handwriting page with numbered note pins');
    const connectors=document.createElementNS('http://www.w3.org/2000/svg','svg');connectors.classList.add('note-connectors');connectors.setAttribute('aria-hidden','true');
    const notes=document.createElement('div');notes.className='note-layer';notes.setAttribute('aria-label','Comments attached to this page');
    sheet.append(canvas,connectors,notes);surface.append(sheet);viewport.append(surface);
    const commentNumbers=new Map(annotations.filter(a=>a.kind==='comment').map((a,i)=>[a.annotation_id,i+1]));
    const hint=document.createElement('p');hint.className='hint';hint.setAttribute('aria-live','polite');
    const label=document.createElement('span');label.className='zoom-label';label.setAttribute('aria-live','polite');
    const touchPoints=new Map();let touchView=null,safariView=null;
    const image=new Image();let alive=true,frame=0,drag=null,busy=!!data.pending,scale=1,paletteOpen=false;
    const paths={move:'M8 11V5a2 2 0 0 1 4 0v6M12 9a2 2 0 0 1 4 0v3M16 10a2 2 0 0 1 4 0v5c0 4-2 6-6 6h-2c-2 0-4-1-5-3L3 12a2 2 0 0 1 3-2l2 2',comment:'M4 4h16v12H9l-5 4zM8 8h8M8 12h5',pen:'m4 16 11-11 4 4L8 20H4zM13 7l4 4',box:'M4 4h16v16H4z',sticker:'m12 3 3 6 6 1-4 5 1 6-6-3-6 3 1-6-4-5 6-1z',erase:'m4 14 9-10 7 7-9 10H9zM9 21h12M8 10l7 7'};
    function icon(name) {const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d',paths[name]);svg.append(path);return svg;}
    function button(text,aria,action,group=toolbar) {const b=document.createElement('button');b.type='button';b.textContent=text;b.setAttribute('aria-label',aria);b.title=aria;b.onclick=action;group.append(b);return b;}
    const toolButtons=[];
    for(const [id,text] of [['move','Move'],['comment','Comment'],['pen','Draw'],['box','Box'],['sticker','Sticker'],['erase','Erase']]) {
        const b=button(text,`${text} tool`,()=>{if(busy)return;paletteOpen=id==='sticker'?!paletteOpen:false;view.tool=id;setTool();},tools);
        const label=document.createElement('span');label.className='tool-label';label.textContent=text;b.replaceChildren(icon(id),label);b.dataset.tool=id;toolButtons.push(b);
    }
    const stickerButtons=[];
    for(const [glyph,name] of [['⭐','Star'],['✓','Check'],['❓','Question'],['💯','100'],['🙂','Smile'],['👏','Applause']]) {
        const b=button(glyph,`${name} sticker`,()=>{view.sticker=glyph;paletteOpen=false;setTool();},palette);stickerButtons.push(b);
    }
    const undo=button('Undo erase','Undo last erased mark',()=>emit({action:'undo'}),tools);undo.className='undo';undo.disabled=!data.can_undo;undo.hidden=!data.can_undo;
    panel.append(tools,palette);
    const minus=button('−','Zoom out',()=>zoom(view.zoom/1.25));toolbar.append(label);
    const plus=button('+','Zoom in',()=>zoom(view.zoom*1.25));
    button('Rotate','Rotate clockwise',()=>{view.angle=(view.angle+90)%360;view.left=view.top=0;render();});
    button('Reset view','Reset view',()=>{Object.assign(view,{zoom:1,angle:0,left:0,top:0});render();});
    const full=button('Full page','View full page',async()=>{
        try {if(root.matches(':fullscreen'))await document.exitFullscreen();else await root.requestFullscreen();}
        catch {hint.textContent='Use Open image to view the full page in a new tab.';}
    });
    let imageURL;
    function originalURL() {
        if(!imageURL){const raw=atob(data.src.split(',')[1]),bytes=new Uint8Array(raw.length);for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);imageURL=URL.createObjectURL(new Blob([bytes],{type:'image/png'}));}
        return imageURL;
    }
    for(const [text,download] of [['Open image',false],['↓',true]]) {
        const link=document.createElement('a');link.className='file-action';link.textContent=text;link.href='#';
        link.setAttribute('aria-label',download?'Download original image':'Open original image in new tab');link.title=link.getAttribute('aria-label');
        if(download)link.download=data.filename;else{link.target='_blank';link.rel='noopener noreferrer';}
        link.onclick=()=>{link.href=originalURL();};toolbar.append(link);
    }
    const fullscreenChange=()=>{full.textContent=root.matches(':fullscreen')?'Exit full page':'Full page';render();};
    document.addEventListener('fullscreenchange',fullscreenChange);
    stage.append(viewport);root.append(toolbar,panel,stage,hint);
    function setTool() {
        for(const b of toolButtons)b.setAttribute('aria-pressed',String(b.dataset.tool===view.tool));
        for(const b of stickerButtons)b.setAttribute('aria-pressed',String(b.textContent===view.sticker));
        palette.hidden=view.tool!=='sticker' || !paletteOpen;canvas.dataset.tool=view.tool;viewport.dataset.tool=view.tool;
        const messages={move:'Drag to move. Pinch or Ctrl/⌘ + scroll to zoom.',comment:'Click the writing to add a comment. Saved comments stay beside their marked location; click one to edit.',pen:'Drag to draw a mark. Marks save when you release.',box:'Drag around the writing to add a box. Marks save when you release.',sticker:`Click the writing to place ${view.sticker}. Stickers save immediately.`,erase:'Click a saved mark to erase it. Undo erase restores the last one.'};
        hint.textContent=messages[view.tool];
    }
    function emit(value) {
        if(busy)return;
        if(value.action==='comment'){const send=()=>setTriggerValue('click',{...value,event_id:crypto.randomUUID()});if(root.matches(':fullscreen'))document.exitFullscreen().then(send,send);else send();return;}
        busy=true;root.setAttribute('aria-busy','true');
        for(const b of root.querySelectorAll('button'))b.disabled=true;
        hint.textContent='Saving…';
        setTriggerValue('click',{...value,event_id:crypto.randomUUID()});
    }
    function zoom(value,anchor=null) {
        if(busy || !image.naturalWidth)return;
        view.zoom=Math.max(1,Math.min(4,value));render(anchor);
    }
    function anchorAt(clientX,clientY) {
        const r=canvas.getBoundingClientRect();
        return {u:(clientX-r.left)/r.width,v:(clientY-r.top)/r.height,clientX,clientY};
    }
    function keepAnchor(anchor) {
        const r=canvas.getBoundingClientRect();
        viewport.scrollLeft+=r.left+anchor.u*r.width-anchor.clientX;
        viewport.scrollTop+=r.top+anchor.v*r.height-anchor.clientY;
        view.left=viewport.scrollLeft;view.top=viewport.scrollTop;
    }
    function onWheel(e) {
        if(busy || view.tool!=='move' || !(e.ctrlKey || e.metaKey) || !image.naturalWidth)return;
        e.preventDefault();e.stopPropagation();
        const unit=e.deltaMode===1?16:e.deltaMode===2?viewport.clientHeight:1;
        const delta=Math.max(-100,Math.min(100,e.deltaY*unit));
        zoom(view.zoom*Math.exp(-delta*.006),anchorAt(e.clientX,e.clientY));
    }
    function touchCenter() {
        const points=[...touchPoints.values()];
        if(points.length<2)return null;
        const [a,b]=points;
        return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,distance:Math.hypot(a.x-b.x,a.y-b.y)};
    }
    function beginTouchView() {
        const center=touchCenter();
        if(center)touchView={zoom:view.zoom,distance:Math.max(1,center.distance),anchor:anchorAt(center.x,center.y)};
        else {
            const point=[...touchPoints.values()][0];
            touchView=point?{x:point.x,y:point.y,left:viewport.scrollLeft,top:viewport.scrollTop}:null;
        }
    }
    function onTouchDown(e) {
        if(view.tool!=='move' || e.pointerType!=='touch' || busy || !image.naturalWidth)return;
        // Touch navigation is consumed before annotation handlers see either finger.
        e.preventDefault();e.stopPropagation();drag=null;
        touchPoints.set(e.pointerId,{x:e.clientX,y:e.clientY});
        viewport.setPointerCapture(e.pointerId);beginTouchView();
    }
    function onTouchMove(e) {
        if(!touchPoints.has(e.pointerId))return;
        e.preventDefault();e.stopPropagation();
        touchPoints.set(e.pointerId,{x:e.clientX,y:e.clientY});
        if(!touchView || busy)return;
        canvas.classList.add('panning');
        const center=touchCenter();
        if(center && touchView.anchor) {
            zoom(touchView.zoom*center.distance/touchView.distance,{...touchView.anchor,clientX:center.x,clientY:center.y});
        } else if(!center && !touchView.anchor) {
            viewport.scrollLeft=touchView.left-(e.clientX-touchView.x);
            viewport.scrollTop=touchView.top-(e.clientY-touchView.y);
            view.left=viewport.scrollLeft;view.top=viewport.scrollTop;
        }
    }
    function onTouchEnd(e) {
        if(!touchPoints.has(e.pointerId))return;
        e.preventDefault();e.stopPropagation();
        touchPoints.delete(e.pointerId);
        if(viewport.hasPointerCapture(e.pointerId))viewport.releasePointerCapture(e.pointerId);
        beginTouchView();if(!touchPoints.size)canvas.classList.remove('panning');
    }
    function gesturePoint(e) {
        const r=viewport.getBoundingClientRect();
        const inside=e.clientX>=r.left && e.clientX<=r.right && e.clientY>=r.top && e.clientY<=r.bottom;
        return inside?{x:e.clientX,y:e.clientY}:{x:r.left+r.width/2,y:r.top+r.height/2};
    }
    function onGestureStart(e) {
        if(view.tool!=='move' || busy || !image.naturalWidth)return;
        e.preventDefault();e.stopPropagation();
        if(touchPoints.size)return; // iOS pointer events already handle a screen pinch.
        const p=gesturePoint(e);safariView={zoom:view.zoom,anchor:anchorAt(p.x,p.y)};
    }
    function onGestureChange(e) {
        if(view.tool!=='move' || busy)return;
        e.preventDefault();e.stopPropagation();
        if(!safariView || touchPoints.size)return;
        const p=gesturePoint(e);
        if(Number.isFinite(e.scale) && e.scale>0)zoom(safariView.zoom*e.scale,{...safariView.anchor,clientX:p.x,clientY:p.y});
    }
    function onGestureEnd(e) {
        if(view.tool==='move'){e.preventDefault();e.stopPropagation();}
        safariView=null;
    }
    viewport.addEventListener('wheel',onWheel,{passive:false});
    viewport.addEventListener('pointerdown',onTouchDown,{capture:true,passive:false});
    viewport.addEventListener('pointermove',onTouchMove,{capture:true,passive:false});
    for(const event of ['pointerup','pointercancel','lostpointercapture'])viewport.addEventListener(event,onTouchEnd,{capture:true,passive:false});
    viewport.addEventListener('gesturestart',onGestureStart,{passive:false});
    viewport.addEventListener('gesturechange',onGestureChange,{passive:false});
    viewport.addEventListener('gestureend',onGestureEnd,{passive:false});
    function drawMarks(ctx) {
        ctx.lineJoin='round';ctx.lineCap='round';ctx.lineWidth=2.5/scale;ctx.strokeStyle='#303b43';
        for(let i=0;i<annotations.length;i++) {
            const a=annotations[i];
            if(a.kind==='pen' || a.kind==='box') {
                ctx.beginPath();
                if(a.kind==='box') {const [[x,y],[x2,y2]]=a.points;ctx.rect(x,y,x2-x,y2-y);}
                else a.points.forEach(([x,y],n)=>n?ctx.lineTo(x,y):ctx.moveTo(x,y));
                ctx.stroke();
            } else if(a.kind==='sticker') {
                ctx.save();ctx.translate(a.x,a.y);ctx.rotate(-view.angle*Math.PI/180);ctx.font=`${30/scale}px "Noto Color Emoji","Apple Color Emoji","Segoe UI Emoji",sans-serif`;ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText(a.note,0,0);ctx.restore();
            } else {
                ctx.save();ctx.translate(a.x,a.y);ctx.rotate(-view.angle*Math.PI/180);ctx.beginPath();ctx.arc(0,0,12/scale,0,Math.PI*2);ctx.fillStyle='#171717';ctx.fill();ctx.lineWidth=2/scale;ctx.strokeStyle='white';ctx.stroke();ctx.fillStyle='white';ctx.textAlign='center';ctx.textBaseline='middle';ctx.font=`600 ${13/scale}px sans-serif`;ctx.fillText(String(commentNumbers.get(a.annotation_id)),0,0);ctx.restore();
            }
        }
    }
    function projected(a) {
        const w=image.naturalWidth,h=image.naturalHeight;
        let x=a.x,y=a.y;
        if(view.angle===90){x=h-1-a.y;y=a.x;}
        else if(view.angle===180){x=w-1-a.x;y=h-1-a.y;}
        else if(view.angle===270){x=a.y;y=w-1-a.x;}
        return {x:x*scale,y:y*scale};
    }
    const cards=new Map();
    function renderNotes() {
        connectors.replaceChildren();
        const width=canvas.getBoundingClientRect().width,height=canvas.getBoundingClientRect().height;
        connectors.setAttribute('width',width);connectors.setAttribute('height',height);
        const occupied=[];
        const comments=annotations.filter(a=>a.kind==='comment').map(a=>({a,...projected(a)})).sort((a,b)=>a.y-b.y);
        const overlap=(a,b)=>Math.max(0,Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x))*Math.max(0,Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y));
        for(const {a,x,y} of comments) {
            const number=commentNumbers.get(a.annotation_id);
            let card=cards.get(a.annotation_id);
            if(!card) {
                card=document.createElement('button');card.type='button';card.className='note-card';
                card.dataset.annotationId=a.annotation_id;card.setAttribute('aria-label',`Edit comment ${number}`);card.title='Click to edit this comment';card.disabled=busy;
                const title=document.createElement('span');title.className='note-label';title.textContent=`Comment ${number}`;
                const text=document.createElement('span');text.className='note-text';text.textContent=a.note;
                card.append(title,text);notes.append(card);cards.set(a.annotation_id,card);
            }
            card.style.width=`${Math.min(210,Math.max(130,width-16))}px`;
            const w=card.getBoundingClientRect().width,h=card.getBoundingClientRect().height;
            const clampX=v=>Math.max(8,Math.min(v,width-w-8));
            const clampY=v=>Math.max(8,Math.min(v,height-h-8));
            const lefts=[x+20,x-w-20,x-w/2].map(clampX);
            const tops=[y-16,y+22,y-h-22,...occupied.flatMap(b=>[b.y+b.h+8,b.y-h-8])].map(clampY);
            let best=null;
            for(const left of lefts)for(const top of tops) {
                const box={x:left,y:top,w,h};
                const collision=occupied.reduce((total,b)=>total+overlap(box,{x:b.x-6,y:b.y-6,w:b.w+12,h:b.h+12}),0);
                const covered=comments.filter(p=>p.x>=left-14 && p.x<=left+w+14 && p.y>=top-14 && p.y<=top+h+14).length;
                const distance=Math.hypot(x-Math.max(left,Math.min(x,left+w)),y-Math.max(top,Math.min(y,top+h)));
                const score=collision*1000+covered*100000+distance;
                if(!best || score<best.score)best={...box,score};
            }
            occupied.push(best);card.style.left=`${best.x}px`;card.style.top=`${best.y}px`;
            card.onclick=()=>emit(view.tool==='erase'?{action:'erase',annotation_id:a.annotation_id}:{action:'comment',annotation_id:a.annotation_id,x:a.x,y:a.y});
            const line=document.createElementNS(connectors.namespaceURI,'line');
            line.dataset.annotationId=a.annotation_id;line.setAttribute('x1',x);line.setAttribute('y1',y);
            line.setAttribute('x2',Math.max(best.x,Math.min(x,best.x+w)));line.setAttribute('y2',Math.max(best.y,Math.min(y,best.y+h)));connectors.append(line);
            if(data.focus?.annotation_id===a.annotation_id)card.classList.add('focused');
        }
    }
    function focusRequestedNote() {
        if(!data.focus || view.focusToken===data.focus.token)return;
        const card=[...notes.children].find(c=>c.dataset.annotationId===data.focus.annotation_id);
        if(!card)return;
        view.focusToken=data.focus.token;
        root.scrollIntoView({block:'center',behavior:'instant'});
        const r=card.getBoundingClientRect(),v=viewport.getBoundingClientRect();
        viewport.scrollLeft+=r.left+r.width/2-v.left-v.width/2;
        viewport.scrollTop+=r.top+r.height/2-v.top-v.height/2;
        card.focus({preventScroll:true});
    }
    function paint() {
        const ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);ctx.save();
        ctx.translate(canvas.width/2,canvas.height/2);ctx.rotate(view.angle*Math.PI/180);ctx.translate(-image.naturalWidth/2,-image.naturalHeight/2);ctx.drawImage(image,0,0);drawMarks(ctx);
        if(drag && drag.moved && ['pen','box'].includes(view.tool)) {
            ctx.strokeStyle='#303b43';ctx.lineWidth=2.5/scale;ctx.lineJoin='round';ctx.lineCap='round';ctx.beginPath();
            if(view.tool==='box'){const [x,y]=drag.points[0],[x2,y2]=drag.points.at(-1);ctx.rect(x,y,x2-x,y2-y);}
            else drag.points.forEach(([x,y],n)=>n?ctx.lineTo(x,y):ctx.moveTo(x,y));
            ctx.stroke();
        }
        ctx.restore();
    }
    function render(anchor=null) {
        if(!alive || !image.naturalWidth)return;
        const quarter=view.angle===90 || view.angle===270;
        const w=quarter?image.naturalHeight:image.naturalWidth,h=quarter?image.naturalWidth:image.naturalHeight;
        canvas.width=w;canvas.height=h;
        const fit=Math.min(Math.max(1,viewport.clientWidth-2)/w,Math.max(1,viewport.clientHeight-2)/h);
        canvas.style.width=`${Math.round(w*fit*view.zoom)}px`;canvas.style.height=`${Math.round(h*fit*view.zoom)}px`;sheet.style.width=canvas.style.width;sheet.style.height=canvas.style.height;scale=canvas.getBoundingClientRect().width/w;
        paint();renderNotes();label.textContent=`${Math.round(view.zoom*100)}%`;minus.disabled=view.zoom<=1 || busy;plus.disabled=view.zoom>=4 || busy;
        if(anchor)keepAnchor(anchor);
        cancelAnimationFrame(frame);frame=requestAnimationFrame(()=>{viewport.scrollLeft=view.left;viewport.scrollTop=view.top;focusRequestedNote();});
    }
    function original(e) {
        const r=canvas.getBoundingClientRect(),rx=(e.clientX-r.left)*canvas.width/r.width,ry=(e.clientY-r.top)*canvas.height/r.height,w=image.naturalWidth,h=image.naturalHeight;
        let x=rx,y=ry;
        if(view.angle===90){x=ry;y=h-1-rx;}
        else if(view.angle===180){x=w-1-rx;y=h-1-ry;}
        else if(view.angle===270){x=w-1-ry;y=rx;}
        return [Math.max(0,Math.min(w-1,Math.round(x))),Math.max(0,Math.min(h-1,Math.round(y)))];
    }
    function segmentDistance(x,y,a,b) {const dx=b[0]-a[0],dy=b[1]-a[1],t=Math.max(0,Math.min(1,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy || 1)));return Math.hypot(x-a[0]-t*dx,y-a[1]-t*dy);}
    function hit(x,y) {
        for(const a of [...annotations].reverse()) {
            if(a.kind==='pen' || a.kind==='box') {
                let pts=a.points;
                if(a.kind==='box'){const [[x1,y1],[x2,y2]]=pts;pts=[[x1,y1],[x2,y1],[x2,y2],[x1,y2],[x1,y1]];}
                if(pts.some((v,i)=>i && segmentDistance(x,y,pts[i-1],v)<12/scale))return a;
            } else if(Math.hypot(x-a.x,y-a.y)<18/scale)return a;
        }
        return null;
    }
    viewport.onscroll=()=>{view.left=viewport.scrollLeft;view.top=viewport.scrollTop;};
    canvas.onpointerdown=e=>{if(e.button!==0 || busy)return;e.preventDefault();drag={x:e.clientX,y:e.clientY,left:viewport.scrollLeft,top:viewport.scrollTop,moved:false,points:[original(e)]};canvas.setPointerCapture(e.pointerId);};
    canvas.onpointermove=e=>{
        if(!drag || busy)return;
        const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
        if(Math.abs(dx)+Math.abs(dy)>6)drag.moved=true;
        if(!drag.moved)return;
        if(view.tool==='move' || view.tool==='comment') {
            canvas.classList.toggle('panning',viewport.scrollWidth>viewport.clientWidth || viewport.scrollHeight>viewport.clientHeight);viewport.scrollLeft=drag.left-dx;viewport.scrollTop=drag.top-dy;
        } else if(view.tool==='pen' || view.tool==='box') {
            if(drag.points.length>=512)drag.points=drag.points.filter((_,i)=>i%2===0);
            drag.points.push(original(e));paint();
        }
    };
    canvas.onpointerup=e=>{
        if(!drag || busy)return;
        const completed=drag;drag=null;canvas.classList.remove('panning');
        const [x,y]=original(e),target=hit(x,y);
        if(completed.moved) {
            if(view.tool==='box')emit({action:'box',points:[completed.points[0],[x,y]]});
            else if(view.tool==='pen') {const pts=[...completed.points,[x,y]],step=Math.max(1,Math.ceil(pts.length/255));emit({action:'pen',points:pts.filter((_,i)=>i%step===0).concat([pts.at(-1)]).slice(0,256)});}
            return;
        }
        if(view.tool==='erase') {if(target)emit({action:'erase',annotation_id:target.annotation_id});else hint.textContent='Click a saved comment, sticker, line or box to erase it.';}
        else if(view.tool==='sticker')emit({action:'sticker',x,y,note:view.sticker});
        else if(view.tool==='comment' || (view.tool==='move' && target)) {
            if(target && ['pen','box'].includes(target.kind)){hint.textContent='Choose Erase to remove this drawing.';return;}
            emit({action:'comment',x,y,...(target?{annotation_id:target.annotation_id}:{})});
        }
    };
    canvas.onpointercancel=canvas.onlostpointercapture=()=>{drag=null;canvas.classList.remove('panning');paint();};
    setTool();if(busy){for(const b of root.querySelectorAll('button'))b.disabled=true;hint.textContent='Use Retry mark or Discard mark below to continue.';}image.onload=()=>render();image.src=data.src;
    const observer=new ResizeObserver(()=>render());observer.observe(viewport);
    return ()=>{alive=false;touchPoints.clear();touchView=safariView=null;
        viewport.removeEventListener('wheel',onWheel);
        viewport.removeEventListener('pointerdown',onTouchDown,true);viewport.removeEventListener('pointermove',onTouchMove,true);
        for(const event of ['pointerup','pointercancel','lostpointercapture'])viewport.removeEventListener(event,onTouchEnd,true);
        viewport.removeEventListener('gesturestart',onGestureStart);viewport.removeEventListener('gesturechange',onGestureChange);viewport.removeEventListener('gestureend',onGestureEnd);
        cancelAnimationFrame(frame);observer.disconnect();document.removeEventListener('fullscreenchange',fullscreenChange);if(imageURL)setTimeout(()=>URL.revokeObjectURL(imageURL),60000);views.set(data.view_id,view);};
}
