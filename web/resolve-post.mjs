export async function resolvePost(res,body){
  const reply=(status,data)=>{res.writeHead(status,{'Content-Type':'application/json','Cache-Control':'private, no-store'});res.end(JSON.stringify(data));};
  try{
    const {action,url,task}=body||{};
    const endpoint=new URL('https://www.tikwm.com/api/');
    const options={redirect:'error',signal:AbortSignal.timeout(15000)};
    if(action==='result'){
      if(typeof task!=='string'||!/^[a-zA-Z0-9_-]{1,100}$/.test(task))return reply(400,{error:'Invalid task'});
      endpoint.pathname+='video/task/result';endpoint.searchParams.set('task_id',task);
    }else{
      if(!['photos','submit'].includes(action)||typeof url!=='string'||url.length>2048)return reply(400,{error:'Invalid request'});
      let post;try{post=new URL(url)}catch{return reply(400,{error:'Invalid post'})}
      if(post.protocol!=='https:'||post.username||post.password||post.port||!['www.tiktok.com','tiktok.com','m.tiktok.com','vt.tiktok.com','vm.tiktok.com'].includes(post.hostname))return reply(400,{error:'Invalid post'});
      post.search='';post.hash='';
      if(action==='submit'){
        endpoint.pathname+='video/task/submit';options.method='POST';options.body=new URLSearchParams({web:'1',url:post.href});
      }else endpoint.search=new URLSearchParams({url:post.href,hd:'1'});
    }
    const r=await fetch(endpoint,options);
    if(!r.ok)return reply(502,{error:'Source unavailable'});
    const {data,code}=await r.json();
    if(code!==0||!data)return reply(502,{error:'Source unavailable'});
    if(action==='photos')return reply(200,{id:data.id,title:data.title,images:data.images});
    if(action==='submit')return reply(200,{task_id:data.task_id});
    const d=data.detail;
    return reply(200,{status:data.status,detail:d&&{id:d.id,size:d.size,download_url:d.download_url}});
  }catch{return reply(502,{error:'Source unavailable'});}
}
