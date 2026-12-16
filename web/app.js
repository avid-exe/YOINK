const sample = 'https://yoink.example/media/sticky-blob';
const S = {st:'idle', p:null};
const result = $('#res');
const input = $('#url');
let generation = 0;
function status(text, state='idle') {
  S.st=state;
  result.replaceChildren();
  const panel=document.createElement('div');
  panel.className='card';
  panel.style.cssText='padding:18px;display:flex;align-items:center;gap:12px;flex-wrap:wrap';
  const label=document.createElement('span');
  label.textContent=text;
  panel.append(label);
  result.append(panel);
  window.dispatchEvent(new Event('yoink-state'));
  return panel;
}
function button(panel,label,action) {
  const b=document.createElement('button');
  b.className='btn'; b.type='button'; b.textContent=label; b.onclick=action; panel.append(b);
  return b;
}
function detect() {
  generation++;
  let host='';
  try { host=new URL(input.value).hostname.toLowerCase(); } catch {}
  S.p=PL.find(p=>p.h.some(h=>host===h || host.endsWith('.'+h))) || (input.value===sample?{id:'sample',n:'YOINK library',c:'#5271ff'}:null);
  S.st='idle';
  $('#lead').innerHTML=ic('link');
  $('#badge').textContent=S.p?S.p.n+' detected':'Auto Detect';
  $('#clear').hidden=!input.value;
  result.replaceChildren();
  window.dispatchEvent(new Event('yoink-state'));
}
async function api(path,method='GET',body) {
  const res=await fetch('/api/'+path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(22000)});
  const data=await res.json().catch(()=>({}));
  if(!res.ok) throw Object.assign(new Error(data.error || 'The server may be waking. Try again shortly.'),{status:res.status});
  return data;
}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function watch(id,seq) {
  let delay=650;
  while(seq===generation) {
    try {
      const j=await api('jobs/'+id);
      if(seq!==generation)return;
      if(j.state==='completed'){
        const panel=status('Your file is ready.','completed');
        const link=document.createElement('a'); link.className='btn pri'; link.href='/api/jobs/'+id+'/file';
        link.download='yoink.'+j.format; link.textContent='Download '+j.format.toUpperCase(); panel.append(link); return;
      }
      if(!['queued','running'].includes(j.state)){
        sessionStorage.removeItem('job');
        button(status('Job '+j.state+'.',j.state),'Try again',inspect);return;
      }
      const panel=status(j.state==='queued'?'Queued':'Converting…',j.state==='running'?'converting':'queued');
      button(panel,'Cancel',async e=>{e.currentTarget.disabled=true;try{await api('jobs/'+id,'DELETE')}catch{toast('Could not cancel. Try again.')}});
    } catch(err) {
      if(seq!==generation)return;
      if(err.status===404){sessionStorage.removeItem('job');status('This job is unavailable or expired.');return}
      status('Connection interrupted. Checking again…');
    }
    await pause(delay); delay=Math.min(8000,delay*1.6);
  }
}
async function inspect() {
  const seq=++generation, url=input.value.trim();
  if(!url){input.focus();return}
  status('Reading media details…','retrieving');
  try {
    const item=await api('metadata','POST',{url});
    if(seq!==generation)return;
    const panel=status(item.title+' · '+item.height+'p · '+Math.round(item.duration)+'s','ready');
    const format=document.createElement('select'); format.className='btn';format.setAttribute('aria-label','Output format');
    for(const f of item.formats)format.add(new Option(f.toUpperCase(),f));
    panel.append(format);
    let request=crypto.randomUUID();
    const options=document.createElement('div');
    options.style.cssText='display:flex;align-items:center;gap:8px;flex-wrap:wrap';
    panel.append(options);
    const quality=document.createElement('select');quality.className='btn';quality.setAttribute('aria-label','Video quality');
    quality.add(new Option('Source � '+item.height+'p','0'));
    for(const h of [480,360,180].filter(h=>h<item.height))quality.add(new Option(h+'p',String(h)));
    const toggle=document.createElement('input');toggle.type='checkbox';
    const trimLabel=document.createElement('label');trimLabel.append(toggle,' Trim');
    const times=document.createElement('span');
    const timeInput=(label,value)=>{
      const wrapper=document.createElement('label');wrapper.append(label+' ');
      const entry=document.createElement('input');entry.type='number';entry.min='0';entry.max=item.duration;
      entry.step='any';entry.value=value;entry.style.cssText='width:5em;padding:5px';wrapper.append(entry);times.append(wrapper);return entry;
    };
    const from=timeInput('From (s)',0), to=timeInput('To (s)',item.duration);
    options.append(quality,trimLabel,times);
    function syncOptions(){
      quality.hidden=format.value!=='mp4';
      trimLabel.hidden=!item.duration;
      times.hidden=!item.duration || !toggle.checked;
      request=crypto.randomUUID();
    }
    format.onchange=syncOptions; options.oninput=syncOptions; syncOptions();
    const submit=button(panel,'Create file',async()=>{
      submit.disabled=true;format.disabled=true;
      try {
        const setting={url,format:format.value,request,height:format.value==='mp4'?Number(quality.value):0};
        if(toggle.checked && item.duration){
          setting.start=Number(from.value);setting.end=Number(to.value);
          if(!(setting.start>=0 && setting.end>setting.start && setting.end<=item.duration))throw Error('Choose a trim range within the source duration.');
        }
        const j=await api('jobs','POST',setting);
        if(seq!==generation)return;
        sessionStorage.setItem('job',JSON.stringify({id:j.id,url}));watch(j.id,seq);
      } catch(err){submit.disabled=false;format.disabled=false;toast(err.message)}
    });
  } catch(err){if(seq===generation)button(status(err.message),'Retry',inspect)}
}
$('#form').onsubmit=e=>{e.preventDefault();inspect()};
input.oninput=detect;
$('#clear').innerHTML=ic('x');$('#clear').onclick=()=>{input.value='';detect();input.focus()};
$('#paste').innerHTML=ic('paste');$('#paste').onclick=async()=>{try{input.value=await navigator.clipboard.readText();detect()}catch{toast('Press Ctrl+V or use Paste in the link field.')}input.focus()};
$('#ptiles').onclick=e=>{const tile=e.target.closest('[data-s]');if(tile && PL.find(p=>p.id===tile.dataset.s).h.some(h=>h.includes('wikimedia.org'))){$('#image-sample').click();return} if(tile && PL.find(p=>p.id===tile.dataset.s).h.includes('archive.org')){$('#archive-sample').click();return} if(tile)toast(PL.find(p=>p.id===tile.dataset.s).n+' · link detection available. Downloads require an approved source.')};
$('#image-sample').onclick=()=>{input.value='https://commons.wikimedia.org/wiki/File:Example.jpg';detect();inspect()};
$('#archive-sample').onclick=()=>{input.value='https://archive.org/details/animated-floating-spheres-on-water';detect();inspect()};
$('#sample').onclick=()=>{input.value=sample;detect();inspect()};
$('#mascot').src='/favicon.png';
detect();
try{const saved=JSON.parse(sessionStorage.getItem('job'));if(saved){input.value=saved.url;detect();watch(saved.id,generation)}}catch{}

