"""Explicit boundary from approved previs to native H3 prompt and Picture inputs."""
import hashlib,json,re
from pathlib import Path
from .workspace import bundle,current_take,selected,description_text
from .adapters import runtime
from .framing import framing_context
from .memory_policy import llm_phase

SECTION_KEYS=('subject_definitions','summary','retention_analysis','detailed_description','overall_soundscape','non_diegetic_music')

def prompt_context(context):
 # bind_catalog already copied every landmark, including its visual evidence,
 # into layout.props. Sending scene_catalog again wastes a limited LLM context,
 # particularly when validation adds a previous reply to a repair request.
 layout=context['layout']
 if layout.get('mode')=='suspended_vehicle' and layout.get('authoring_mode')=='suspended_vehicle_template_v1':
  # The template plan plus actual exported framing facts carry motion. Repeating
  # source primitives/parameters wastes context and invites proxy appearance.
  layout={k:layout[k] for k in ('version','mode','authoring_mode','duration','template_plan') if k in layout}
 elif layout.get('mode')=='freeform_scene' and 'motion_plan' in layout:
  layout={k:v for k,v in layout.items() if k!='scene_catalog'}
  bindings=[]
  for source in layout.get('asset_bindings',[]):
   binding={k:source[k] for k in ('id','label','type','root','source_anchors') if k in source}
   # Part indices in component tracks still need names, but not another copy
   # of every static primitive, size, color and pose.
   binding['part_names']=[p.get('name',str(i)) for i,p in enumerate(source.get('source_parts',[]))]
   bindings.append(binding)
  layout['asset_bindings']=bindings
  plan=layout['motion_plan']
  repeated={'beats'}
  if bindings and all('root' in b for b in bindings):repeated.add('roots')
  layout['motion_plan']={k:v for k,v in plan.items() if k not in repeated}
  facts=dict(context.get('rendered_frame_facts',{}));views=[]
  for original in facts.get('beats',[]):
   view=dict(original)
   if 'target_box' in view and 'objects' in view:
    view['objects']=[o for o in view['objects'] if not(o.get('id')==view.get('target') and o.get('box')==view['target_box'])]
   views.append(view)
  facts['beats']=views
  if 'method' in facts:facts['method']='Actual exported 43-degree camera and baked motion. Conservative bounds ignore occlusion.'
  return {**context,'layout':layout,'rendered_frame_facts':facts}
 else:layout={k:v for k,v in layout.items() if k!='scene_catalog'}
 return {**context,'layout':layout}

