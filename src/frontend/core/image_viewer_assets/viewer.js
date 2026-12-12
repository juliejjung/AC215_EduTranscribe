export default function({data,parentElement,setTriggerValue}) {
    const root=parentElement.querySelector('.viewer'); root.replaceChildren();
    // Keep only viewport settings in browser memory, never images or notes.
    const views=globalThis.__eduImageViews || (globalThis.__eduImageViews=new Map());
    const view=views.get(data.view_id) || {zoom:1,angle:0,left:0,top:0};
    views.delete(data.view_id);views.set(data.view_id,view);
    while(views.size>32)views.delete(views.keys().next().value);
    const toolbar=document.createElement('div'); toolbar.className='toolbar';toolbar.role='toolbar';toolbar.setAttribute('aria-label','Handwriting image controls');
    const viewport=document.createElement('div');viewport.className='viewport';viewport.tabIndex=0;viewport.setAttribute('role','region');viewport.setAttribute('aria-label','Handwriting image. Zoom to inspect; drag to pan.');
    const surface=document.createElement('div');surface.className='surface';
    const canvas=document.createElement('canvas');canvas.setAttribute('role','img');canvas.setAttribute('aria-label','Handwriting page with numbered note pins');surface.append(canvas);viewport.append(surface);
    const hint=document.createElement('p');hint.className='hint';hint.textContent='Click to add a note or open a pin. Drag to move a zoomed page.';
    const label=document.createElement('span');label.className='zoom-label';label.setAttribute('aria-live','polite');
    const image=new Image();let alive=true,frame=0,drag=null;
    function button(text,aria,action) {const b=document.createElement('button');b.textContent=text;b.setAttribute('aria-label',aria);b.onclick=action;toolbar.append(b);return b;}
    const minus=button('−','Zoom out',()=>zoom(view.zoom/1.25));toolbar.append(label);
    const plus=button('+','Zoom in',()=>zoom(view.zoom*1.25));
    button('Rotate','Rotate clockwise',()=>{view.angle=(view.angle+90)%360;view.left=view.top=0;render();});
    button('Reset view','Reset view',()=>{Object.assign(view,{zoom:1,angle:0,left:0,top:0});render();});
    root.append(toolbar,viewport,hint);
    function zoom(value) {view.zoom=Math.max(1,Math.min(4,value));render();}
    function render() {
        if(!alive || !image.naturalWidth) return;
        const quarter=view.angle===90 || view.angle===270;
        const w=quarter?image.naturalHeight:image.naturalWidth,h=quarter?image.naturalWidth:image.naturalHeight;
        canvas.width=w;canvas.height=h;
        const ctx=canvas.getContext('2d');ctx.translate(w/2,h/2);ctx.rotate(view.angle*Math.PI/180);ctx.drawImage(image,-image.naturalWidth/2,-image.naturalHeight/2);
        const fit=Math.min(Math.max(1,viewport.clientWidth-2)/w,Math.max(1,viewport.clientHeight-2)/h);
        canvas.style.width=`${Math.round(w*fit*view.zoom)}px`;canvas.style.height=`${Math.round(h*fit*view.zoom)}px`;
        label.textContent=`${Math.round(view.zoom*100)}%`;minus.disabled=view.zoom<=1;plus.disabled=view.zoom>=4;
        frame=requestAnimationFrame(()=>{viewport.scrollLeft=view.left;viewport.scrollTop=view.top;});
    }
    viewport.onscroll=()=>{view.left=viewport.scrollLeft;view.top=viewport.scrollTop;};
    canvas.onpointerdown=e=>{if(e.button!==0)return;drag={x:e.clientX,y:e.clientY,left:viewport.scrollLeft,top:viewport.scrollTop,moved:false};canvas.setPointerCapture(e.pointerId);};
    canvas.onpointermove=e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>6)drag.moved=true;if(drag.moved){canvas.classList.toggle('panning',viewport.scrollWidth>viewport.clientWidth || viewport.scrollHeight>viewport.clientHeight);viewport.scrollLeft=drag.left-dx;viewport.scrollTop=drag.top-dy;}};
    canvas.onpointerup=e=>{
        if(!drag)return;const moved=drag.moved;drag=null;canvas.classList.remove('panning');if(moved)return;
        const r=canvas.getBoundingClientRect(),rx=(e.clientX-r.left)*canvas.width/r.width,ry=(e.clientY-r.top)*canvas.height/r.height;
        const w=image.naturalWidth,h=image.naturalHeight;
        let x=rx,y=ry;
        if(view.angle===90){x=ry;y=h-1-rx;}
        else if(view.angle===180){x=w-1-rx;y=h-1-ry;}
        else if(view.angle===270){x=w-1-ry;y=rx;}
        setTriggerValue('click',{x:Math.max(0,Math.min(w-1,Math.round(x))),y:Math.max(0,Math.min(h-1,Math.round(y)))});
    };
    canvas.onpointercancel=canvas.onlostpointercapture=()=>{drag=null;canvas.classList.remove('panning');};
    image.onload=render;image.src=data.src;
    const observer=new ResizeObserver(render);observer.observe(viewport);
    return ()=>{alive=false;cancelAnimationFrame(frame);observer.disconnect();views.set(data.view_id,view);};
}
