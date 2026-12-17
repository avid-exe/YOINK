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
async function saveFile(job,onProgress,signal){
  const href='/api/jobs/'+job.id+'/file';
  let objectUrl;
  if(job.output_bytes>3_900_000){
    const parts=[],size=3*1024*1024;
    for(let start=0;start<job.output_bytes;start+=size){
      const end=Math.min(start+size,job.output_bytes)-1;
      onProgress(Math.floor(100*start/job.output_bytes));
      const r=await fetch(href,{headers:{Range:'bytes='+start+'-'+end},signal:AbortSignal.any([signal,AbortSignal.timeout(30000)])});
      if(r.status!==206 || r.headers.get('content-range')!=='bytes '+start+'-'+end+'/'+job.output_bytes)throw Error('Download interrupted. Try again.');
      const part=await r.blob();
      if(part.size!==end-start+1)throw Error('Incomplete response. Try again.');
      parts.push(part);
    }
    objectUrl=URL.createObjectURL(new Blob(parts,{type:parts[0].type}));
  }else{
    const r=await fetch(href,{signal:AbortSignal.any([signal,AbortSignal.timeout(30000)])});
    if(!r.ok)throw Error('Download interrupted. Try again.');
    const blob=await r.blob();
    if(blob.size!==job.output_bytes)throw Error('Incomplete response. Try again.');
    objectUrl=URL.createObjectURL(blob);
  }
  const a=element('a');a.href=objectUrl;a.download='yoink.'+job.format;document.body.append(a);a.click();a.remove();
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
          setActivity('downloading');label.textContent='Downloading�';
          const cancel=button(actions,'Cancel',()=>controller.abort());
          try{
            await saveFile(j,p=>{label.textContent='Downloading '+p+'%'},controller.signal);
            label.textContent='Complete';save.textContent='Save again';
          }catch(err){
            label.textContent=controller.signal.aborted?'Cancelled':'Download interrupted';
            save.textContent='Retry download';
            if(!controller.signal.aborted&&seq===generation)toast(err.message);
          }finally{
            if(activeTransfer===controller)activeTransfer=null;
            if(seq===generation)setActivity('ready');
            cancel.remove();save.disabled=false;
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
  function render(){
    const request=crypto.randomUUID();
    quality.hidden=format.value!=='mp4';trimLabel.hidden=!item.duration;times.hidden=!trim.checked||!item.duration;
    const choice={format:format.value,height:format.value==='mp4'?Number(quality.value):0};
    if(trim.checked&&item.duration){choice.start=Number(from.value);choice.end=Number(to.value)}
    const actions=resultCard(item,choice);
    const submit=actionButton(actions,'Download',async()=>{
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