def h3_context(project):
 if (project.get('job') or {}).get('status')=='running':raise ValueError('Wait for the workspace task to finish before writing the H3 prompt.')
 take=current_take(project)
 if not take:raise ValueError('Generate and select a current previs before writing its H3 prompt.')
 if len(take.get('shots',{}).get('beats',[]))<2:
  raise ValueError('The imported take has no semantic camera beats. Regenerate its previs in the workspace before using H3 Prompt & References.')
 bundle(project)
 references=[];roles=[]
 for a in project['assets']:
  if not a['enabled']:continue
  v=selected(a)
  references.append({'picture_index':len(references)+1,'asset_id':a['id'],'name':a['label'],'image':a['image'],
   'description':v['description'],'role':a['type'],'content_sha256':v.get('image_sha256')})
  if a['type']=='person':
   roles.append({'id':a['id'],'name':a['label'],'color':a['role_color']})
   if a.get('face_image'):
    signature=a.get('face_image_sha256','')
    if not re.fullmatch('[a-f0-9]{64}',signature):raise ValueError('Upload the facial identity reference again to approve its image bytes.')
    references[-1]['purpose']='wardrobe_and_hair'
    references.append({'picture_index':len(references)+1,'asset_id':a['id'],'identity_for':a['id'],
     'name':a['label']+' · facial identity','image':a['face_image'],'role':'person',
     'purpose':'facial_identity','description':'Facial features of the same '+a['label']+'; not an additional person.',
     'content_sha256':signature})
 if not 1<=len(references)<=9:raise ValueError('H3 requires one to nine selected Picture references.')
 count=round(take['layout']['duration']*24);length=5+((count-5+16)//17)*17
 if count<5 or length>360:raise ValueError('Previs guide exceeds the supported H3 frame range.')
 return {'references':references,'guide_roles':roles,'duration_s':length/24,'guide_duration_s':take['layout']['duration'],
  'description':description_text(project),'layout':take['layout'],'shots':take['shots'],'take_id':take['id'],
  **framing_context(take,roles,length/24)}

def validate_prompt(value,context):
 if set(value)!=set(SECTION_KEYS) or any(not isinstance(value[k],str) or not value[k].strip() for k in SECTION_KEYS):
  raise ValueError('Return exactly six nonempty H3 section strings.')
 text='\n'.join(value.values())
 found={int(n) for n in re.findall(r'<Picture\s+(\d+)>',text)}
 if found!=set(range(1,len(context['references'])+1)):raise ValueError('Bind every connected Picture at its exact index, with no extra Pictures.')
 if set(re.findall(r'<Video\s+(\d+)>',text))!={'1'} or re.search(r'<Audio\s+\d+>',text):
  raise ValueError('Bind exactly <Video 1> as the guide; no Audio references are connected.')
 return {k:value[k].strip() for k in SECTION_KEYS}

class PDH3Inputs:
 CATEGORY='Previs Director'
 RETURN_TYPES=('STRING',)+('IMAGE',)*9
 RETURN_NAMES=('h3_prompt',)+tuple('picture_'+str(i) for i in range(1,10))
 FUNCTION='write'
 OUTPUT_NODE=True
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'workspace_json':('STRING',{'forceInput':True}),'attempt':('INT',{'default':0,'min':0})}}
 def write(self,workspace_json,attempt,*,native=True):
  from comfy_execution.graph_utils import ExecutionBlocker
  import folder_paths
  project=json.loads(workspace_json);context=h3_context(project);shared=runtime()
  from . import reference_media as source
  shot={'references':context['references']}
  images=[source.load_reference(shot,i+1)[0] for i in range(len(context['references']))]
  from .h3_actions import accepted_prompt
  approved=accepted_prompt(project)
  if approved is not None:
   prompt=json.dumps(approved,ensure_ascii=False)
   return {'ui':{'text':[prompt]},'result':(prompt,*images,*[ExecutionBlocker(None) for _ in range(9-len(images))])}
  from .authoring_skill import load_rule_bundle
  rules=load_rule_bundle('prompt_write')
  system=rules.text+'''\nThis native graph ALSO connects exactly one reference video, <Video 1>.
Bind <Video 1> to camera motion, root movement, facing, staging and coarse scene placement. Map each marker color to its named person.
Pictures supply photoreal identity, wardrobe and scene appearance. For each visible identity, use one real person, never the repeated sheet views. A connected identity Picture does not require that person to be visible; respect the guide's offscreen roles, including an entire object-only clip.
Proxy omitted geometry is not a negative appearance constraint. An empty proxy background, background:[], or a modeling request to omit buildings does not remove the city/environment visible in the connected scene Picture. Preserve source appearance and environment as exposed by the actual guide framing; do not infer a blank or clean final background from the proxy floor.
Observed asset descriptions and connected Pictures supply visible color, materials, windows/glass, weathering, lighting and environmental detail. Proxy color/shape is a marker or coarse approximation, not final appearance. Do not quote proxy hex colors or copy box/sphere primitive appearance into the photoreal subject. Source description/Picture detail takes precedence over simplified proxy appearance; keep the guide's placement and motion.
Do not transcribe numeric camera angle/elevation solver values into prompt prose. Describe the observed framing and physical camera movement naturally; the connected video already carries its precise trajectory.
When a person has a separate facial_identity Picture, bind it to the SAME actor using identity_for. It supplies eyes, nose, mouth, jaw and facial proportions; their wardrobe_and_hair Picture supplies costume and hair styling. Do not average the two faces or create a second actor. Preserve the guide's facing and back views; do not add a portrait sheet, floating head or frontal face where the guide shows a back.
Replace geometric people with naturally moving humans; do not reproduce marker bodies, spheres, grids, labels or plain proxy materials.
Use the provided camera beats and root routes; do not invent an alternative movement or extra people. A close actor beat means a face close-up; a close prop beat means an object insert.
rendered_frame_facts come from the actual compiled camera. Respect definitely outside people at the opening and subsequent actor_frustum_events; a camera reveal does not make a fixed actor walk into the frame. Potential frustum visibility does not prove freedom from occlusion.
Use approximate target/head frame-height percentages for concrete object inserts and head/shoulder framing. Pictures supply appearance; the guide supplies staging, relative scale and camera path rather than the Picture's viewpoint.
Head height measures the spherical marker silhouette, not its bounding cube. Prop bounds_cropped describes a conservative box and does not mean the real object's silhouette must be cropped; preserve the guide's composition rather than forcing additional cropping.
body_h_pct measures the ENTIRE person from the top of the head to the soles, including the head; it is not torso height. In a wide shot preserve full figures, visible feet, headroom and floor margin instead of cropping hair or boots to enlarge the person.
The exported-view silhouette measurements take priority over approximate percentage estimates in a rough description; do not substitute larger bounding-cube percentages.
outside_prop_ids lists scene landmarks definitely outside that sampled view. Do not place those pillars, benches or other props at the edges of a close-up just because the wide scene Picture contains them. Show the portion of the set exposed by the guide, not every door or landmark in every framing.
Write every camera_phases interval in order. from_beat/to_beat index the rendered_frame_facts.beats array. A travel phase starts in its from view and FIRST reaches its to view at guide_end_s, not at the interval start; describe sustained physical travel throughout. If people progressively leave the frame, do not declare them absent for the whole travel interval.
A hold phase keeps the same camera and composition throughout. static_camera_with_subject_motion keeps the camera still while the actors move. For any padded time after guide_end_s, hold the final guide view rather than delaying arrival. Do not turn tracking into a static opening or keep pushing after the last arrival.
Beat facts use actual exported 24fps frames, including the LAST EXPORTED FRAME rather than an unrendered endpoint. requested_t is the plan time; t is the sampled time. A not_sampled phase fell between exported frames: do not claim its destination appeared; follow the actual last-view facts during padding.
Scene proxy geometry is approximate; preserve its requested placement changes while retaining the connected scene Picture's appearance.
Write one continuous clip in English with timing within duration_s. If H3 padding extends the guide, hold its final composition to duration_s.
No authored dialogue is supplied: no speech, no text overlays, no extra Picture/Video/Audio tags. Use concrete nonvocal physical sounds; music N/A.
Keep all six fields together at most 550 English words. Field limits in words: subject_definitions <=100; summary <=40; retention_analysis <=120; detailed_description <=180; overall_soundscape <=40; non_diegetic_music must be N/A.
Briefly describe the visible scene and summarize every camera phase in order. Do not repeat JSON, coordinates, proxy hex values or solver data. Keep all six required keys and every required Picture/Video binding despite the concise budget; do not add commentary outside JSON.
Return exactly the six required strings as JSON.'''
  with llm_phase(project['config'],native=native) as memory_events:
   result=shared.author_client(project['config']).complete_json('pd_h3_prompt',system,prompt_context(context),
    validate=lambda value:validate_prompt(value,context),max_tokens=3600,rule_manifest=rules.manifest())
  prompt=json.dumps(result['value'],ensure_ascii=False)
  receipt={'take_id':context['take_id'],'references':context['references'],'guide_roles':context['guide_roles'],
   'duration_s':context['duration_s'],'rendered_frame_facts':context['rendered_frame_facts'],'camera_phases':context['camera_phases'],
   'prompt_sections':result['value'],'timing':result['timing'],'memory_events':memory_events}
  directory=Path(folder_paths.get_output_directory())/'previs-director'/project['id'];directory.mkdir(parents=True,exist_ok=True)
  digest=hashlib.sha256(prompt.encode()).hexdigest()[:12]
  (directory/(context['take_id']+'-prompt-'+digest+'.json')).write_text(json.dumps(receipt,ensure_ascii=False,indent=2),encoding='utf8')
  return {'ui':{'text':[prompt]},'result':(prompt,*images,*[ExecutionBlocker(None) for _ in range(9-len(images))])}
