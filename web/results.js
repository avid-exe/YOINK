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
  const card=element('div','card res rise'),body=element('div','rb'),top=element('div');
  top.style.cssText='display:flex;align-items:center;gap:12px';
  const mascot=element('img','mas');mascot.src='/favicon.png';mascot.alt='';
  const first=element('div','sk');first.style.cssText='width:60%;height:18px';
  const second=element('div','sk');second.style.width='45%';
  top.append(mascot,first);
  body.append(top,second,element('div','st','Retrieving media information from '+(S.p?.n||'the source')+'…'));
  card.append(body);result.replaceChildren(card);
}
function resultCard(item,choice,state='ready'){
  setActivity(state);
  const p=S.p||{},card=element('div','card res'),thumb=element('div','thumb',item.kind==='image'?'▣':item.kind==='audio'?'♫':'▶');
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
  body.append(element('h3','',item.title),meta,chips,actions);card.append(thumb,body);result.replaceChildren(card);return actions;
}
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
  let delay=450;
  while(seq===generation){
    try{
      const j=await api('jobs/'+id);
      if(seq!==generation)return;
      if(j.poster&&!item.poster){item.poster=j.poster;if(j.creator)item.creator=j.creator;sessionStorage.setItem('job',JSON.stringify(saved))}
      const actions=resultCard(item,choice,j.state==='running'?'converting':j.state);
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
            await saveFile(j,p=>{fill.style.width=p+'%';percent.textContent=p+'%';bar.setAttribute('aria-valuenow',p)},controller.signal,name);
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
      const bar=element('span','pbar'+(j.progress?'':' ind'));const fill=element('i');if(j.progress)fill.style.width=j.progress+'%';bar.append(fill);actions.append(bar);
      button(actions,'Cancel',async e=>{e.currentTarget.disabled=true;try{await api('jobs/'+id,'DELETE')}catch{toast('Could not cancel. Try again.')}});
    }catch(err){
      if(seq!==generation)return;
      if(err.status===404){sessionStorage.removeItem('job');status('This job is unavailable or expired.');return}
      status('Connection interrupted. Checking again…');
    }
    await pause(delay);delay=Math.min(6500,delay*1.5);
  }
}
async function resolveTikTokOriginal(url,signal){
  const endpoint='https://www.tikwm.com/api/video/task/';
  async function request(path,options){
    const res=await fetch(endpoint+path,{...options,signal,credentials:'omit',referrerPolicy:'no-referrer'});
    if(!res.ok)throw Error('HD provider unavailable');
    const reply=await res.json();
    if(reply.code!==0)throw Error('HD provider unavailable');
    return reply.data;
  }
  const task=await request('submit',{method:'POST',body:new URLSearchParams({web:'1',url})});
  if(!task?.task_id)throw Error('No HD task');
  for(let i=0;i<20;i++){
    await pause(1500);
    const result=await request('result?task_id='+encodeURIComponent(task.task_id));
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
  const settings=$('#media-settings');settings.hidden=false;settings.replaceChildren();
  const selector=(label,options)=>{
    const sel=element('select','btn');sel.setAttribute('aria-label',label);
    for(const [name,value] of options)sel.add(new Option(name,value));
    settings.append(sel);return sel;
  };
  const format=selector('Output format',item.formats.map(f=>[f.toUpperCase(),f]));
  const quality=selector('Video quality',[['Maximum quality - '+item.width+' x '+item.height,0],...[1080,720,480,360,180].filter(h=>h<item.height).map(h=>[h+'p',h])]);
  const trimLabel=element('label','btn'),trim=element('input');trim.type='checkbox';trimLabel.append(trim,' Trim');settings.append(trimLabel);
  const times=element('div','trow');settings.append(times);
  const timeField=(name,v)=>{const label=element('label','',name),field=element('input');field.type='number';field.min=0;field.max=item.duration;field.step='any';field.value=v;field.style.width='5em';label.append(field);times.append(label);return field};
  const from=timeField('Start (s)',0),to=timeField('End (s)',item.duration);
  let original;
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
    const actions=resultCard(item,choice);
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
    const submit=actionButton(actions,fullTikTok?'Download standard':'Download',async()=>{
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

