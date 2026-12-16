import {timingSafeEqual,createHash} from 'node:crypto';

const digest=value=>createHash('sha256').update(value).digest();
export default async function gateway(req,res) {
  res.setHeader('Cache-Control','private, no-store');
  res.setHeader('X-Robots-Tag','noindex');
  res.setHeader('X-Content-Type-Options','nosniff');
  const pass=process.env.YOINK_PREVIEW_PASSWORD;
  const expected='Basic '+Buffer.from('yoink:'+pass).toString('base64');
  if(!pass || !timingSafeEqual(digest(req.headers.authorization||''),digest(expected))){
    res.setHeader('WWW-Authenticate','Basic realm="YOINK private preview"');
    return res.status(401).end('Private YOINK preview');
  }
  const path=new URL(req.url,'https://localhost').pathname;
  if(!/^\/(?:index\.html|app\.js|favicon\.png|api\/(?:metadata|health|jobs(?:\/[a-f0-9]{32}(?:\/file)?)?))?$/.test(path))
    return res.status(404).end();
  if(!['GET','POST','DELETE'].includes(req.method))return res.status(405).end();
  if(req.method!=='GET' && req.headers.origin!=='https://'+req.headers.host)return res.status(403).end();
  try {
    const origin=new URL(process.env.BACKEND_URL);
    if(origin.protocol!=='https:'||origin.pathname!=='/'||origin.username||origin.password||origin.search||origin.hash)throw Error();
    const dest=new URL(path,origin);
    const response=await fetch(dest,{
      method:req.method,redirect:'error',signal:AbortSignal.timeout(18000),
      headers:{Authorization:'Bearer '+process.env.YOINK_PORT_TOKEN,'X-Yoink-Key':process.env.YOINK_GATEWAY_KEY,Cookie:req.headers.cookie||'','Content-Type':'application/json'},
      body:req.method==='POST'?JSON.stringify(req.body):undefined
    });
    if(Number(response.headers.get('content-length'))>4_000_000){
      return res.status(413).end('This file exceeds the hosted preview limit. Create it using the SSH preview.');
    }
    for(const key of ['content-type','set-cookie','content-disposition']){
      const value=response.headers.get(key);if(value)res.setHeader(key,value);
    }
    res.status(response.status).send(Buffer.from(await response.arrayBuffer()));
  } catch {
    res.status(503).json({error:'The private backend may be waking. Try again shortly.'});
  }
}

