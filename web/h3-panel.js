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
  const names={queued:'Queued',running:'Generating',completed:'Generation Complete',failed:'Generation Failed',interrupted:'Task Interrupted'};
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
    if(!r.ok)throw Error(data.error||'Could not retrieve video task status.');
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
  $('writePrompt').textContent=artifact?'Rewrite Prompt':'Generate Prompt';
  $('writePrompt').disabled=!updated||!ready||busy()||waitingGraph;
  $('savePrompt').disabled=!updated||!current||!edited()||busy()||waitingGraph;
  $('promptState').textContent=!updated?'Restart the service after updating the node.':busy()?'Wait for the current task to finish.':p.prompt_state?.error||(!artifact?'Choose an approved previs, then generate a prompt.':edited()?'Prompt edits are unsaved; submission saves them first.':artifact.origin==='manual'?'Current prompt edits saved.':'Prompt generated. You can edit it directly.');
  $('promptState').classList.toggle('warning',!!p.prompt_state?.error);
  $('submitH3').disabled=!updated||!ready||!current||!hostReady||busy()||waitingGraph||active(latest());
  $('submitHint').textContent=!hostReady?'Submit from the ComfyUI node or its Open Full Workspace window.':active(latest())?'A task has been submitted. You can generate again when it finishes.':'Uses the connected H3 branch; saves prompt edits before submission.';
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
  const id='pd-'+Date.now().toString(36)+'-'+(++requestSerial);const timer=setTimeout(()=>{graphRequest=undefined;reject(Error('Could not read the native workflow. Reopen the workspace from its node.'));},15000);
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
