"""Revision-checked local workbench API. Only fixed tools execute generated plans."""
import asyncio,base64,copy,hashlib,io,json,re,threading,time,uuid
from pathlib import Path
from aiohttp import web
from PIL import Image,ImageOps
from .workspace import new_project,add_asset,asset,add_version,choose_version,choose_take,current_take,basis,description_text,set_description
from .memory_policy import llm_phase,validate_policy

LOCK=threading.RLock()
SESSION=uuid.uuid4().hex
def root():
 import folder_paths
 p=Path(folder_paths.get_user_directory())/'previs_director';p.mkdir(parents=True,exist_ok=True);return p
def project_path(identifier):
 if not re.fullmatch('[a-f0-9]{32}',identifier):raise ValueError('Invalid project ID.')
 return root()/(identifier+'.json')
def read(identifier):
 with LOCK:
  p=json.loads(project_path(identifier).read_text(encoding='utf8'));job=p.get('job') or {};error=None
  if job.get('status')=='running':
   if job.get('server')!=SESSION:error='A service restart interrupted the task. Retry it.'
   elif job.get('native_enqueued') and not native_job_present(job.get('comfy_prompt_id')):error='The native queue task was cancelled or ended. Retry it.'
  if error:
   job.update(status='error',phase='Incomplete',error=error);job.pop('payload',None);p['revision']+=1;write(p)
  return p

def native_job_present(prompt_id):
 from server import PromptServer
 running,pending=PromptServer.instance.prompt_queue.get_current_queue()
 return any(item[1]==prompt_id for item in running+pending)
def view(p):
 from .h3_actions import prompt_state
 return {**p,'description':description_text(p),'take_current':current_take(p) is not None,'prompt_state':prompt_state(p),'features':{'face_references':True,'single_description':True,'person_dimensions':True,'shared_gpu':True,'inline_h3':True,'manual_camera':True}}
def write(p):
 path=project_path(p['id']);temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(p,ensure_ascii=False),encoding='utf8');temporary.replace(path)
def image_path(name):
 import folder_paths
 p=Path(folder_paths.get_annotated_filepath(name)).resolve();base=Path(folder_paths.get_input_directory()).resolve()
 if not p.is_relative_to(base) or not p.is_file():raise ValueError('Choose an uploaded input image.')
 return p
def image_url(name):
 with Image.open(image_path(name)) as im:
  im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1000,1000));out=io.BytesIO();im.save(out,format='JPEG',quality=88)
 return 'data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode()
def busy(p):return p.get('job',{}).get('status')=='running' if p.get('job') else False
def client(p):
 from .adapters import runtime
 return runtime().author_client(p['config'])
def worker(p,operation,body,*,native=False):
 from .workbench_service import analyse,generate,render_guide
 started=time.perf_counter()
 def phase(text):
  with LOCK:
   live=read(p['id'])
   if not live.get('job') or live['job']['id']!=p['job']['id'] or live['job']['status']!='running' or live['job'].get('server')!=SESSION:raise ValueError('The authoring job was superseded.')
   live['job']['phase']=text;write(live)
 if operation in ('analyse','retry'):
  import hashlib
  a=asset(p,body['asset_id']);phase('Reading the image and generating its description and model' if operation=='analyse' else 'Reusing image analysis to revise the model')
  signature=hashlib.sha256(image_path(a['image']).read_bytes()).hexdigest()
  if operation=='retry' and selected_version_hash(a,body.get('version_id'))!=signature:raise ValueError('The image changed or the version is missing. Analyze the image again.')
  with llm_phase(p['config'],native=native) as memory_events:
   result=analyse(a,client(p),image_url(a['image']) if operation=='analyse' else None,body.get('hint',''),source_version=body.get('version_id'))
  v=add_version(p,a['id'],result['value'],'vision' if operation=='analyse' else 'cached');v['timing']=result.get('timing')
  v['memory_events']=memory_events
  v['image_sha256']=signature
  v['based_on']=body.get('version_id') if operation=='retry' else None
 elif operation=='generate':
  with llm_phase(p['config'],native=native) as memory_events:take=generate(p,client(p),p['config'],phase)
  take['memory_events']=memory_events;phase('Rendering previs at fixed time steps')
  import folder_paths
  sub='previs-director/'+p['id'];render_guide(take,Path(folder_paths.get_output_directory())/sub)
  take['file']={'filename':take['id']+'.mp4','subfolder':sub,'type':'output'};p['takes'].append(take);p['selected_take']=take['id']
 elif operation=='manual_camera':
  from .manual_camera import camera_take
  phase('Rendering saved camera keys')
  take=camera_take(p,body['take_id'],body['camera'])
  import folder_paths
  sub='previs-director/'+p['id'];render_guide(take,Path(folder_paths.get_output_directory())/sub)
  take['file']={'filename':take['id']+'.mp4','subfolder':sub,'type':'output'}
  p['takes'].append(take);p['selected_take']=take['id'];p.pop('h3_prompt',None)
 elif operation=='write_prompt':
  from .h3_bridge import PDH3Inputs
  from .h3_actions import accept_prompt
  phase('Writing an H3 prompt for the current previs')
  snapshot=copy.deepcopy(p);snapshot['job']=None;snapshot.pop('h3_prompt',None)
  result=PDH3Inputs().write(json.dumps(snapshot),0,native=native)
  accept_prompt(snapshot,json.loads(result['result'][0]),'llm')
  p['h3_prompt']=snapshot['h3_prompt']
 else:raise ValueError('Unknown job.')
 p['job'].update(status='done',phase='Complete',seconds=round(time.perf_counter()-started,2));return p
