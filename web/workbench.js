import {createH3Panel} from './h3-panel.js';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const mediaURL = file => '/view?' + new URLSearchParams(file);
const inputURL = name => mediaURL({filename:name.split('/').at(-1),subfolder:name.includes('/')?name.split('/').slice(0,-1).join('/'):'',type:'input'});
const kinds = {person:'Person',prop:'Prop',scene:'Scene'};
let project, focusAsset, previewVersion, viewTakeId, lastRough, lastDuration;
let working = false, uploading = false, polling = false;
const drafts = new Map();
const selected = a => a.versions.find(v => v.id === a.selected_version);
const focused = () => project?.assets.find(a => a.id === focusAsset);
const busy = () => working || uploading || project?.job?.status === 'running';
const descriptionOf = p => p.description ?? [p.rough,...(p.refinements||[])].filter(Boolean).join('\n\n');
const dirty = () => !!project && ($('rough').value !== descriptionOf(project) || Number($('duration').value) !== Number(project.duration));
const current = () => project?.takes.find(t => t.id === project.selected_take);
function assetsReady() {
 const assets = project?.assets.filter(a => a.enabled) || [];
 return assets.length > 0 && assets.every(a => a.approved_version && a.approved_version === a.selected_version);
}
function status(text, error=false) { $('status').textContent=text; $('status').classList.toggle('error',error); }
async function request(path, body) {
 const r=await fetch('/previs-director/projects'+path, body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
 const data=await r.json(); if(!r.ok) throw Error(data.error||r.statusText); return data;
}
function sendPreview(id, asset={parts:[]}, camera, take_id) { $(id).contentWindow.postMessage({type:'pd-preview',asset,camera,take_id},location.origin); }
function stage(name) {
 for(const key of ['assets','previs']) {
  $('stage'+key[0].toUpperCase()+key.slice(1)).hidden=key!==name;
  const button=document.querySelector('[data-step="'+key+'"]');
  if(key===name)button.setAttribute('aria-current','step');else button.removeAttribute('aria-current');
 }
 readiness();
}
function rememberDraft() {
 if(focusAsset&&$('initialModelHint'))drafts.set(focusAsset+':initial',{hint:$('initialModelHint').value});
 const a=focused(); if(!a||!previewVersion||!$('description')) return;
 drafts.set(a.id+':'+previewVersion,{hint:$('modelHint')?.value||'',description:$('description').value,open:$('assetAdvanced').open});
}
function preview() {
 const a=focused(), target=$('versionControls');
 $('faceSection').hidden=!a||a.type!=='person'||!project.features?.face_references;
 $('referenceImage').hidden=!a;
 if(!a) { sendPreview('viewer'); $('previewTitle').textContent='Blockout Preview'; target.innerHTML='<p class="empty">Upload an image to create an asset.</p>';return; }
 $('referenceThumb').src=inputURL(a.image); $('previewTitle').textContent=a.label+' · Blockout';
 $('referenceCaption').textContent=a.type==='person'?(a.face_image?'Wardrobe & Hair · Click to enlarge':'Combined character sheet · face views above, full body below'):'Original reference · Click to enlarge';
 $('faceImage').hidden=$('removeFace').hidden=!a.face_image;
 if(a.face_image)$('faceThumb').src=inputURL(a.face_image);
 const v=a.versions.find(v=>v.id===previewVersion)||selected(a)||a.versions.at(-1);
 if(!v) {
  sendPreview('viewer'); previewVersion=null;
  target.innerHTML=`<p class="hint">${a.type==='person'?'Use one combined sheet: face views above, full-body views below. Default proxy: box body, sphere head, eyes/nose for facing; optional directions can change proportions.':'One image analysis produces both a description and a blockout.'}</p><label>Modeling Directions (Optional)<input id="initialModelHint" value="${esc(drafts.get(a.id+':initial')?.hint||'')}" placeholder="${a.type==='person'?'For example: 2.4 m tall, wider body, larger head':'Keep the main shapes, supports and spatial relationships'}"></label><button id="analyseModel" class="primary">Analyze Image: Description & Blockout</button>`;
  $('analyseModel').onclick=()=>action('analyse',{asset_id:a.id,hint:$('initialModelHint')?.value||''});return;
 }
 previewVersion=v.id; sendPreview('viewer',v.model);
 const number=a.versions.indexOf(v)+1, approved=a.versions.findIndex(x=>x.id===a.approved_version), draft=drafts.get(a.id+':'+v.id)||{};
 const timing=v.timing?((v.timing.total_ms||v.timing.llm_ms||0)/1000).toFixed(1)+' s':'';
 target.innerHTML=`<div class="versionActions"><select id="versions" aria-label="Blockout Version">${a.versions.map((x,i)=>`<option value="${x.id}" ${x.id===v.id?'selected':''}>Version ${i+1}${x.id===a.approved_version?' · In use':''}${x.id===v.id?' · Viewing':''}</option>`).join('')}</select><button id="choose" class="primary">${v.id===a.approved_version?'This Version Is in Use':'Use This Version'}</button></div>
 <p class="versionState">Viewing v${number} · In use: ${approved<0?'Not approved':'v'+(approved+1)}${timing?' · Generated in '+timing:''}</p>
 <div class="row"><input id="modelHint" placeholder="${a.type==='person'?'For example: keep the height and enlarge the head':'For example: make the door taller'}" aria-label="Blockout Revision Directions" value="${esc(draft.hint||'')}"><button id="retryModel">Revise Blockout</button></div><p class="hint">${a.type==='person'?'The default box person supports proportion changes; identity, role color and forward direction stay bound. ':'Retry reuses the image analysis for this version. '}A new version is created. Inspect it before selecting it.</p>
 <details id="assetAdvanced" ${draft.open?'open':''}><summary>Description & Image Reanalysis</summary><label>Asset Description<textarea id="description" rows="3">${esc(draft.description??v.description)}</textarea></label><div class="row"><button id="saveDescription">Save Description as New Version and Use</button><button id="analyseModel">Analyze Image Again</button></div></details>`;
 $('versions').onchange=e=>{rememberDraft();previewVersion=e.target.value;preview();readiness();};
 $('choose').onclick=()=>action('select',{asset_id:a.id,version_id:v.id});
 if($('retryModel'))$('retryModel').onclick=()=>action('retry',{asset_id:a.id,version_id:v.id,hint:$('modelHint').value});
 $('saveDescription').onclick=()=>action('description',{asset_id:a.id,version_id:v.id,description:$('description').value});
 $('analyseModel').onclick=()=>action('analyse',{asset_id:a.id,hint:$('modelHint')?.value||''});
}
function showTake(id) {
 viewTakeId=id;const t=project.takes.find(t=>t.id===id);
 sendPreview('previsViewer',t?.asset||{parts:[]},t?.camera,t?.id);
 $('report').textContent=t?JSON.stringify({intent:t.intent,validation:t.report},null,2):'';
 const i=project.takes.indexOf(t)+1;
 $('takeState').textContent=!t?'No previs yet. Describe the shot on the left, then generate it.':t.id===project.selected_take?`Viewing take ${i} · The same version is in use${project.take_current?'':' · Inputs changed; generate again'}`:`Viewing historical take ${i}. Not in use. Selecting it restores its description, duration and asset versions.`;
 readiness();
}
function readiness() {
 if(!project)return;
 const updated=!!project.features?.single_description;
 const active=project.assets.filter(a=>a.enabled), count=active.filter(a=>a.approved_version===a.selected_version&&a.approved_version).length;
 const ready=assetsReady(), t=current(), readyVideo=!!t&&project.take_current&&!dirty()&&!busy();
 $('assetsSummary').textContent=count+' / '+active.length+' active assets approved';
 $('previsSummary').textContent=project.takes.length+' previs takes'+(t?' · Selected '+(project.takes.indexOf(t)+1):'');
 $('assetReadiness').textContent=ready?'Assets approved. You can describe the shot.':'Choose a version for each enabled asset. A scene or prop can be used without people.';
 $('assetCount').textContent=project.assets.length+' items';
 $('draftState').textContent=dirty()?'Unsaved changes. Generate Previs saves them; the current video still uses the previous inputs.':'Each run reads the full current description. Edit the text and generate again.';
 $('draftState').classList.toggle('warning',dirty());

 $('previsReadiness').textContent=readyVideo?'The current previs is ready for output.':'Confirm the inputs and generate a current previs before output.';
 $('outputState').textContent=readyVideo?'Previs ready. You can generate a prompt.':busy()?'A task is running. Wait for it to finish.':dirty()?'Shot edits are unsaved; downstream nodes still read the saved version. Generate a new previs first.':'No selected previs matches the current inputs. Generate a current take first.';
 $('outputState').classList.toggle('warning',!readyVideo);
 $('outputTake').textContent=t?`Take ${project.takes.indexOf(t)+1} · ${t.layout.duration} s · 24 fps`:'No previs selected';
 const refs=[];
 for(const a of active){refs.push({name:a.label,purpose:a.type==='person'&&a.face_image?'Wardrobe & Hair':kinds[a.type]+' Appearance'});if(a.type==='person'&&a.face_image)refs.push({name:a.label,purpose:'Facial Identity · Same Person'});}
 $('pictureList').innerHTML=refs.map((r,i)=>`<li>Picture ${i+1} · ${esc(r.name)}<small>${r.purpose}</small></li>`).join('');
 $('pictureLimit').textContent=refs.length>9?'More than nine H3 Picture references. Disable assets or remove separate face references.':refs.length+' / 9 Picture references. Adding a face reference changes subsequent Picture numbers; check the connections.';
 $('pictureLimit').classList.toggle('warning',refs.length>9);
 if(readyVideo&&refs.length>9){$('outputState').textContent='Video ready to download. H3 has more than nine Picture references; reduce them first.';$('outputState').classList.add('warning');}
 if(readyVideo&&(t.shots?.beats?.length||0)<2){$('outputState').textContent='Video ready to download or connect as a guide. This imported take has no shot beats. Generate a new take before using H3 Prompt & References.';$('outputState').classList.add('warning');}
 $('download').hidden=!readyVideo;
 if(readyVideo){$('download').href=mediaURL(t.file);$('download').download=t.file.filename;}else $('download').removeAttribute('href');
 for(const id of ['saveConfig','upload','faceUpload','removeFace','generate','chooseTake','choose','retryModel','analyseModel','saveDescription','rough','duration','shared_gpu','unload_url'])if($(id))$(id).disabled=busy()||!updated;
 document.querySelectorAll('.enable').forEach(el=>el.disabled=busy());
 for(const id of ['base_url','text_model','vision_model','api_key_env','assetType','assetName'])$(id).disabled=busy();
 $('toPrevis').disabled=!ready; $('toPrompt').disabled=!readyVideo;
 h3Panel.render(readyVideo&&refs.length<=9&&(t.shots?.beats?.length||0)>=2);
 $('generate').disabled=busy()||!updated||!ready||!$('rough').value.trim()||!$('duration').checkValidity();

 $('previsViewer').contentWindow.postMessage({type:'pd-camera-enabled',enabled:!!project.features?.manual_camera&&readyVideo&&viewTakeId===project.selected_take},location.origin);
 $('chooseTake').disabled=busy()||!viewTakeId||(viewTakeId===project.selected_take&&project.take_current&&!dirty());
 if($('choose'))$('choose').disabled=busy()||previewVersion===focused()?.approved_version;
}
function render(showStatus=true) {
 if(!project)return;
 $('projectName').textContent=project.name;
 for(const k of ['base_url','text_model','vision_model','api_key_env','unload_url'])if(document.activeElement!==$(k))$(k).value=project.config[k]||'';
 $('shared_gpu').checked=!!project.config.shared_gpu;showMemorySettings();
 if(lastRough===undefined||$('rough').value===lastRough)$('rough').value=descriptionOf(project);
 if(lastDuration===undefined||Number($('duration').value)===Number(lastDuration))$('duration').value=project.duration||10;
 lastRough=descriptionOf(project);lastDuration=project.duration;
 $('assetList').innerHTML=project.assets.length?project.assets.map(a=>`<article class="card ${a.id===focusAsset?'active':''}" data-id="${a.id}"><img src="${esc(inputURL(a.image))}" alt="${esc(a.label)}"><label><input class="enable" type="checkbox" ${a.enabled?'checked':''}>${esc(a.label)}</label><small>${kinds[a.type]} · ${a.approved_version?'Approved':'Needs approval'}</small><button class="inspect">${a.id===focusAsset?'Viewing':'Inspect Asset'}</button></article>`).join(''):'<p class="empty">Upload person, scene or prop images to create assets for this shot.</p>';
 $('assetList').querySelectorAll('.card').forEach(card=>{card.querySelector('.inspect').onclick=()=>{rememberDraft();focusAsset=card.dataset.id;previewVersion=null;render();};card.querySelector('.enable').onchange=e=>action('enable',{asset_id:card.dataset.id,enabled:e.target.checked});});
 preview();

 const id=project.takes.some(t=>t.id===viewTakeId)?viewTakeId:project.selected_take;
 $('takeList').innerHTML=project.takes.length?project.takes.map((t,i)=>`<option value="${t.id}" ${t.id===id?'selected':''}>Take ${i+1}${t.id===project.selected_take?' · In use':''}</option>`).join(''):'<option value="">No previs takes</option>';
 showTake(id);
 if(showStatus){const j=project.job,updated=!!project.features?.single_description;status(!updated?'This UI needs the updated backend. Restart your ComfyUI instance after updating the node.':j?.status==='error'?j.error:j?.status==='running'?j.phase+'…':'Approve blockouts, generate and review previs, then write a prompt and submit below.',!updated||j?.status==='error');}
 parent.postMessage({type:'pd-project',id:project.id},location.origin);
}
async function action(op, body={}) {
 if(busy())return false;
 rememberDraft();working=true;readiness();
 try {
  project=await request('/'+project.id+'/'+op,{...body,revision:project.revision});
  if(op==='take'){$('rough').value=descriptionOf(project);$('duration').value=project.duration;viewTakeId=project.selected_take;}
  render();if(project.job?.status==='running')poll(op,body.asset_id);return true;
 } catch(e) {
  const message=e.message;
  try{project=await request('/'+project.id);render(false);}catch{}
  status(message,true);return false;
 } finally {working=false;readiness();}
}
async function poll(op, assetId) {
 if(polling)return;polling=true;
 try {
  while(project.job?.status==='running') {
   await new Promise(r=>setTimeout(r,1000));const progress=await request('/'+project.id+'?status=1');
   project.job=progress.job;project.revision=progress.revision;status(project.job.phase+'…');
  }
  project=await request('/'+project.id);
  if(assetId&&focusAsset===assetId)previewVersion=focused()?.versions.at(-1)?.id;
  if(op==='generate'||op==='manual_camera')viewTakeId=project.selected_take;
  render();
 }catch(e){status(e.message,true);}finally{polling=false;readiness();}
}
async function uploadFile(file) {
 const form=new FormData();form.append('image',file);form.append('type','input');form.append('overwrite','false');
 const r=await fetch('/upload/image',{method:'POST',body:form});const value=await r.json();
 if(!r.ok)throw Error(value.error||'Image upload failed');return value.subfolder?value.subfolder+'/'+value.name:value.name;
}
async function upload(event, face=false) {
 if(busy())return;const files=Array.from(event.target.files), assetId=focusAsset;
 try {
  for(const file of files) {
   uploading=true;readiness();const image=await uploadFile(file);uploading=false;
   if(!await action(face?'face':'add',face?{asset_id:assetId,image}:{image,type:$('assetType').value,label:$('assetName').value||file.name.replace(/\.[^.]+$/,'')}))break;
   if(!face){rememberDraft();focusAsset=project.assets.at(-1).id;previewVersion=null;}
  }
  render();
 }catch(e){status(e.message,true);}finally{uploading=false;event.target.value='';readiness();}
}
function enlarge(name,title) {if(!name)return;$('largeImage').src=inputURL(name);$('imageTitle').textContent=title;$('imageDialog').showModal();}
async function open(id) {
 if(project)return;
 try {project=id?await request('/'+id):await request('',{});focusAsset=project.assets[0]?.id;render();if(project.job?.status==='running')poll();}
 catch(e){status(e.message,true);}
}
for(const button of document.querySelectorAll('[data-step]'))button.onclick=()=>stage(button.dataset.step);
$('toPrevis').onclick=()=>stage('previs');$('backAssets').onclick=()=>stage('assets');$('toPrompt').onclick=()=>$('h3Panel').scrollIntoView({behavior:'smooth',block:'start'});
$('settingsToggle').onclick=()=>{$('settings').hidden=!$('settings').hidden;$('settingsToggle').setAttribute('aria-expanded',String(!$('settings').hidden));};
function showMemorySettings(){const on=$('shared_gpu').checked;$('unloadSetting').hidden=$('sharedGpuHint').hidden=!on;}
$('shared_gpu').onchange=showMemorySettings;
$('saveConfig').onclick=()=>action('settings',{config:{...Object.fromEntries(['base_url','text_model','vision_model','api_key_env','unload_url'].map(k=>[k,$(k).value])),shared_gpu:$('shared_gpu').checked}});
$('upload').onchange=e=>upload(e);$('faceUpload').onchange=e=>upload(e,true);
$('removeFace').onclick=()=>action('face',{asset_id:focusAsset,image:''});
$('referenceImage').onclick=()=>enlarge(focused()?.image,focused()?.label+' · Original Reference');
$('faceImage').onclick=()=>enlarge(focused()?.face_image,focused()?.label+' · Facial Three-View Reference');
$('closeImage').onclick=()=>$('imageDialog').close();
$('viewer').onload=()=>{if(project)preview();};$('previsViewer').onload=()=>{if(project)showTake(viewTakeId||project.selected_take);};
for(const id of ['rough','duration','shared_gpu','unload_url'])$(id).addEventListener('input',readiness);
$('generate').onclick=async()=>{if(dirty()&&!await action('shot',{description:$('rough').value,rough:$('rough').value,duration:Number($('duration').value)}))return;await action('generate');};

$('takeList').onchange=e=>showTake(e.target.value);
$('chooseTake').onclick=()=>action('take',{take_id:viewTakeId});
window.addEventListener('message',e=>{if(e.origin===location.origin&&e.source===parent&&e.data?.type==='pd-open')open(e.data.id);});
window.addEventListener('message',async e=>{
 if(e.origin!==location.origin||e.source!==$('previsViewer').contentWindow||e.data?.type!=='pd-camera-export')return;
 if(busy()||dirty()||!project.take_current||e.data.take_id!==project.selected_take){$('previsViewer').contentWindow.postMessage({type:'pd-camera-error',error:'Select the current take and save shot inputs before exporting camera edits.'},location.origin);return;}
 await action('manual_camera',{take_id:e.data.take_id,camera:e.data.camera});
});
const h3Panel=createH3Panel({getProject:()=>project,busy,action,readiness,status});
const params=new URLSearchParams(location.search);if(params.has('project'))open(params.get('project'));else parent.postMessage({type:'pd-ready'},location.origin);
