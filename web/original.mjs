import {Readable, Transform} from 'node:stream';
import {pipeline} from 'node:stream/promises';

export async function original(req,res,body){
  const fail=code=>{res.writeHead(code,{'Content-Type':'text/plain'});res.end('HD download unavailable. Refresh the link and try again.');};
  try{
    const {url,id}=body;
    if(typeof url!=='string'||url.length>2048||!/^\d{15,22}$/.test(id))return fail(400);
    const media=new URL(url);
    if(media.protocol!=='https:'||!/^v\d+\.tokcdn\.com$/.test(media.hostname)||media.port||media.username||media.password||
       !media.pathname.endsWith('/'+id+'_original.mp4'))return fail(400);
    const limit=64*1024*1024;
    const upstream=await fetch(media,{redirect:'error',signal:AbortSignal.timeout(120000),headers:{Range:'bytes=0-'+(limit-1),'Accept-Encoding':'identity'}});
    const size=Number(upstream.headers.get('content-length'));
    if(![200,206].includes(upstream.status)||size<=0||size>limit||!Number.isSafeInteger(size)||
       (upstream.status===206 && upstream.headers.get('content-range')!=='bytes 0-'+(size-1)+'/'+size)){
      await upstream.body?.cancel();return fail(502);
    }
    res.writeHead(200,{'Content-Disposition':'attachment; filename="YOINK-'+id+'-HD.mp4"','Content-Type':'video/mp4','Content-Length':size,'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'});
    let received=0;
    const bound=new Transform({transform(chunk,encoding,next){received+=chunk.length;next(received>size?Error('Size limit'):null,chunk);}});
    await pipeline(Readable.fromWeb(upstream.body),bound,res);
  }catch{if(res.headersSent)res.destroy();else fail(502);}
}