def selected_version_hash(a,version=None):return next((v.get('image_sha256') for v in a['versions'] if v['id']==(version or a['selected_version'])),None)

def save_job(result,job_id):
 with LOCK:
  live=read(result['id'])
  if not live.get('job') or live['job']['id']!=job_id or live['job']['status']!='running' or live['job'].get('server')!=SESSION:return False
  if live['job'].get('native_enqueued'):result['job']['native_enqueued']=True
  result['job'].pop('payload',None);result['revision']=live['revision']+1;write(result)
 return True

def fail_job(project_id,job_id,error):
 with LOCK:
  live=read(project_id)
  if not live.get('job') or live['job']['id']!=job_id or live['job']['status']!='running' or live['job'].get('server')!=SESSION:return
  live['job'].update(status='error',phase='Incomplete',error=str(error));live['job'].pop('payload',None)
  live['revision']+=1;write(live)

async def run_job(p,operation,body):
 try:result=await asyncio.to_thread(worker,p,operation,body)
 except Exception as exc:fail_job(p['id'],p['job']['id'],exc);return
 save_job(result,p['job']['id'])

def execute_queued(project_id,job_id):
 with LOCK:
  p=read(project_id)
  if not p.get('job') or p['job']['id']!=job_id or p['job']['status']!='running' or p['job'].get('server')!=SESSION:raise ValueError('This queued item is not the current authoring job.')
 try:
  if not validate_policy(p['config']):raise ValueError('Queued authoring requires the shared-GPU option.')
  payload=p['job']['payload'];operation=payload['operation'];body=payload['body']
  if operation not in ('analyse','retry','generate','write_prompt') or not isinstance(body,dict):raise ValueError('Invalid queued authoring operation.')
  result=worker(p,operation,body,native=True)
 except Exception as exc:fail_job(project_id,job_id,exc);raise
 if not save_job(result,job_id):raise ValueError('The authoring job was superseded; its result was discarded.')
 return result

async def enqueue_authoring(p):
 import execution
 from server import PromptServer
 server=PromptServer.instance;prompt_id=str(uuid.UUID(p['job']['id']))
 prompt={'task':{'class_type':'PDWorkspaceTask','inputs':{'project_id':p['id'],'job_id':p['job']['id']}}}
 valid=await execution.validate_prompt(prompt_id,prompt,None)
 if not valid[0]:raise ValueError('Cannot queue authoring: '+str(valid[1]))
 number=server.number;server.number+=1
 server.prompt_queue.put((number,prompt_id,prompt,{'create_time':int(time.time()*1000)},valid[2],{}))
 with LOCK:
  live=read(p['id'])
  if live.get('job') and live['job']['id']==p['job']['id'] and live['job']['status']=='running':
   live['job']['native_enqueued']=True;write(live)

async def submit_h3(identifier,body):
 from .h3_actions import prepare_submission
 import execution
 from server import PromptServer
 with LOCK:
  p=read(identifier)
  if p['revision']!=body.get('revision'):raise ValueError('The workspace changed. Refresh and retry.')
  if busy(p):raise ValueError('Wait for the current task to finish.')
  if any(j['status'] in ('queued','running') for j in p.get('h3_jobs',[])):raise ValueError('Wait for the submitted video task to finish.')
  prompt,outputs,snapshot=prepare_submission(p,body['prompt'],body['node_id'])
 prompt_id=str(uuid.uuid4());valid=await execution.validate_prompt(prompt_id,prompt,None)
 if not valid[0]:raise ValueError('Incomplete H3 workflow connections: '+str(valid[1])[:1800])
 server=PromptServer.instance
 with LOCK:
  live=read(identifier)
  if live['revision']!=p['revision']:raise ValueError('The workspace changed during validation. Submit again.')
  receipt={'id':prompt_id,'status':'queued','queued_at':time.time(),'output_node_ids':outputs,'outputs':[],**snapshot}
  live['h3_jobs']=(live.get('h3_jobs',[])+[receipt])[-30:];live['revision']+=1;write(live)
  number=server.number;server.number+=1
  try:server.prompt_queue.put((number,prompt_id,prompt,{'create_time':int(time.time()*1000),'previs_director':snapshot},valid[2],{}))
  except Exception as exc:
   receipt.update(status='failed',error=str(exc));write(live);raise
 return view(live)

