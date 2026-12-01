const keys=['subject_definitions','summary','retention_analysis','detailed_description','overall_soundscape','non_diegetic_music'];
const $=id=>document.getElementById(id);
const active=job=>job&&['queued','running'].includes(job.status);

export function createH3Panel({getProject,busy,action,readiness,status}) {
 let shownPrompt,hostReady=false,waitingGraph=false,graphRequest,pollingJob,shownJob,requestSerial=0;
 const host=parent!==window?parent:window.opener;
 const nodeHint=new URLSearchParams(location.search).get('node_id');
 const sections=()=>Object.fromEntries(keys.map(k=>[k,$('prompt_'+k).value]));
 const edited=()=>{const p=getProject()?.h3_prompt;return !!p&&keys.some(k=>$('prompt_'+k).value!==p.sections[k]);};
 function latest(){return getProject()?.h3_jobs?.at(-1);}
 function renderResult(){
  const job=latest(),panel=$('generationVideos');
  const names={queued:'已排队',running:'正在生成',completed:'生成完成',failed:'生成失败',interrupted:'任务已中断'};
  $('generationState').textContent=job?(names[job.status]||job.status)+(job.error?' · '+job.error:''):'';
  $('generationState').classList.toggle('warning',!!job?.error);
  const signature=JSON.stringify([job?.id,job?.status,job?.outputs]);
  if(signature!==shownJob){shownJob=signature;panel.replaceChildren();for(const file of job?.outputs||[]){const video=document.createElement('video');video.controls=true;video.preload='metadata';video.src='/view?'+new URLSearchParams(file);panel.append(video);}}
  if(active(job)&&pollingJob!==job.id)watch(job.id);
 }
 async function watch(id){
  pollingJob=id;
  try{
   while(pollingJob===id){
    const projectId=getProject().id,r=await fetch('/previs-director/projects/'+projectId+'/generation/'+id);const data=await r.json();
    if(!r.ok)throw Error(data.error||'无法获取视频任务状态。');
    const p=getProject();if(p.id!==projectId)break;
    const index=p.h3_jobs.findIndex(j=>j.id===id);if(index>=0)p.h3_jobs[index]=data;
    renderResult();readiness();if(!active(data))break;
    await new Promise(resolve=>setTimeout(resolve,1500));
   }
  }catch(e){$('generationState').textContent=e.message;$('generationState').classList.add('warning');}
  finally{if(pollingJob===id)pollingJob=undefined;}
 }
 function render(ready){
  const p=getProject();if(!p)return;
  const updated=!!p.features?.inline_h3,artifact=p.h3_prompt,current=!!p.prompt_state?.current;
  if(artifact?.id!==shownPrompt){shownPrompt=artifact?.id;for(const key of keys)$('prompt_'+key).value=artifact?.sections[key]||'';}
  $('promptFields').hidden=!artifact;
  for(const key of keys)$('prompt_'+key).disabled=!updated||!current||busy()||waitingGraph;
  $('writePrompt').textContent=artifact?'重写提示词':'生成提示词';
  $('writePrompt').disabled=!updated||!ready||busy()||waitingGraph;
  $('savePrompt').disabled=!updated||!current||!edited()||busy()||waitingGraph;
  $('promptState').textContent=!updated?'请使用已加载新版节点的服务。':busy()?'等待当前任务完成。':p.prompt_state?.error||(!artifact?'选用满意的预演后，生成提示词。':edited()?'提示词有未保存修改；提交时会先保存。':artifact.origin==='manual'?'已保存当前提示词修改。':'提示词已生成，可直接编辑。');
  $('promptState').classList.toggle('warning',!!p.prompt_state?.error);
  $('submitH3').disabled=!updated||!ready||!current||!hostReady||busy()||waitingGraph||active(latest());
  $('submitHint').textContent=!hostReady?'从 ComfyUI 节点内或其「打开完整工作区」窗口提交。':active(latest())?'已提交任务，完成后可再次生成。':'使用已连接的 H3 分支；提交前保存提示词修改。';
  renderResult();
  if(host&&!hostReady)host.postMessage({type:'pd-context',project_id:p.id,node_id:nodeHint},location.origin);
 }
 window.addEventListener('message',e=>{
  if(e.origin!==location.origin||e.source!==host)return;
  if(e.data?.type==='pd-host'&&e.data.project_id===getProject()?.id){hostReady=true;readiness();}
  if(e.data?.type==='pd-graph'&&graphRequest&&e.data.request_id===graphRequest.id){
   const request=graphRequest;graphRequest=undefined;clearTimeout(request.timer);
   if(e.data.error)request.reject(Error(e.data.error));else request.resolve({prompt:e.data.prompt,node_id:e.data.node_id});
  }
 });
 function getGraph(){return new Promise((resolve,reject)=>{
  const id='pd-'+Date.now().toString(36)+'-'+(++requestSerial);const timer=setTimeout(()=>{graphRequest=undefined;reject(Error('无法取得原生工作流，请从节点重新打开工作区。'));},15000);
  graphRequest={id,resolve,reject,timer};host.postMessage({type:'pd-graph-request',request_id:id,project_id:getProject().id,node_id:nodeHint},location.origin);
 });}
 $('writePrompt').onclick=()=>action('write_prompt');
 $('savePrompt').onclick=()=>action('prompt',{sections:sections()});
 $('submitH3').onclick=async()=>{
  try{
   if(edited()&&!await action('prompt',{sections:sections()}))return;
   waitingGraph=true;readiness();const graph=await getGraph();waitingGraph=false;
   await action('submit_h3',graph);
  }catch(e){status(e.message,true);}finally{waitingGraph=false;readiness();}
 };
 for(const key of keys)$('prompt_'+key).addEventListener('input',readiness);
 return {render};
}
