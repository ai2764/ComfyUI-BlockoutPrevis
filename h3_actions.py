"""Accepted prompt and frozen handoff into the user's existing H3 graph."""
import copy,hashlib,json,time,uuid
from pathlib import Path
from .core import fingerprint
from .workspace import current_take

def prompt_basis(project):
 from .h3_bridge import h3_context,prompt_context
 return fingerprint(prompt_context(h3_context(project)))

def accepted_prompt(project):
 value=project.get('h3_prompt')
 if not value:return None
 if value['basis']!=prompt_basis(project):raise ValueError('The prompt is stale. Generate a new prompt for the current previs.')
 from .h3_bridge import validate_prompt,h3_context
 return validate_prompt(copy.deepcopy(value['sections']),h3_context(project))

def accept_prompt(project,sections,origin,timing=None):
 from .h3_bridge import validate_prompt,h3_context
 value=validate_prompt(copy.deepcopy(sections),h3_context(project))
 if any(len(text)>20000 for text in value.values()):raise ValueError('Each prompt section must be at most 20000 characters.')
 project['h3_prompt']={'id':uuid.uuid4().hex,'basis':prompt_basis(project),'sections':value,'origin':origin,'timing':timing,'take_id':project['selected_take']}
 return project['h3_prompt']

def edit_prompt(project,sections):
 if accepted_prompt(project) is None:raise ValueError('Generate a prompt first.')
 return accept_prompt(project,sections,'manual')

def prompt_state(project):
 try:return {'current':accepted_prompt(project) is not None,'error':''}
 except ValueError as exc:return {'current':False,'error':str(exc)}

def verify_media(project):
 from .h3_bridge import h3_context
 import folder_paths
 context=h3_context(project)
 from . import reference_media as source
 for i in range(len(context['references'])):source.load_reference({'references':context['references']},i+1)
 t=current_take(project);file=t['file'];base=Path(folder_paths.get_output_directory()).resolve()
 path=(base/file['subfolder']/file['filename']).resolve()
 if not path.is_relative_to(base) or not path.is_file():raise ValueError('The previs file is missing. Generate it again.')
 return hashlib.sha256(path.read_bytes()).hexdigest()

