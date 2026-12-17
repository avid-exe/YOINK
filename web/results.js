/* Result cards reuse the layout, skeleton and brand treatments from the design artifact. */
function element(tag,cls,text){
  const e=document.createElement(tag);
  if(cls)e.className=cls;
  if(text!==undefined)e.textContent=text;
  return e;
}
function elapsed(seconds){
  const value=Math.floor(seconds);return Math.floor(value/60)+':'+String(value%60).padStart(2,'0');
}
function setActivity(value){
  S.st=value;window.dispatchEvent(new Event('yoink-state'));
}
function renderLoading(){
  setActivity('retrieving');
  const card=element('div','card res'+(viewTransitionsEnabled()?'':' rise')),body=element('div','rb'),top=element('div');
  top.style.cssText='display:flex;align-items:center;gap:12px';
  const mascot=element('img','mas');mascot.src='/favicon.png';mascot.alt='';
  const first=element('div','sk');first.style.cssText='width:60%;height:18px';
  const second=element('div','sk');second.style.width='45%';
  top.append(mascot,first);
  body.append(top,second,element('div','st','Retrieving media information from '+(S.p?.n||'the source')+'…'));
  card.append(body);swapResult(()=>result.replaceChildren(card));
}
function resultCard(item,choice,state='ready',animate=true){
  setActivity(state);
  const p=S.p||{},card=element('div','card res'+(animate&&!viewTransitionsEnabled()?' result-enter':'')),thumb=element('div','thumb',item.kind==='image'?'▣':item.kind==='audio'?'♫':'▶');
  const color=p.id==='tt'?'#ef2855':p.c||'#5271ff';
  thumb.style.background='linear-gradient(135deg,'+color+',color-mix(in srgb,'+color+' 46%,#10131c))';
  thumb.setAttribute('aria-hidden','true');
  if(typeof item.poster==='string' && item.poster.startsWith('data:image/jpeg;base64,')){
    const frame=element('img','media-poster');frame.src=item.poster;frame.alt='';
    thumb.replaceChildren(frame);thumb.style.background='var(--sf)';
  }
  if(item.duration)thumb.append(element('span','dur',elapsed(item.duration)));
  const body=element('div','rb'),meta=element('div','meta'),chips=element('div','chips'),actions=element('div','act');
  if(item.creator)meta.append(element('b','',item.creator));
  meta.append(element('span','',p.n||'YOINK library'));
  if(item.duration)meta.append(element('span','',elapsed(item.duration)));
  chips.append(element('span','',choice.format.toUpperCase()));
  const quality=item.kind==='image'?item.width+' × '+item.height:choice.format==='mp3'?'128 kbps':choice.height?choice.height+'p':item.width+' x '+item.height;
  chips.append(element('span','',quality));
  if(choice.format==='mp4' && !choice.height && choice.end==null){
    for(const [codec,rate] of [[item.video_codec,item.video_bitrate],[item.audio_codec,item.audio_bitrate]]){
      if(codec)chips.append(element('span','',codec.toUpperCase()+(Number(rate)>0?' / '+Math.round(rate/1000)+' kbps':'')));
    }
    const [frames,seconds]=String(item.fps||'').split('/').map(Number);
    if(seconds&&frames)chips.append(element('span','',(frames/seconds).toFixed(2)+' fps'));
  }
  const duration=choice.end!=null?choice.end-(choice.start||0):item.duration;
  const estimate=choice.format==='mp3'?duration*16000:item.source_bytes && !choice.height?item.source_bytes*(item.duration?duration/item.duration:1):0;
  if(estimate)chips.append(element('span','','~'+(estimate/1e6).toFixed(1)+' MB'));
  if(choice.end!=null)chips.append(element('span','','Trimmed · '+elapsed(duration)));
  body.append(element('h3','',item.title),meta,chips,actions);card.append(thumb,body);swapResult(()=>result.replaceChildren(card),animate);return actions;
}
function setProgress(fill,percent){fill.style.transform='scaleX('+(Math.max(0,Math.min(100,percent))/100)+')'}
function actionButton(panel,label,fn){
  const b=button(panel,label,fn);b.classList.add('pri');b.prepend(document.createRange().createContextualFragment(ic('dl')));return b;
}
let activeTransfer;
async function saveFile(job,onProgress,signal,name){
  const href='/api/jobs/'+job.id+'/file',total=job.output_bytes,parts=[];
  const ranged=total>3_900_000,step=ranged?3*1024*1024:total;
  if(!(total>0))throw Error('File is empty.');
  let received=0,type;
  for(let start=0;start<total;start+=step){
    const end=Math.min(start+step,total)-1;
    const r=await fetch(href,{headers:ranged?{Range:'bytes='+start+'-'+end}:{},signal:AbortSignal.any([signal,AbortSignal.timeout(30000)])});
    if(!r.ok || (ranged && (r.status!==206 || r.headers.get('content-range')!=='bytes '+start+'-'+end+'/'+total)))throw Error('Download interrupted. Try again.');
    type=r.headers.get('content-type');
    const reader=r.body.getReader();
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      received+=value.length;
      if(received>end+1){await reader.cancel();throw Error('Unexpected file length.')}
      parts.push(value);onProgress(Math.floor(100*received/total));
    }
    if(received!==end+1)throw Error('Incomplete response. Try again.');
  }
  const objectUrl=URL.createObjectURL(new Blob(parts,{type}));
  const a=element('a');a.href=objectUrl;a.download=name;document.body.append(a);a.click();a.remove();
  if(objectUrl)setTimeout(()=>URL.revokeObjectURL(objectUrl),60000);
}
async function followJob(saved,seq,automatic){
  const {id,item,choice}=saved;
  let delay=450,firstCard=true;
  while(seq===generation){
    try{
      const j=await api('jobs/'+id);
      if(seq!==generation)return;
      if(j.poster&&!item.poster){item.poster=j.poster;if(j.creator)item.creator=j.creator;sessionStorage.setItem('job',JSON.stringify(saved))}
      const actions=resultCard(item,choice,j.state==='running'?'converting':j.state,firstCard);firstCard=false;
      if(j.state==='completed'){
        let save;
        const start=async()=>{
          save.disabled=true;
          const controller=new AbortController();activeTransfer=controller;
          setActivity('downloading');label.textContent='Downloading';save.hidden=true;
          const bar=element('span','pbar'),fill=element('i'),percent=element('span','st','0%');
          bar.setAttribute('role','progressbar');bar.setAttribute('aria-label','Downloading');
          bar.append(fill);actions.append(bar,percent);
          const cancel=button(actions,'Cancel',()=>controller.abort());
          try{
            const title=(item.title||'media').normalize('NFKC').replace(/[^\p{L}\p{N}_-]+/gu,'-').slice(0,80).replace(/^-+|-+$/g,'')||'media';
            const name='YOINK-'+(S.p?.n||'Library').replace(/[^a-z0-9]+/gi,'-')+'-'+title+'.'+j.format;
            await saveFile(j,p=>{setProgress(fill,p);percent.textContent=p+'%';bar.setAttribute('aria-valuenow',p)},controller.signal,name);
            label.textContent='Complete';save.textContent='Save again';
          }catch(err){
            label.textContent=controller.signal.aborted?'Cancelled':'Download interrupted';
            save.textContent='Retry download';
            if(!controller.signal.aborted&&seq===generation)toast(err.message);
          }finally{
            if(activeTransfer===controller)activeTransfer=null;
            if(seq===generation)setActivity('ready');
            bar.remove();percent.remove();cancel.remove();save.hidden=false;save.disabled=false;
          }
        };
        const label=element('span','st ok','Complete');actions.append(label);
        save=actionButton(actions,'Save file',start);
        if(automatic)await start();
        return;
      }
      if(!['running','queued'].includes(j.state)){
        sessionStorage.removeItem('job');actions.append(element('span','st','Job '+j.state));button(actions,'Try again',inspect);return;
      }
      actions.append(element('span','st',j.state==='queued'?'Queued…':'Converting…'));
      const bar=element('span','pbar'+(j.progress?'':' ind'));const fill=element('i');if(j.progress)setProgress(fill,j.progress);bar.append(fill);actions.append(bar);
      button(actions,'Cancel',async e=>{e.currentTarget.disabled=true;try{await api('jobs/'+id,'DELETE')}catch{toast('Could not cancel. Try again.')}});
    }catch(err){
      if(seq!==generation)return;
      if(err.status===404){sessionStorage.removeItem('job');status('This job is unavailable or expired.');return}
      status('Connection interrupted. Checking again…');
    }
    await pause(delay);delay=Math.min(6500,delay*1.5);
  }
}
async function resolvePost(action,fields,signal){
  const response=await fetch('/api/resolve-post',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({action,...fields}),signal});
  if(!response.ok)throw Error('Source unavailable. Try again shortly.');
  return response.json();
}
async function resolveTikTokOriginal(url,signal){
  const task=await resolvePost('submit',{url},signal);
  if(!task?.task_id)throw Error('No HD task');
  for(let i=0;i<20;i++){
    await pause(1500);
    const result=await resolvePost('result',{task:task.task_id},signal);
    if(result.status===3)break;
    if(result.status!==2)continue;
    const detail=result.detail;
    const link=new URL(detail.download_url);
    const expected=new URL(url).pathname.match(/\/video\/(\d+)/);
    if(expected && String(detail.id)!==expected[1])break;
    if(link.protocol!=='https:'||link.username||link.password||link.port||
       !link.hostname.endsWith('.tokcdn.com')||!(detail.size>0 && detail.size<=64*1024*1024))break;
    return {href:link.href,size:detail.size,id:String(detail.id)};
  }
  throw Error('No eligible HD file');
}
function showReady(url,item,seq){
  const settings=$('#media-settings');settings.hidden=false;settings.dataset.ready='1';settings.replaceChildren();
  const selector=(label,options)=>{
    const sel=element('select','btn');sel.setAttribute('aria-label',label);
    for(const [name,value] of options)sel.add(new Option(name,value));
    settings.append(sel);return sel;
  };
  const format=selector('Output format',item.formats.map(f=>[f.toUpperCase(),f]));
  const quality=selector('Video quality',[['Auto quality',0],...[1080,720,480,360,180].filter(h=>h<item.height).map(h=>[h+'p',h])]);
  const trimLabel=element('label','btn'),trim=element('input');trim.type='checkbox';trimLabel.append(document.createRange().createContextualFragment(ic('cut')),trim,' Trim');settings.append(trimLabel);
  const times=element('div','trow');settings.append(times);
  const timeField=(name,v)=>{const label=element('label','',name),field=element('input');field.type='number';field.min=0;field.max=item.duration;field.step='any';field.value=v;field.style.width='5em';label.append(field);times.append(label);return field};
  const from=timeField('Start (s)',0),to=timeField('End (s)',item.duration);
  let original,firstRender=true;
  let hdStatus='Checking original HD...';
  if(S.p?.id==='tt'){
    const controller=new AbortController();activeTransfer=controller;
    const signal=AbortSignal.any([controller.signal,AbortSignal.timeout(45000)]);
    resolveTikTokOriginal(url,signal).then(file=>{original=file}).catch(()=>{hdStatus='Original HD unavailable'}).finally(()=>{
      if(activeTransfer===controller)activeTransfer=null;
      if(seq===generation && !settings.querySelector(':disabled'))render();
    });
  }
  function render(){
    const request=crypto.randomUUID();
    quality.hidden=format.value!=='mp4';trimLabel.hidden=!item.duration;times.hidden=!trim.checked||!item.duration;
    const choice={format:format.value,height:format.value==='mp4'?Number(quality.value):0};
    if(trim.checked&&item.duration){choice.start=Number(from.value);choice.end=Number(to.value)}
    const actions=resultCard(item,choice,'ready',firstRender);firstRender=false;
    const fullTikTok=S.p?.id==='tt' && choice.format==='mp4' && !choice.height && choice.end==null;
    if(fullTikTok){
      if(original){
        const form=element('form');form.method='POST';form.action='/api/original';
        for(const [name,value] of Object.entries({url:original.href,id:original.id})){
          const field=element('input');field.type='hidden';field.name=name;field.value=value;form.append(field);
        }
        const download=element('button','btn pri','Download original HD ('+(original.size/1e6).toFixed(1)+' MB)');
        download.type='submit';form.append(download);actions.append(form);
      }else actions.append(element('span','st',hdStatus));
    }
    const submit=actionButton(actions,fullTikTok?'Download standard':item.original_format===choice.format?'Download original photo':['ig','pn'].includes(S.p?.id) && item.kind==='video' && choice.format==='mp4' && !choice.height && choice.end==null && Math.min(item.width,item.height)>=720?'Download HD':'Download',async()=>{
      if(choice.end!=null && !(choice.start>=0&&choice.end>choice.start&&choice.end<=item.duration)){toast('Choose a trim range within the source duration.');return}
      submit.disabled=true;setActivity('queued');
      for(const field of settings.querySelectorAll('input,select'))field.disabled=true;
      try{
        const j=await api('jobs','POST',{url,request,...choice});
        if(seq!==generation)return;
        const saved={id:j.id,url,item,choice};sessionStorage.setItem('job',JSON.stringify(saved));
        await followJob(saved,seq,true);
      }catch(err){if(seq!==generation)return;setActivity('ready');submit.disabled=false;for(const field of settings.querySelectorAll('input,select'))field.disabled=false;toast(err.message)}
    });
  }
  settings.oninput=render;render();
}

