const sample = 'https://yoink.example/media/sticky-blob';
const S = {st:'idle', p:null};
const result = $('#res');
const input = $('#url');
let generation = 0;
const registry=new Map();
const registryReady=fetch('/platforms.json').then(r=>r.json()).then(rows=>{
  for(const row of rows){
    registry.set(row.id,row);
    const brand=PL.find(p=>p.id===row.id);
    if(brand)brand.h=row.hosts;
  }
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
  generation++;$('#media-settings').hidden=true;
  let host='';
  try { host=new URL(input.value).hostname.toLowerCase(); } catch {}
  S.p=PL.find(p=>p.h.some(h=>host===h || host.endsWith('.'+h))) || (input.value===sample?{id:'sample',n:'YOINK library',c:'#5271ff'}:null);
  $('#permission-row').hidden=!S.p?.t || S.p.h?.some(h=>h==='archive.org'||h.includes('wikimedia.org'));
  $('#permission').checked=false;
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
async function inspect() {
  await registryReady;
  const seq=++generation, url=input.value.trim();
  if(!url){input.focus();return}
  $('#media-settings').hidden=true;
  renderLoading();
  try {
    const permission=$('#permission').checked;
    if(!$('#permission-row').hidden && !permission){status('Confirm permission below the link field to continue.');$('#permission').focus();return}
    let item;
    do {
      item=await api('metadata','POST',{url,permission});
      if(seq!==generation)return;
      if(item.pending)await pause(1600);
    } while(item.pending && seq===generation);
    if(item.kind==='link'){
      const panel=status('Listen on '+item.title);
      const link=document.createElement('a');link.className='btn pri';link.href=item.official_url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Open '+item.title;panel.append(link);return;
    }
    if(seq!==generation)return;
    showReady(url,item,permission,seq);
  } catch(err){
    if(seq!==generation)return;
    const panel=status(err.message);
    button(panel,'Retry',inspect);
    if(S.p && S.p.h)officialLink(panel,url,'Open on '+S.p.n);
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

