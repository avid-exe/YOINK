import {readFile} from 'node:fs/promises';
import {join} from 'node:path';

import {spotifyTrack} from '../web/spotify-track.mjs';
import {resolvePost} from '../web/resolve-post.mjs';
import {original} from '../web/original.mjs';

export default async function gateway(req,res) {
  res.setHeader('Cache-Control','private, no-store');
  res.setHeader('X-Frame-Options','DENY');
  res.setHeader('Referrer-Policy','same-origin');
  res.setHeader('X-Content-Type-Options','nosniff');
  const path='/'+(req.query.route || '');
  if(!/^\/(?:index\.html|interface\.js|background\.js|app\.js|results\.js|favicon\.png|platforms\.json|api\/(?:spotify-track|resolve-post|original|metadata|health|jobs(?:\/[a-f0-9]{32}(?:\/file)?)?))?$/.test(path))
    return res.status(404).end();
  if(!['GET','POST','DELETE'].includes(req.method))return res.status(405).end();
  if(req.method!=='GET' && req.headers.origin!=='https://'+req.headers.host)return res.status(403).end();
  if(path==='/api/spotify-track')return req.method==='POST'?spotifyTrack(res,req.body):res.status(405).end();
  if(path==='/api/resolve-post')return req.method==='POST'?resolvePost(res,req.body):res.status(405).end();
  if(path==='/api/original')return req.method==='POST'?original(req,res,req.body):res.status(405).end();
  try {
    const assets={'/interface.js':['interface.js','application/javascript'],'/background.js':['background.js','application/javascript'],'/':['index.html','text/html; charset=utf-8'],'/index.html':['index.html','text/html; charset=utf-8'],'/app.js':['app.js','application/javascript'],'/results.js':['results.js','application/javascript'],'/favicon.png':['favicon.png','image/png'],'/platforms.json':['platforms.json','application/json']};
    if(Object.hasOwn(assets,path) && req.method==='GET'){
      const [file,type]=assets[path];
      res.setHeader('Content-Type',type);
      return res.status(200).send(await readFile(join(process.cwd(),'web',file)));
    }
    const origin=new URL(process.env.BACKEND_URL);
    if(origin.protocol!=='https:'||origin.pathname!=='/'||origin.username||origin.password||origin.search||origin.hash)throw Error();
    const dest=new URL(path,origin);
    const response=await fetch(dest,{
      method:req.method,redirect:'error',signal:AbortSignal.timeout(18000),
      headers:{Authorization:'Bearer '+process.env.YOINK_PORT_TOKEN,'X-Yoink-Key':process.env.YOINK_GATEWAY_KEY,Cookie:req.headers.cookie||'',...(req.headers.range && path.endsWith('/file')?{Range:req.headers.range}:{}),'Content-Type':'application/json'},
      body:req.method==='POST'?JSON.stringify(req.body):undefined
    });
    if(Number(response.headers.get('content-length'))>4_000_000){
      return res.status(413).end('This file exceeds the 4 MB hosted download limit. Choose a shorter clip or a smaller format.');
    }
    for(const key of ['content-type','set-cookie','content-disposition','content-range','accept-ranges']){
      const value=response.headers.get(key);if(value)res.setHeader(key,value);
    }
    res.status(response.status).send(Buffer.from(await response.arrayBuffer()));
  } catch {
    res.status(503).json({error:'The private backend may be waking. Try again shortly.'});
  }
}