async function fetchPhoto(url,signal,limit){
  const r=await fetch(url,{signal,credentials:'omit',referrerPolicy:'no-referrer',redirect:'error'});
  if(!r.ok)throw Error();
  const type=r.headers.get('content-type')?.split(';')[0];
  const ext={'image/jpeg':'jpg','image/png':'png','image/webp':'webp','image/avif':'avif'}[type];
  if(!ext)throw Error();
  const reader=r.body.getReader(),parts=[];let size=0;
  while(true){
    const {done,value}=await reader.read();if(done)break;
    size+=value.length;if(size>limit){await reader.cancel();throw Error("Photo download exceeds the size limit.")}
    parts.push(value);
  }
  return {blob:new Blob(parts,{type}),ext};
}
async function photoPost(url,id,seq){
  const data=await resolvePost('photos',{url},AbortSignal.timeout(20000));
  if(String(data?.id)!==id || !Array.isArray(data.images) || !data.images.length || data.images.length>100)throw Error('No photo slides available.');
  const urls=data.images.map(value=>{
    const u=new URL(value);
    if(u.protocol!=='https:' || u.username || u.password || u.port ||
       !['.tiktokcdn.com','.tiktokcdn-us.com','.tiktokcdn-eu.com'].some(host=>u.hostname.endsWith(host)))throw Error('Unsupported photo source.');
    return u.href;
  });
  if(seq!==generation)return;
  const card=element('div','card res'+(viewTransitionsEnabled()?'':' result-enter')),preview=element('img','photo-slide'),body=element('div','rb');
  let slide=0,packing=false;
  const picker=element('div','slide-controls');picker.setAttribute('role','group');picker.setAttribute('aria-label','Photo navigation');
  const previous=button(picker,'\u2039',()=>move(-1)),count=element('span','slide-count');
  previous.setAttribute('aria-label','Previous photo');picker.append(count);
  const next=button(picker,'\u203a',()=>move(1));next.setAttribute('aria-label','Next photo');
  function updateNavigation(){
    previous.disabled=packing||slide===0;next.disabled=packing||slide===urls.length-1;
    count.textContent=(slide+1)+' / '+urls.length;
  }
  function move(delta){
    const dest=slide+delta;
    if(packing||dest<0||dest>=urls.length)return;
    slide=dest;updateNavigation();select();
  }
  picker.addEventListener('keydown',e=>{
    if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();move(e.key==='ArrowLeft'?-1:1)}
  });
  const info=element('div','st'),actions=element('div','act');
  const save=element('a','btn pri','Download photo');save.hidden=true;
  actions.append(picker,save);body.append(element('h3','',data.title||'TikTok photos'),info,actions);
  card.append(preview,body);swapResult(()=>result.replaceChildren(card));setActivity('ready');
  let objectUrl;
  async function select(){
    activeTransfer?.abort();
    const controller=new AbortController();activeTransfer=controller;
    const signal=AbortSignal.any([controller.signal,AbortSignal.timeout(30000)]);
    if(objectUrl)URL.revokeObjectURL(objectUrl);
    preview.removeAttribute('src');save.hidden=true;save.removeAttribute('href');info.textContent='Loading photo...';
    const index=slide;
    try{
      const {blob,ext}=await fetchPhoto(urls[index],signal,64*1024*1024);
      const size=blob.size,bitmap=await createImageBitmap(blob);
      const dimensions=bitmap.width+' x '+bitmap.height;bitmap.close();
      if(seq!==generation||signal.aborted)return;
      objectUrl=URL.createObjectURL(blob);
      controller.signal.addEventListener('abort',()=>URL.revokeObjectURL(objectUrl),{once:true});
      preview.src=objectUrl;preview.alt='Photo '+(index+1);
      save.download='YOINK-'+id+'-photo-'+String(index+1).padStart(2,'0')+'.'+ext;
      save.href=objectUrl;save.hidden=false;
      info.textContent=dimensions+' / '+ext.toUpperCase()+' / '+Math.round(size/1000)+' KB';
    }catch{if(seq===generation&&!controller.signal.aborted)info.textContent='Photo unavailable. Select another slide or retry the link.'}
  }
  const album=button(actions,'Download all photos (.zip)',async()=>{
    const controller=new AbortController();
    const signal=AbortSignal.any([controller.signal,activeTransfer.signal]);
    album.disabled=true;packing=true;updateNavigation();
    const cancel=button(actions,'Cancel ZIP',()=>controller.abort());
    const message=element('span','st');message.setAttribute('role','status');actions.append(message);
    setActivity('downloading');
    try{
      const files=[];let remaining=64*1024*1024;
      for(const [index,address] of urls.entries()){
        message.textContent='Preparing photo '+(index+1)+' of '+urls.length;
        const {blob,ext}=await fetchPhoto(address,AbortSignal.any([signal,AbortSignal.timeout(30000)]),remaining);
        const number=String(index+1).padStart(String(urls.length).length,'0');
        const name='YOINK-'+id+'-photo-'+number+'.'+ext;
        remaining-=blob.size+76+2*name.length;
        if(remaining<22)throw Error('This album exceeds the 64 MiB ZIP limit.');
        files.push({name,bytes:new Uint8Array(await blob.arrayBuffer())});
      }
      signal.throwIfAborted();
      const href=URL.createObjectURL(photoZip(files));
      const link=element('a');link.href=href;link.download='YOINK-'+id+'-photos.zip';
      document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(href),60000);
      message.textContent='ZIP ready';
    }catch{message.textContent=controller.signal.aborted?'Cancelled':'Could not save the full album. Retry or download individual photos.'}
    finally{cancel.remove();album.disabled=false;packing=false;updateNavigation();if(seq===generation)setActivity('ready');}
    setTimeout(()=>message.remove(),6000);
  });
  updateNavigation();await select();
}

