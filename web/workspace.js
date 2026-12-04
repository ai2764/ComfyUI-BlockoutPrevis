import { app } from '../../scripts/app.js';
app.registerExtension({name:'previs-director.workspace',beforeRegisterNodeDef(type,data){if(data.name!=='PDWorkspace')return;const created=type.prototype.onNodeCreated;
type.prototype.onNodeCreated=function(...args){created?.apply(this,args);const node=this;const frame=document.createElement('iframe');frame.src=new URL('./workbench.html',import.meta.url);Object.assign(frame.style,{width:'100%',height:'100%',border:'0'});
const editors=new Set([frame.contentWindow]);
const reference=node.widgets.find(w=>w.name==='project_id');if(reference){reference.computeSize=()=>[0,-4];reference.draw=()=>{};reference.type='hidden';}
node.addWidget('button','Open Full Workspace',null,()=>{const id=node.widgets.find(w=>w.name==='project_id').value;if(id){const opened=window.open(new URL('./workbench.html?project='+encodeURIComponent(id)+'&node_id='+node.id,import.meta.url),'_blank');if(opened)editors.add(opened);}},{serialize:false});
node.addDOMWidget('Previs workbench','pd_workspace',frame,{serialize:false,getMinHeight:()=>650,getMaxHeight:()=>950});node.setSize([1120,820]);
const receive=async e=>{
 if(e.origin!==location.origin||(e.source!==frame.contentWindow&&!editors.has(e.source)))return;
 const w=node.widgets.find(w=>w.name==='project_id');
 if(e.data?.type==='pd-ready')frame.contentWindow.postMessage({type:'pd-open',id:w.value},location.origin);
 if(e.data?.type==='pd-project'&&e.source===frame.contentWindow&&/^[a-f0-9]{32}$/.test(e.data.id)&&w.value!==e.data.id){w.value=e.data.id;node.setDirtyCanvas(true,true);}
 if(e.data?.node_id&&String(e.data.node_id)!==String(node.id))return;
 if(e.data?.project_id!==w.value)return;
 if(e.data?.type==='pd-context')e.source.postMessage({type:'pd-host',project_id:w.value,node_id:String(node.id)},location.origin);
 if(e.data?.type==='pd-graph-request'){
  try{const graph=await app.graphToPrompt();e.source.postMessage({type:'pd-graph',request_id:e.data.request_id,node_id:String(node.id),prompt:graph.output},location.origin);}
  catch(error){e.source.postMessage({type:'pd-graph',request_id:e.data.request_id,error:String(error)},location.origin);}
 }
};window.addEventListener('message',receive);
const removed=node.onRemoved;node.onRemoved=function(...a){window.removeEventListener('message',receive);removed?.apply(this,a);};
};}});
