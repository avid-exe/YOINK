// Mirror Vercel production deployment results into GitHub Deployments.
// Vercel remains the deployer; this script only records its commit status.
const token=process.env.GITHUB_TOKEN;
const repo=process.env.GITHUB_REPOSITORY;
const sha=process.env.GITHUB_SHA;
const ref=process.env.GITHUB_REF_NAME||'main';
const productionUrl=process.env.YOINK_PRODUCTION_URL||'https://yoink-topaz.vercel.app/';
const waitMs=Number(process.env.DEPLOY_WAIT_MS||20*60*1000);
const pollMs=Number(process.env.DEPLOY_POLL_MS||15000);
const marker='yoink-vercel-production-sync';
const environment='Production';

if(!token||!repo||!sha)throw Error('GITHUB_TOKEN, GITHUB_REPOSITORY and GITHUB_SHA are required.');

const api=(process.env.GITHUB_API_URL||'https://api.github.com')+'/repos/'+repo;
const headers={
  Authorization:'Bearer '+token,
  Accept:'application/vnd.github+json',
  'X-GitHub-Api-Version':'2022-11-28',
  'Content-Type':'application/json',
  'User-Agent':'yoink-deployment-sync',
};
async function request(path,options={}){
  const response=await fetch(api+path,{...options,headers:{...headers,...options.headers}});
  if(!response.ok){
    const body=await response.text();
    throw Error((options.method||'GET')+' '+path+' returned '+response.status+': '+body.slice(0,300));
  }
  return response.status===204?null:response.json();
}
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const logUrl=url=>/^https:\/\//.test(url||'')?url:productionUrl;

const existing=await request('/deployments?sha='+encodeURIComponent(sha)+'&environment='+encodeURIComponent(environment)+'&per_page=20');
const prior=existing.find(deployment=>deployment.payload?.managed_by===marker);
if(!prior&&existing.length){
  console.log('Deployment '+existing[0].id+' already exists for '+sha+' in '+environment+'; skipping duplicate.');
  process.exit(0);
}
let deployment=prior;
if(!deployment){
  deployment=await request('/deployments',{
    method:'POST',
    body:JSON.stringify({
      ref,sha,environment,
      description:'Vercel production deployment',
      auto_merge:false,
      required_contexts:[],
      production_environment:true,
      payload:{managed_by:marker,url:productionUrl,source:'vercel'},
    }),
  });
  console.log('Created deployment '+deployment.id+' for '+sha+' on '+ref+'.');
}else console.log('Reusing deployment '+deployment.id+' for '+sha+'.');

async function status(state,description,extra={}){
  return request('/deployments/'+deployment.id+'/statuses',{
    method:'POST',
    body:JSON.stringify({
      state,
      description:description.slice(0,140),
      environment_url:productionUrl,
      ...extra,
    }),
  });
}
await status('pending','Waiting for Vercel production deployment');

const deadline=Date.now()+waitMs;
let inProgress=false,outcome;
while(Date.now()<deadline){
  let combined;
  try{
    combined=await request('/commits/'+encodeURIComponent(sha)+'/status');
  }catch(error){
    console.warn(error.message);
    await sleep(pollMs);
    continue;
  }
  const vercel=combined.statuses.find(entry=>entry.context==='Vercel');
  if(vercel){
    const dashboard=logUrl(vercel.target_url);
    if(vercel.state==='success'){
      outcome={state:'success',description:'Vercel production deployment is live',log_url:dashboard};
      break;
    }
    if(vercel.state==='failure'||vercel.state==='error'){
      outcome={state:'failure',description:'Vercel production deployment failed',log_url:dashboard};
      break;
    }
    if(vercel.state==='pending'&&!inProgress){
      inProgress=true;
      await status('in_progress','Vercel production deployment in progress',{log_url:dashboard});
    }
  }
  await sleep(pollMs);
}
if(!outcome)outcome={state:'failure',description:'Timed out waiting for Vercel production deployment',log_url:productionUrl};
await status(outcome.state,outcome.description,{log_url:outcome.log_url});
console.log('Deployment '+deployment.id+' marked '+outcome.state+': '+outcome.description);
if(outcome.state!=='success')process.exitCode=1;
