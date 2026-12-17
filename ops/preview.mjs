import {spotifyTrack} from '../web/spotify-track.mjs';
import {resolvePost} from '../web/resolve-post.mjs';
import {original} from '../web/original.mjs';
import http from 'node:http';
import {readFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';

const port=5173;
const tunnelPort=5174;
const login=process.argv[2];
if (!/^ibssh_[a-z0-9]+@ssh\.instabox\.sh$/.test(login||'')) {
  throw Error('Pass the temporary InstaBox SSH login as the only argument.');
}
let tunnel;
function connect() {
  if(tunnel)return;
  tunnel=spawn('ssh',['-o','BatchMode=yes','-o','ConnectTimeout=8','-o','ExitOnForwardFailure=yes','-N','-L','127.0.0.1:'+tunnelPort+':127.0.0.1:5100','-p','2222',login],{windowsHide:true,stdio:'ignore'});
  tunnel.on('exit',()=>{tunnel=undefined});
  tunnel.on('error',()=>{tunnel=undefined});
}
const assets=new Map([['/interface.js',['interface.js','application/javascript']],['/background.js',['background.js','application/javascript']],['/',['index.html','text/html; charset=utf-8']],['/index.html',['index.html','text/html; charset=utf-8']],['/app.js',['app.js','application/javascript']],['/results.js',['results.js','application/javascript']],['/favicon.png',['favicon.png','image/png']],['/platforms.json',['platforms.json','application/json']]]);
const server=http.createServer(async(req,res)=>{
  const host=req.headers.host;
  if(!['localhost:'+port,'127.0.0.1:'+port].includes(host) || (req.method!=='GET' && req.headers.origin && req.headers.origin!=='http://'+host)){
    res.writeHead(403).end();return;
  }
  res.setHeader('Cache-Control','no-store');
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('X-Frame-Options','DENY');
  const path=req.url.split('?')[0];
  if(assets.has(path) && req.method==='GET'){
    const [file,type]=assets.get(path);
    try{const body=await readFile(fileURLToPath(new URL('../web/'+file,import.meta.url)));res.writeHead(200,{'Content-Type':type}).end(body)}
    catch{res.writeHead(500).end()}
    return;
  }
  if(['/api/original','/api/resolve-post','/api/spotify-track'].includes(path) && req.method==='POST' && req.headers.origin==='http://'+host){
    let body='';
    for await(const chunk of req){body+=chunk;if(body.length>4096){res.writeHead(413).end();return}}
    if(path==='/api/spotify-track'){
      try{return spotifyTrack(res,req.headers['content-type']?.startsWith('application/json')?JSON.parse(body):Object.fromEntries(new URLSearchParams(body)))}catch{res.writeHead(400).end();return}
    }
    if(path==='/api/resolve-post'){
      try{return resolvePost(res,JSON.parse(body))}catch{res.writeHead(400).end();return}
    }
    return original(req,res,Object.fromEntries(new URLSearchParams(body)));
  }
  if(!/^\/api\/(health|metadata|jobs(?:\/[a-f0-9]{32}(?:\/file)?)?)$/.test(path) || !['GET','POST','DELETE'].includes(req.method)){
    res.writeHead(404).end();return;
  }
  connect();
  const upstream=http.request({hostname:'127.0.0.1',port:tunnelPort,path,method:req.method,headers:{
    host:'127.0.0.1:5100',cookie:req.headers.cookie||'',...(req.headers.range?{range:req.headers.range}:{}),'content-type':'application/json','content-length':req.headers['content-length']||0
  }},response=>{
    res.writeHead(response.statusCode,response.headers);
    response.pipe(res);
  });
  upstream.setTimeout(25000,()=>upstream.destroy());
  upstream.on('error',()=>{
    if(res.headersSent){res.destroy();return}
    res.writeHead(503,{'Content-Type':'application/json'}).end(JSON.stringify({error:'InstaBox is connecting or unavailable. Try again shortly.'}));
  });
  req.pipe(upstream);
});
process.on('exit',()=>tunnel?.kill());
process.on('SIGINT',()=>process.exit(0));
process.on('SIGTERM',()=>process.exit(0));
connect();
server.listen(port,'127.0.0.1',()=>console.log('YOINK local preview listening on http://127.0.0.1:5173'));

