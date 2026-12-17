import {Readable,Transform} from 'node:stream';
import {pipeline} from 'node:stream/promises';

const catalogUrl='https://incompetech.com/music/royalty-free/pieces.json';
const key=value=>String(value||'').normalize('NFKC').trim().toLowerCase();
const options=()=>({signal:AbortSignal.timeout(6500),redirect:'error'});
let catalog,expires=0;

async function publisherTrack(track){
  if(track.artists.length!==1 || track.artists[0].uri!=='spotify:artist:4fSMtiyC6lF5BUO1tUMWMs')return;
  if(!catalog||Date.now()>expires){
    const response=await fetch(catalogUrl,options());
    if(!response.ok)return;
    catalog=await response.json();expires=Date.now()+3600000;
  }
  const matches=catalog.filter(song=>{
    const duration=String(song.length).split(':').reduce((n,x)=>n*60+Number(x),0);
    return key(song.title)===key(track.title)&&Math.abs(duration-track.duration/1000)<=2;
  });
  if(matches.length!==1)return;
  const {filename,isrc}=matches[0];
  if(!/^[^/\\?#]+\.mp3$/i.test(filename)||!/^[A-Z0-9]{12}$/.test(isrc))return;
  return {source:'Incompetech',credit:'Kevin MacLeod',page:'https://incompetech.com/music/royalty-free/index.html?isrc='+isrc,
    audio:'https://incompetech.com/music/royalty-free/mp3-royaltyfree/'+encodeURIComponent(filename)};
}

async function audiusTrack(track){
  const search=new URL('https://api.audius.co/v1/tracks/search');
  search.search=new URLSearchParams({query:track.title+' '+track.artists[0].name,limit:'15',app_name:'YOINK'});
  const response=await fetch(search,options());
  if(!response.ok)return;
  const {data}=await response.json();
  const matches=data.filter(t=>t.is_downloadable===true && t.user?.is_verified && !t.download_conditions &&
    !t.is_download_gated && !t.is_stream_gated && key(t.title)===key(track.title) &&
    track.artists.length===1 && key(t.user.name)===key(track.artists[0].name) &&
    Math.abs(t.duration-track.duration/1000)<=2 && /^[a-zA-Z0-9]+$/.test(t.id));
  if(matches.length!==1)return;
  const t=matches[0];
  const download='https://api.audius.co/v1/tracks/'+t.id+'/download?app_name=YOINK';
  const check=await fetch(download,{...options(),redirect:'follow',headers:{Range:'bytes=0-31'}});
  const available=check.ok && check.headers.get('content-type')?.startsWith('audio/');
  await check.body?.cancel();
  if(!available)return;
  return {source:'Audius',credit:t.user.name,page:'https://audius.co/'+String(t.permalink).replace(/^\/+/,''),download};
}

export async function spotifyTrack(res,body){
  const json=(status,data)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'private, no-store'});res.end(JSON.stringify(data));};
  const {id,action}=body||{};
  if(typeof id!=='string'||!/^[A-Za-z0-9]{22}$/.test(id)||!['lookup','file'].includes(action))return json(400,{error:'Invalid track'});
  try{
    const r=await fetch('https://open.spotify.com/embed/track/'+id,options());
    if(!r.ok)return json(502,{error:'Spotify metadata unavailable'});
    const raw=(await r.text()).match(/<script\b[^>]*\bid="__NEXT_DATA__"[^>]*>([\s\S]*?)<\/script>/);
    const t=raw && JSON.parse(raw[1]).props.pageProps.state.data.entity;
    if(t?.id!==id||!t.title||!t.artists?.length)return json(422,{error:'Track unavailable'});
    const match=await publisherTrack(t).catch(()=>null)||await audiusTrack(t).catch(()=>null);
    if(action==='lookup'){
      const {source,credit,page,download}=match||{};
      return json(200,{title:t.title,artist:t.artists.map(a=>a.name).join(', '),source,credit,page,download});
    }
    if(!match?.audio)return json(404,{error:'No publisher MP3 available'});
    const audio=await fetch(match.audio,{redirect:'error',signal:AbortSignal.timeout(60000)});
    const size=Number(audio.headers.get('content-length'));
    if(!audio.ok||!Number.isSafeInteger(size)||size<=0||size>64*1024*1024||!['audio/mpeg','audio/mp3','application/octet-stream'].includes(audio.headers.get('content-type')?.split(';')[0])){
      await audio.body?.cancel();return json(502,{error:'Audio unavailable'});
    }
    res.writeHead(200,{'Content-Disposition':'attachment; filename="YOINK-'+id+'.mp3"','Content-Length':size,'Content-Type':'audio/mpeg','Cache-Control':'private, no-store'});
    let received=0;
    const bound=new Transform({transform(bytes,enc,next){
      received+=bytes.length;next(received>size?Error('Invalid file size'):null,bytes);
    }});
    await pipeline(Readable.fromWeb(audio.body),bound,res);
  }catch{if(res.headersSent)res.destroy();else json(502,{error:'Music source unavailable'});}
}
