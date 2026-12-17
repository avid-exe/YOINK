const sample = 'https://yoink.example/media/sticky-blob';
const S = {st:'idle', p:null};
const result = $('#res');
const input = $('#url');
let generation = 0;
let activeResultTransition, resultSwapVersion = 0;
const viewTransitionsEnabled = () => typeof document.startViewTransition === 'function' && !motionQuery.matches;
function swapResult(apply, animate = viewTransitionsEnabled()) {
  const version = ++resultSwapVersion;
  if (activeResultTransition) { activeResultTransition.skipTransition(); activeResultTransition = null; }
  const update = () => { if (version === resultSwapVersion) apply(); };
  if (!animate || !viewTransitionsEnabled()) { update(); return; }
  const transition = document.startViewTransition(update);
  activeResultTransition = transition;
  transition.ready.catch(() => {});
  transition.updateCallbackDone.catch(() => {});
  transition.finished.catch(() => {}).finally(() => { if (activeResultTransition === transition) activeResultTransition = null; });
}
const idleSettings=$('#media-settings').innerHTML;
function showIdleSettings(){const settings=$('#media-settings');if(settings.dataset.ready==='1'){settings.innerHTML=idleSettings;delete settings.dataset.ready;settings.oninput=null}settings.hidden=false}
const registry=new Map();
const registryReady=fetch('/platforms.json').then(r=>r.json()).then(rows=>{
  for(const row of rows){
    registry.set(row.id,row);
    const brand=PL.find(p=>p.id===row.id);
    if(brand){
      brand.h=row.hosts;
      brand.available=['export-verified','official-link-verified'].includes(row.status);
      brand.availabilityLabel=row.last_check_result||row.status;
    }
  }
  syncPlatformTiles();
}).catch(()=>{});
function officialLink(panel,url,label){
  let target;
  try{target=new URL(url)}catch{return}
  if(target.protocol!=='https:'||target.username||target.password)return;
  const link=document.createElement('a');link.className='btn';link.href=target.href;
  link.target='_blank';link.rel='noopener noreferrer';link.textContent=label;panel.append(link);
}
function status(text, state='idle') {
  S.st=state;
  const panel=document.createElement('div');
  panel.className='card';
  panel.style.cssText='padding:18px;display:flex;align-items:center;gap:12px;flex-wrap:wrap';
  const label=document.createElement('span');
  label.textContent=text;
  panel.append(label);
  swapResult(()=>result.replaceChildren(panel));
  window.dispatchEvent(new Event('yoink-state'));
  return panel;
}
function button(panel,label,action) {
  const b=document.createElement('button');
  b.className='btn'; b.type='button'; b.textContent=label; b.onclick=action; panel.append(b);
  return b;
}
window.addEventListener('yoink-state',()=>{
  const go=$('#go'),busy=S.st==='retrieving';
  go.disabled=busy;
  go.setAttribute('aria-busy',String(busy));
  go.textContent=busy?'Yoinking...':'Yoink it!';
  if(busy)go.prepend(element('span','spin'));
});
function detect() {
  activeTransfer?.abort();generation++;showIdleSettings();
  let host='';
  try { host=new URL(input.value).hostname.toLowerCase(); } catch {}
  S.p=PL.find(p=>p.h.some(h=>host===h || host.endsWith('.'+h))) || (input.value===sample?{id:'sample',n:'YOINK library',c:'#5271ff'}:null);
  S.st='idle';
  const brand=S.p && S.p.id!=='sample'?pi(S.p):ic('link');
  $('#lead').innerHTML=ic('link');
  const badge=$('#badge');
  const state=S.p?S.p.id:input.value.trim()?(host?'unsupported':'invalid'):'empty';
  if(badge.dataset.state!==state){
    badge.dataset.state=state;
    badge.className='badge';badge.dataset.available=String(S.p?.available!==false);
    badge.innerHTML=S.p?brand:'<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 7V5a2 2 0 0 1 2-2h2M17 3h2a2 2 0 0 1 2 2v2M21 17v2a2 2 0 0 1-2 2h-2M7 21H5a2 2 0 0 1-2-2v-2"/><path class="sl" d="M7 12h10"/></svg>';
    const label=S.p?S.p.n+' detected':state==='unsupported'?'Platform not supported':state==='invalid'?'Enter a valid link':'Auto Detect';
    badge.append(element('span','',label));
    if(S.p){
      const mascot=$('#mascot');
      mascot.classList.remove('grab');
      void badge.offsetWidth;
      badge.classList.add('ok');mascot.classList.add('grab');
    }
    else if(state!=='empty')badge.classList.add(state==='invalid'?'er':'wn');
  }
  $('#clear').hidden=!input.value;
  swapResult(()=>result.replaceChildren(),false);
  window.dispatchEvent(new Event('yoink-state'));
}
async function api(path,method='GET',body) {
  const res=await fetch('/api/'+path,{method,headers:body?{'Content-Type':'application/json'}:{},body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(22000)});
  const data=await res.json().catch(()=>({}));
  if(!res.ok) throw Object.assign(new Error(data.error || 'The server may be waking. Try again shortly.'),{status:res.status});
  return data;
}
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));
async function inspect() {
  await registryReady;
  activeTransfer?.abort();
  const seq=++generation, url=input.value.trim();
  if(!url){input.focus();return}
  showIdleSettings();
  renderLoading();
  try {
    const photoId=S.p?.id==='tt' && new URL(url).pathname.match(/^\/@[^/]+\/photo\/(\d+)\/?$/)?.[1];
    if(photoId){await photoPost(url,photoId,seq);return}
    let item;
    do {
      item=await api('metadata','POST',{url});
      if(seq!==generation)return;
      if(item.pending)await pause(1600);
    } while(item.pending && seq===generation);
    if(item.kind==='link'){
      const spotifyId=S.p?.id==='spotify' && new URL(url).pathname.match(/^\/(?:intl-[a-z-]+\/)?track\/([A-Za-z0-9]{22})\/?$/)?.[1];
      if(spotifyId){
        let track;
        try{track=await api('spotify-track','POST',{id:spotifyId,action:'lookup'})}catch{}
        if(seq!==generation)return;
        if(track){
          const panel=status(track.artist+' / '+track.title);
          if(track.source){
            if(track.download)officialLink(panel,track.download,'Download from '+track.source);
            else{
              const form=element('form');form.method='POST';form.action='/api/spotify-track';
              for(const [name,value] of Object.entries({id:spotifyId,action:'file'})){
                const field=element('input');field.type='hidden';field.name=name;field.value=value;form.append(field);
              }
              const save=element('button','btn pri','Download MP3');save.type='submit';form.append(save);panel.append(form);
            }
            officialLink(panel,track.page,track.credit+' on '+track.source);
            if(track.source==='Incompetech')officialLink(panel,'https://creativecommons.org/licenses/by/4.0/','CC BY 4.0');
          }else officialLink(panel,'https://spotisaver.net/en/track/'+spotifyId+'/','Find MP3 on Spotisaver');
          officialLink(panel,item.official_url,'Open Spotify');return;
        }
        const panel=status('Spotify track');
        officialLink(panel,'https://spotisaver.net/en/track/'+spotifyId+'/','Find MP3 on Spotisaver');
        officialLink(panel,item.official_url,'Open Spotify');return;
      }
      const panel=status('Listen on '+item.title);
      const link=document.createElement('a');link.className='btn pri';link.href=item.official_url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Open '+item.title;panel.append(link);return;
    }
    if(seq!==generation)return;
    showReady(url,item,seq);
  } catch(err){
    if(seq!==generation)return;
    const panel=status(err.message);
    button(panel,'Retry',inspect);
    if(S.p && S.p.h)officialLink(panel,url,'Open on '+S.p.n);
    if(S.p?.id==='yt' && err.status===422){
      try{
        const endpoint=new URL('https://www.youtube.com/oembed');endpoint.search=new URLSearchParams({url,format:'json'});
        const response=await fetch(endpoint,{credentials:'omit',signal:AbortSignal.timeout(5000)});
        if(response.ok){
          const info=await response.json();
          if(seq===generation && typeof info.title==='string')panel.prepend(element('strong','',info.title));
        }
      }catch{/* The provider error and playback link remain usable. */}
    }
  }
}
$('#form').onsubmit=e=>{e.preventDefault();inspect()};
input.oninput=detect;
$('#clear').innerHTML=ic('x');$('#clear').onclick=()=>{input.value='';detect();input.focus()};
$('#paste').innerHTML=ic('paste');$('#paste').onclick=async()=>{try{input.value=await navigator.clipboard.readText();detect()}catch{toast('Press Ctrl+V or use Paste in the link field.')}input.focus()};
$('#ptiles').onclick=async e=>{
  const tile=e.target.closest('[data-s]');if(!tile)return;
  await registryReady;
  const row=registry.get(tile.dataset.s);if(!row)return;
  const details=$('#platform-detail');
  const title=document.createElement('strong');title.textContent=row.name;
  const info=document.createElement('p');info.textContent=row.limitations+' Latest check: '+(row.last_check_result || row.status)+'.';
  const route=document.createElement('p');route.textContent=row.engines.join(' → ');
  details.replaceChildren(title,info,route);
  button(details,'Paste a link',()=>{input.placeholder='Paste a '+row.name+' link';input.focus();input.scrollIntoView({block:'center'})});
  if(row.id==='tenor')officialLink(details,'https://giphy.com/','Find a GIF on GIPHY');
  details.scrollIntoView({block:'nearest'});
};
$('#image-sample').onclick=()=>{input.value='https://commons.wikimedia.org/wiki/File:Example.jpg';detect();inspect()};
$('#archive-sample').onclick=()=>{input.value='https://archive.org/details/animated-floating-spheres-on-water';detect();inspect()};
$('#sample').onclick=()=>{input.value=sample;detect();inspect()};
$('#mascot').src='/favicon.png';
detect();
try{const saved=JSON.parse(sessionStorage.getItem('job'));if(saved?.item&&saved?.choice){input.value=saved.url;detect();followJob(saved,generation,false)}}catch{}