def register_routes():
 try:from server import PromptServer
 except ImportError:return
 if getattr(PromptServer,'instance',None) is None:return
 routes=PromptServer.instance.routes
 @routes.post('/previs-director/projects')
 async def create(request):
  p=new_project('Previs project');p['duration']=10
  with LOCK:write(p)
  return web.json_response(view(p))
 @routes.get('/previs-director/projects/{id}')
 async def get(request):
  try:
   with LOCK:p=read(request.match_info['id'])
   if request.query.get('status')=='1':return web.json_response({'revision':p['revision'],'job':p['job']})
   return web.json_response(view(p))
  except Exception as exc:return web.json_response({'error':str(exc)},status=400)
 @routes.get('/previs-director/projects/{id}/generation/{job_id}')
 async def generation_status(request):
  try:
   from .h3_actions import refresh_generation
   with LOCK:
    p=read(request.match_info['id']);identifier=request.match_info['job_id']
    job=next((j for j in p.get('h3_jobs',[]) if j['id']==identifier),None)
    if not job:raise ValueError('This video task does not belong to the workspace.')
    queue=PromptServer.instance.prompt_queue;history=queue.get_history(identifier).get(identifier)
    running,pending=queue.get_current_queue();refresh_generation(job,history,running,pending);write(p)
   return web.json_response(job)
  except Exception as exc:return web.json_response({'error':str(exc)},status=400)
 @routes.post('/previs-director/projects/{id}/{operation}')
 async def mutate(request):
  try:
   b=await request.json();op=request.match_info['operation']
   if op=='submit_h3':return web.json_response(await submit_h3(request.match_info['id'],b))
   with LOCK:
    p=read(request.match_info['id'])
    if p['revision']!=b.get('revision'):return web.json_response({'error':'The workspace changed. Refresh and retry.'},status=409)
    if busy(p):raise ValueError('Wait for the current task to finish before editing.')
    if op=='settings':
     config=copy.deepcopy(p['config'])
     for k in ['base_url','text_model','vision_model','api_key_env','timeout_s','shared_gpu','unload_url']:
      if k in b.get('config',{}):config[k]=b['config'][k]
     validate_policy(config);p['config']=config
    elif op=='shot':
     set_description(p,b.get('description',b.get('rough')))
     duration=float(b.get('duration',10))
     if not 2<=duration<=14.3:raise ValueError('Duration must be between 2 and 14.3 seconds.')
     p['duration']=duration
    elif op=='add':image_path(b['image']);add_asset(p,str(b.get('label','')),b['type'],b['image'])
    elif op=='select':choose_version(p,b['asset_id'],b['version_id'])
    elif op=='face':
     a=asset(p,b['asset_id'])
     if a['type']!='person':raise ValueError('Only person assets can have a separate facial reference.')
     name=str(b.get('image',''))
     if name:
      path=image_path(name)
      with Image.open(path) as im:im.verify()
      a['face_image']=name;a['face_image_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
     else:a.pop('face_image',None);a.pop('face_image_sha256',None)
    elif op=='description':
     a=asset(p,b['asset_id']);old=next(v for v in a['versions'] if v['id']==b['version_id']);analysis=copy.deepcopy(old['analysis']);analysis['description']=str(b['description'])[:8000]
     v=add_version(p,a['id'],analysis,'manual');v['image_sha256']=old.get('image_sha256');choose_version(p,a['id'],v['id'])
    elif op=='enable':asset(p,b['asset_id'])['enabled']=bool(b['enabled'])
    elif op=='take':
     choose_take(p,b['take_id'])
    elif op=='prompt':
     from .h3_actions import edit_prompt
     edit_prompt(p,b['sections'])
    elif op in ('analyse','retry','generate','write_prompt','manual_camera'):
     if op in ('analyse','retry'):asset(p,b['asset_id'])
     if op=='write_prompt':
      from .h3_bridge import h3_context
      h3_context(p)
     p['job']={'id':uuid.uuid4().hex,'status':'running','phase':'Preparing task','server':SESSION}
     if op=='manual_camera':
      from .manual_camera import camera_take
      camera_take(p,b['take_id'],b['camera'])
     if op!='manual_camera' and validate_policy(p['config']):
      p['job']['phase']='Waiting for the native queue';p['job']['payload']={'operation':op,'body':copy.deepcopy(b)}
      p['job']['comfy_prompt_id']=str(uuid.UUID(p['job']['id']))
    else:raise ValueError('Unknown action.')
    p['revision']+=1;write(p)
    if op in ('analyse','retry','generate','write_prompt','manual_camera'):
     if op!='manual_camera' and p['config'].get('shared_gpu',False):
      try:await enqueue_authoring(p)
      except Exception as exc:fail_job(p['id'],p['job']['id'],exc);raise
     else:asyncio.create_task(run_job(copy.deepcopy(p),op,b))
   return web.json_response(view(p))
  except Exception as exc:return web.json_response({'error':str(exc)},status=400)
 @routes.get('/previs-director/vendor/{file}')
 async def vendor(request):
  from .adapters import runtime
  base=Path(__file__).parent/'previs/node_modules/three'
  files={'three.module.js':base/'build/three.module.js','three.core.js':base/'build/three.core.js','OrbitControls.js':base/'examples/jsm/controls/OrbitControls.js'}
  path=files.get(request.match_info['file'])
  if path is None:raise web.HTTPNotFound()
  return web.FileResponse(path)
