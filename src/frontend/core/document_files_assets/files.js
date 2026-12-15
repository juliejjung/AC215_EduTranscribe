export default function({data,parentElement}) {
    const root=parentElement.querySelector('.file-links');root.replaceChildren();
    let url;
    function fileURL() {
        if(!url){const binary=atob(data.base64),bytes=new Uint8Array(binary.length);for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);url=URL.createObjectURL(new Blob([bytes],{type:data.mime}));}
        return url;
    }
    for(const [text,download] of [['Open PDF in new tab',false],['Download PDF',true]]) {
        const link=document.createElement('a');link.textContent=text;link.href='#';
        if(download)link.download=data.filename;
        else {link.target='_blank';link.rel='noopener noreferrer';}
        link.onclick=()=>{link.href=fileURL();};root.append(link);
    }
    const caption=document.createElement('span');caption.textContent='Scan PDF · all pages';root.append(caption);
    // Give a new viewer tab time to finish reading its Blob before revoking it.
    return ()=>{if(url)setTimeout(()=>URL.revokeObjectURL(url),60000);};
}