def prepare_submission(project,graph,node_id):
 if accepted_prompt(project) is None:raise ValueError('Generate and save the current prompt first.')
 node_id=str(node_id)
 if not isinstance(graph,dict) or len(graph)>5000:raise ValueError('Invalid ComfyUI workflow.')
 source=graph.get(node_id,{})
 if source.get('class_type')!='PDWorkspace' or source.get('inputs',{}).get('project_id')!=project['id']:raise ValueError('Select the ComfyUI node that owns this workspace.')
 def dependencies(key,seen=None):
  seen=set() if seen is None else seen
  if key in seen:return seen
  if key not in graph:raise ValueError('The workflow contains a missing node.')
  seen.add(key)
  def walk(value):
   if isinstance(value,list):
    if len(value)==2 and isinstance(value[0],(str,int)) and type(value[1]) is int and str(value[0]) in graph:dependencies(str(value[0]),seen)
    else:
     for v in value:walk(v)
   elif isinstance(value,dict):
    for v in value.values():walk(v)
  walk(graph[key].get('inputs',{}));return seen
 encoders=[key for key,n in graph.items() if n.get('class_type')=='MiniMaxH3ReferenceToVideo' and node_id in dependencies(key)]
 if len(encoders)!=1:raise ValueError('Connect this workspace to exactly one H3 Reference to Video branch.')
 encoder=encoders[0]
 inputs=graph[encoder].get('inputs',{})
 def upstream(link,slot,kind):
  if not isinstance(link,list) or len(link)!=2 or link[1]!=slot or str(link[0]) not in graph or graph[str(link[0])].get('class_type')!=kind:raise ValueError('Check the prompt, Picture, guide video and length connections.')
  return str(link[0])
 writer=upstream(inputs.get('prompt'),0,'PDH3Inputs')
 if graph[writer].get('inputs',{}).get('workspace_json')!=[node_id,3]:raise ValueError('The H3 prompt must come from this workspace.')
 from .h3_bridge import h3_context
 count=len(h3_context(project)['references'])
 expected={f'ref_images.ref_image_{i}':[writer,i+1] for i in range(count)}
 actual={k:v for k,v in inputs.items() if k.startswith('ref_images.') and v is not None}
 if actual!=expected:raise ValueError('The H3 Picture connections do not match the current reference order.')
 adapter_link=inputs.get('ref_videos.ref_video_0')
 adapter_kind=graph.get(str(adapter_link[0]),{}).get('class_type') if isinstance(adapter_link,list) and len(adapter_link)==2 else None
 if adapter_kind not in {'PDPrevisH3','ShotPrevisH3'}:raise ValueError('Connect Blockout Previs H3 Guide Frames to the H3 reference video.')
 adapter=upstream(adapter_link,0,adapter_kind)
 if inputs.get('length')!=[adapter,1]:raise ValueError('H3 length must come from the same previs adapter.')
 decoder=upstream(graph[adapter].get('inputs',{}).get('frames_24fps'),0,'GetVideoComponents')
 if graph[decoder].get('inputs',{}).get('video')!=[node_id,0]:raise ValueError('The guide video must come from this workspace.')
 if any(v is not None for k,v in inputs.items() if (k.startswith('ref_videos.') and k!='ref_videos.ref_video_0') or k.startswith('ref_audios.')):raise ValueError('This submission supports one previs guide video and the current Picture references only.')
 outputs=[key for key,n in graph.items() if n.get('class_type') in {'SaveVideo','VHS_VideoCombine'} and encoder in dependencies(key)]
 if not outputs:raise ValueError('Connect the H3 branch to a SaveVideo output node.')
 needed=set().union(*(dependencies(key) for key in outputs))
 # Freeze every project-dependent output. Never read mutable project state later.
 frozen=copy.deepcopy(project);frozen.pop('h3_jobs',None);frozen['job']=None
 video_sha256=verify_media(frozen)
 selected={key:copy.deepcopy(value) for key,value in graph.items() if key in needed}
 if any(n.get('class_type')=='PDWorkspace' for key,n in selected.items() if key!=node_id):raise ValueError('The H3 branch also connects to another previs workspace. Separate the branches first.')
 snapshot={'project':frozen,'guide_sha256':video_sha256}
 selected[node_id]={'class_type':'PDWorkspaceSnapshot','inputs':{'snapshot_json':json.dumps(snapshot,ensure_ascii=False)}}
 return selected,outputs,{'take_id':frozen['selected_take'],'snapshot_hash':fingerprint(snapshot),'prompt_hash':fingerprint(frozen['h3_prompt']['sections'])}

def refresh_generation(job,history,running,pending):
 if job['status'] in {'completed','failed','interrupted'}:return job
 if history:
  job['status']='completed' if history.get('status',{}).get('status_str')=='success' else 'failed'
  files=[]
  def walk(x):
   if isinstance(x,dict):
    if str(x.get('filename','')).lower().endswith(('.mp4','.webm','.mov')):files.append({k:x[k] for k in ('filename','subfolder','type') if k in x})
    else:
     for child in x.values():walk(child)
   elif isinstance(x,list):
    for child in x:walk(child)
  for key in job['output_node_ids']:walk(history.get('outputs',{}).get(key,{}))
  job['outputs']=files
  if job['status']=='completed' and not files:job.update(status='failed',error='The workflow completed without a playable video output.')
  for name,data in history.get('status',{}).get('messages',[]):
   if name=='execution_error':job['error']=data.get('exception_message','Video generation failed.')
  job['completed_at']=time.time()
 elif any(row[1]==job['id'] for row in running):job.update(status='running',missing_polls=0)
 elif any(row[1]==job['id'] for row in pending):job.update(status='queued',missing_polls=0)
 else:
  job['missing_polls']=job.get('missing_polls',0)+1
  if job['missing_polls']>=3:job.update(status='interrupted',error='The task was cancelled or the service restarted. You can submit it again.')
 return job

class PDWorkspaceSnapshot:
 CATEGORY='Previs Director/Internal'
 RETURN_TYPES=('VIDEO','STRING','STRING','STRING')
 RETURN_NAMES=('selected_video','asset_json','camera_json','workspace_json')
 FUNCTION='capture'
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'snapshot_json':('STRING',)}}
 def capture(self,snapshot_json):
  from .workspace_node import capture_project
  snapshot=json.loads(snapshot_json);project=snapshot['project']
  if verify_media(project)!=snapshot['guide_sha256']:raise ValueError('The previs file changed after queueing. Generation was stopped.')
  from .memory_policy import validate_policy
  if validate_policy(project['config']):
   from .model_release import release_model
   release_model({**project['config'],'unload_before_generation':True})
  return capture_project(project)