for(const trigger of document.querySelectorAll('footer [data-dialog]')){
  trigger.addEventListener('click',()=>{
    const dialog=document.getElementById(trigger.dataset.dialog);
    if(!dialog||dialog.open)return;
    dialog.classList.remove('closing');
    dialog.showModal();
  });
}
for(const dialog of document.querySelectorAll('dialog')){
  let closeTimer=0,onCloseEnd=null;
  const finishClose=()=>{
    if(closeTimer){clearTimeout(closeTimer);closeTimer=0}
    if(onCloseEnd){dialog.removeEventListener('animationend',onCloseEnd);onCloseEnd=null}
    dialog.classList.remove('closing');
    if(dialog.open)dialog.close();
  };
  const requestClose=()=>{
    if(!dialog.open||dialog.classList.contains('closing'))return;
    if(motionQuery.matches){finishClose();return}
    dialog.classList.add('closing');
    onCloseEnd=e=>{if(e.target===dialog&&e.animationName==='dialogOut')finishClose()};
    dialog.addEventListener('animationend',onCloseEnd);
    closeTimer=setTimeout(finishClose,260);
  };
  dialog.addEventListener('cancel',e=>{e.preventDefault();requestClose()});
  dialog.addEventListener('click',e=>{
    if(e.target!==dialog)return;
    const rect=dialog.getBoundingClientRect();
    if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)requestClose();
  });
  dialog.querySelector('form[method="dialog"]')?.addEventListener('submit',e=>{e.preventDefault();requestClose()});
  dialog.addEventListener('close',()=>{
    if(closeTimer){clearTimeout(closeTimer);closeTimer=0}
    if(onCloseEnd){dialog.removeEventListener('animationend',onCloseEnd);onCloseEnd=null}
    dialog.classList.remove('closing');
  });
}