// ZIP32 stored entries preserve the original image bytes. Names are generated ASCII.
function photoZip(files){
  const local=[],directory=[];
  let offset=0,centralSize=0;
  const table=Uint32Array.from({length:256},(_,n)=>{
    for(let bit=0;bit<8;bit++)n=(n>>>1)^((n&1)?0xedb88320:0);
    return n;
  });
  function fields(values){
    const data=new Uint8Array(values.reduce((n,[width])=>n+width,0));
    const view=new DataView(data.buffer);let pos=0;
    for(const [width,value] of values){
      if(width===4)view.setUint32(pos,value,true);else view.setUint16(pos,value,true);
      pos+=width;
    }
    return data;
  }
  for(const {name,bytes} of files){
    const filename=new TextEncoder().encode(name);
    let crc=0xffffffff;
    for(const byte of bytes)crc=(crc>>>8)^table[(crc^byte)&255];
    const common=[[2,20],[2,0],[2,0],[2,0],[2,33],[4,~crc],[4,bytes.length],[4,bytes.length],[2,filename.length],[2,0]];
    const header=fields([[4,0x04034b50],...common]);
    const record=fields([[4,0x02014b50],[2,20],...common,[2,0],[2,0],[2,0],[4,0],[4,offset]]);
    local.push(header,filename,bytes);directory.push(record,filename);
    offset+=header.length+filename.length+bytes.length;centralSize+=record.length+filename.length;
  }
  const end=fields([[4,0x06054b50],[2,0],[2,0],[2,files.length],[2,files.length],[4,centralSize],[4,offset],[2,0]]);
  return new Blob([...local,...directory,end],{type:'application/zip'});
}
