import {createH3Panel} from './h3-panel.js';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const mediaURL = file => '/view?' + new URLSearchParams(file);
const inputURL = name => mediaURL({filename:name.split('/').at(-1),subfolder:name.includes('/')?name.split('/').slice(0,-1).join('/'):'',type:'input'});
const kinds = {person:'人物',prop:'道具',scene:'场景'};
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
 if(!a) { sendPreview('viewer'); $('previewTitle').textContent='粗模预览'; target.innerHTML='<p class="empty">上传一张图片，开始制作资产。</p>';return; }
 $('referenceThumb').src=inputURL(a.image); $('previewTitle').textContent=a.label+' · 粗模';
 $('referenceCaption').textContent=a.type==='person'?(a.face_image?'服装与发型 · 点击放大':'Combined character sheet · face views above, full body below'):'原始参考图 · 点击放大';
 $('faceImage').hidden=$('removeFace').hidden=!a.face_image;
 if(a.face_image)$('faceThumb').src=inputURL(a.face_image);
 const v=a.versions.find(v=>v.id===previewVersion)||selected(a)||a.versions.at(-1);
 if(!v) {
  sendPreview('viewer'); previewVersion=null;
  target.innerHTML=`<p class="hint">${a.type==='person'?'Use one combined sheet: face views above, full-body views below. Default proxy: box body, sphere head, eyes/nose for facing; optional directions can change proportions.':'一次读图，同时产出描述与粗模。'}</p><label>建模要求（可选）<input id="initialModelHint" value="${esc(drafts.get(a.id+':initial')?.hint||'')}" placeholder="${a.type==='person'?'例如：身高 2.4 米、身体更宽、头部更大':'Keep the main shapes, supports and spatial relationships'}"></label><button id="analyseModel" class="primary">读图生成描述与粗模</button>`;
  $('analyseModel').onclick=()=>action('analyse',{asset_id:a.id,hint:$('initialModelHint')?.value||''});return;
 }
 previewVersion=v.id; sendPreview('viewer',v.model);
 const number=a.versions.indexOf(v)+1, approved=a.versions.findIndex(x=>x.id===a.approved_version), draft=drafts.get(a.id+':'+v.id)||{};
 const timing=v.timing?((v.timing.total_ms||v.timing.llm_ms||0)/1000).toFixed(1)+' 秒':'';
 target.innerHTML=`<div class="versionActions"><select id="versions" aria-label="粗模版本">${a.versions.map((x,i)=>`<option value="${x.id}" ${x.id===v.id?'selected':''}>版本 ${i+1}${x.id===a.approved_version?' · 实际选用':''}${x.id===v.id?' · 正在查看':''}</option>`).join('')}</select><button id="choose" class="primary">${v.id===a.approved_version?'此版本已选用':'选用此版本'}</button></div>
 <p class="versionState">正在查看 v${number} · 实际选用：${approved<0?'尚未确认':'v'+(approved+1)}${timing?' · 本版生成 '+timing:''}</p>
 <div class="row"><input id="modelHint" placeholder="${a.type==='person'?'例如：保持身高，头部改大一点':'调整粗模，如：门再高一点'}" aria-label="粗模修改要求" value="${esc(draft.hint||'')}"><button id="retryModel">按要求修改粗模</button></div><p class="hint">${a.type==='person'?'默认方块人，可按要求改变比例；人物 ID、角色颜色和正面方向保持绑定。':'重试复用本版读图结果。'}生成新版本，预览满意后再选用。</p>
 <details id="assetAdvanced" ${draft.open?'open':''}><summary>描述与重新读图</summary><label>资产描述<textarea id="description" rows="3">${esc(draft.description??v.description)}</textarea></label><div class="row"><button id="saveDescription">保存描述为新版本并选用</button><button id="analyseModel">重新读图生成</button></div></details>`;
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
 $('takeState').textContent=!t?'尚无预演。左侧描述镜头后生成。':t.id===project.selected_take?`正在查看预演 ${i} · 实际选用同一版本${project.take_current?'':' · 输入已变化，需重新生成'}`:`正在查看历史预演 ${i}，尚未选用。选用会恢复它的描述、时长和资产版本。`;
 readiness();
}
function readiness() {
 if(!project)return;
 const updated=!!project.features?.single_description;
 const active=project.assets.filter(a=>a.enabled), count=active.filter(a=>a.approved_version===a.selected_version&&a.approved_version).length;
 const ready=assetsReady(), t=current(), readyVideo=!!t&&project.take_current&&!dirty()&&!busy();
 $('assetsSummary').textContent=count+' / '+active.length+' 个启用资产已确认';
 $('previsSummary').textContent=project.takes.length+' 个预演'+(t?' · 选用 '+(project.takes.indexOf(t)+1):'');
 $('assetReadiness').textContent=ready?'资产已确认，可以描述镜头。':'Choose a version for each enabled asset. A scene or prop can be used without people.';
 $('assetCount').textContent=project.assets.length+' 个';
 $('draftState').textContent=dirty()?'有未保存修改。点击「生成预演」后保存；当前视频仍对应旧输入。':'每次读取当前完整描述。修改文字后再次生成即可。';
 $('draftState').classList.toggle('warning',dirty());

 $('previsReadiness').textContent=readyVideo?'当前预演可输出。':'确认输入并生成当前预演后输出。';
 $('outputState').textContent=readyVideo?'预演已就绪，可以生成提示词。':busy()?'任务进行中，等待完成。':dirty()?'镜头输入尚未保存；下游仍会读取此前保存的版本，请先生成新预演。':'当前输入没有对应的已选预演，请先生成当前预演。';
 $('outputState').classList.toggle('warning',!readyVideo);
 $('outputTake').textContent=t?`预演 ${project.takes.indexOf(t)+1} · ${t.layout.duration} 秒 · 24 fps`:'尚未选用预演';
 const refs=[];
 for(const a of active){refs.push({name:a.label,purpose:a.type==='person'&&a.face_image?'服装与发型':kinds[a.type]+'外观'});if(a.type==='person'&&a.face_image)refs.push({name:a.label,purpose:'五官身份 · 同一人物'});}
 $('pictureList').innerHTML=refs.map((r,i)=>`<li>Picture ${i+1} · ${esc(r.name)}<small>${r.purpose}</small></li>`).join('');
 $('pictureLimit').textContent=refs.length>9?'参考图超过 H3 的 9 张上限，请减少启用资产或头像参考。':refs.length+' / 9 张参考图。新增头像会改变后续 Picture 编号，请核对接线。';
 $('pictureLimit').classList.toggle('warning',refs.length>9);
 if(readyVideo&&refs.length>9){$('outputState').textContent='视频已就绪，可下载；H3 参考图超过 9 张，请先减少参考。';$('outputState').classList.add('warning');}
 if(readyVideo&&(t.shots?.beats?.length||0)<2){$('outputState').textContent='视频已就绪，可下载或连接引导分支；此导入预演缺少镜头节拍。使用 H3 Prompt & References 前，请重新生成预演。';$('outputState').classList.add('warning');}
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
 $('assetList').innerHTML=project.assets.length?project.assets.map(a=>`<article class="card ${a.id===focusAsset?'active':''}" data-id="${a.id}"><img src="${esc(inputURL(a.image))}" alt="${esc(a.label)}"><label><input class="enable" type="checkbox" ${a.enabled?'checked':''}>${esc(a.label)}</label><small>${kinds[a.type]} · ${a.approved_version?'已确认':'待确认'}</small><button class="inspect">${a.id===focusAsset?'正在查看':'查看资产'}</button></article>`).join(''):'<p class="empty">上传人物、场景或道具图片，建立这一镜的资产。</p>';
 $('assetList').querySelectorAll('.card').forEach(card=>{card.querySelector('.inspect').onclick=()=>{rememberDraft();focusAsset=card.dataset.id;previewVersion=null;render();};card.querySelector('.enable').onchange=e=>action('enable',{asset_id:card.dataset.id,enabled:e.target.checked});});
 preview();

 const id=project.takes.some(t=>t.id===viewTakeId)?viewTakeId:project.selected_take;
 $('takeList').innerHTML=project.takes.length?project.takes.map((t,i)=>`<option value="${t.id}" ${t.id===id?'selected':''}>预演 ${i+1}${t.id===project.selected_take?' · 实际选用':''}</option>`).join(''):'<option value="">暂无预演</option>';
 showTake(id);
 if(showStatus){const j=project.job,updated=!!project.features?.single_description;status(!updated?'新版界面需要更新后的后端，请使用已加载新版节点的 ComfyUI 实例。':j?.status==='error'?j.error:j?.status==='running'?j.phase+'…':'先确认粗模，再生成镜头预演，满意后在下方写词并提交。',!updated||j?.status==='error');}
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
 if(!r.ok)throw Error(value.error||'图片上传失败');return value.subfolder?value.subfolder+'/'+value.name:value.name;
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
$('referenceImage').onclick=()=>enlarge(focused()?.image,focused()?.label+' · 原始参考图');
$('faceImage').onclick=()=>enlarge(focused()?.face_image,focused()?.label+' · 头像三视图');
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
