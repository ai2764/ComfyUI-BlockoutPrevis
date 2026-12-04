"""Shared authoring calls and deterministic model/guide construction."""
import copy,json,subprocess,tempfile,time,math
from pathlib import Path
from .workspace import asset,selected,add_version,bundle,basis,uid,model_from_analysis,description_text,set_description
from .core import validate_layout,check_layout,compile_asset,compile_camera,fingerprint,person_geometry,person_bounds
from .anchors import bind_catalog
from .nodes import LAYOUT_SCHEMA,PDPlanCamera
from .adapters import runtime
from .scene_motion import is_freeform,SCENE_ANALYSIS_SCHEMA,generate_scene
from .suspended_vehicle import is_suspended,template_requested,ANALYSIS_SCHEMA as SUSPENDED_ANALYSIS_SCHEMA,generate_suspended

SCENE_DESCRIPTION_CONTRACT='''Field contract: description records the source image, not the generated proxy. Preserve observed materials, surface detail, glazing, lighting and source environment/background even when those details are absent from geometry.
Modeling directions constrain geometry only; proxy simplification/omission is not an observation of absence and is not a final appearance instruction. Keep template provenance, primitive shapes and marker colors in geometry/rig metadata, not as substitute source appearance.
For a cached geometry retry, preserve the observed source description verbatim. No new visual evidence is available; changing proxy geometry cannot rewrite observed facts.'''

def analyse(a,client,image_url=None,hint='',source_version=None):
 old=next((v for v in a['versions'] if v['id']==source_version),None) if source_version else selected(a)
 cached=image_url is None
 if cached and not old:raise ValueError('Read the image before retrying its model.')
 schema='''Return {description:string,geometry:object}. Describe observed identity/appearance in English.
For person without explicit modeling directions: geometry={} (the fixed tool creates a colored box, spherical head and eyes/nose).
For person WITH explicit modeling directions: geometry={size:[body_width,total_height,body_depth],head_size:spherical_head_diameter}, in meters. Keep the box body, spherical head and +Z eyes/nose. Body width/depth 0.1..3m, total height 0.3..6m, head diameter 0.08..2.5m and less than 90% of total height. Defaults are size:[0.42,1.82,0.30],head_size:0.34. Return ALL these dimensions when changing a person. Reuse unchanged dimensions from cached_analysis; do not turn appearance, clothing or identity into detailed geometry. These primitives support proportions, not articulated poses or detailed meshes.
For prop: geometry={kind:box|sphere|car|jar|tree|rockery|facade,color:"#rrggbb",size:[width,height,depth],yaw:0}.
For scene: geometry={version:1,scene_id:"scene",anchors:[{id,kind,color,pos:[x,z],size:[w,h,d],yaw:0,evidence,cues:[string],confidence:high|medium|low,geometry_basis:"estimated"}]}.
Scene pos is a ground-plane footprint center with EXACTLY TWO numbers [x,z], never a 3D center [x,y,z]. Height belongs in size[1]; the tool starts each object at ground y=0. Omit ceilings, overhead beams, hanging lamps and other elevated geometry, which this template cannot place. Use the central open floor as origin, negative X to image left and negative Z receding away from the reference camera.
Use 1-12 scene anchors, unique lowercase ASCII IDs. Scene kinds box|sphere|car|jar|tree|rockery|facade.
Facade template has THREE doors; use a box for plain solid walls instead of inventing door openings. Rockery has an irregular opening. Jar has an open mouth.
Preserve only distinguishing silhouettes/openings/color masses. Meter units, Y up, +Z toward reference camera, +X image right.
Do not include ground, floor or paving as solid obstacles; the fixed renderer supplies the floor. Do not invent unseen geometry.
Single-image sizes/depth/unseen faces are estimates. Omit fine detail; preserve orientation and floor contact.
Prop is centered at ground origin, front +Z. Respect modeling directions within supported simple primitives.'''
 payload={'asset_type':a['type'],'name':a['label'],'directions':hint}
 # New image reads support elevated/suspended 3D scenes. Cached legacy retries
 # keep their approved catalog contract rather than silently migrating versions.
 freeform=a['type'] in ('scene','prop') and (not cached or is_freeform(old['analysis']) or is_suspended(old['analysis']))
 if freeform:schema=SCENE_ANALYSIS_SCHEMA+'\nWrite the observed description in English.'
 requested=a['type']=='scene' and not cached and template_requested(hint)
 if requested:schema=SUSPENDED_ANALYSIS_SCHEMA+'\nExplicit selected tool: suspended_vehicle. Return geometry.kind=suspended_vehicle only. Write the observed description in English.'
 if a['type']=='scene' and cached and is_suspended(old['analysis']):schema=SUSPENDED_ANALYSIS_SCHEMA+'\nRetain geometry.kind=suspended_vehicle. Reuse the cached description exactly.'
 if a['type']=='scene':
  schema+='\n'+SCENE_DESCRIPTION_CONTRACT
  payload['field_contract']={'description':'observed_source_appearance','geometry':'proxy_only'}
 if a['type']=='prop' and freeform:
  schema+='\nThis is ONE independently reusable object. Multiple sheet views depict the same object; model it once. Keep the object in local coordinates near the origin, Y up, front +Z. Omit reference background and ground. Honor simple modeling directions; later planning places this approved model into the scene.'
 if cached:payload.update(cached_analysis=old['analysis'],rule='Reuse the observed description exactly; adjust geometric specification only. No new visual evidence.')
 def validate(value):
  if cached:value['description']=old['description']
  if a['type']=='scene' and not cached and is_suspended(value)!=requested:
   raise ValueError('The suspended_vehicle tool requires explicit selection. Start modeling directions with "Use the connected cable-car template" or "Use a suspended-vehicle template"; otherwise retain freeform_scene.')
  if a['type']=='scene' and ((not cached and not (is_freeform(value)or is_suspended(value)))or(cached and value.get('geometry',{}).get('kind')!=old['analysis'].get('geometry',{}).get('kind'))):
   raise ValueError('Use geometry.kind=freeform_scene for a new 3D scene; cached legacy retries must retain their ground catalog contract.')
  if a['type']=='prop' and freeform and not is_freeform(value):raise ValueError('Use freeform_scene primitives for this independent object, without an object-specific template.')
  if a['type']=='person':
   if not hint.strip():value['geometry']=copy.deepcopy(old['analysis']['geometry']) if cached else {}
   elif set(value.get('geometry',{}))!={'size','head_size'}:raise ValueError('Return person geometry with size:[width,total_height,depth] and head_size to execute the explicit modeling request.')
  model_from_analysis(a,value)
  return value
 result=client.complete_json('pd_asset_cached' if cached else 'pd_asset_vision',schema,payload,validate=validate,image_url=image_url,max_tokens=3600 if freeform else 2400)
 return result

def generate(project,client,config,phase):
 set_description(project,description_text(project))
 data=bundle(project)
 if not data['manifest']:raise ValueError('Select at least one approved asset.')
 if not project['rough'].strip():raise ValueError('Write a rough description first.')
 if data.get('models'):
  if any(m['model'].get('rig',{}).get('authoring_mode')=='suspended_vehicle_template_v1'for m in data['models']):return generate_suspended(project,data,client,phase)
  return generate_scene(project,data,client,phase)
 failure='';layout=None;shots=None
 from .nodes import LAYOUT_SCHEMA
 for attempt in range(2):
  phase('Planning blocking' if not attempt else 'Revising the plan using validation results')
  system='''Return ONLY a top-level object {scope:"both",layout:LAYOUT_OBJECT,camera_brief:string}.
LAYOUT_OBJECT follows the NESTED layout schema below; do not return layout fields at the top level. Always supply the complete layout.
Use exactly the selected person IDs/colors. Catalog scene landmarks are immutable; do NOT duplicate them in props. Place each selected independent prop using its exact ID with pos:[x,z] and yaw; its geometry is fixed. No unselected actors or new props.
Read the ENTIRE current description as the authority for blocking and camera intent, including emphasized motion requirements. There is no separate refinement history or previous-shot instruction to inherit. Camera front is world +Z. Account for actual obstacle dimensions and selected person geometry, including corners.
Nested layout schema (only the value of the layout member): '''+LAYOUT_SCHEMA.removeprefix('Return only ')
  def validate(value):
   if value.get('scope')!='both' or 'layout' not in value or 'camera_brief' not in value:
    raise ValueError('Return the top-level wrapper with scope, layout and camera_brief. Put version/duration/actors/props inside layout, not at the root.')
   if not isinstance(value['layout'],dict):raise ValueError('Supply a complete layout object with version, duration, actors and props.')
   locked={p['id']:p for p in data['props']};candidates=value['layout'].get('props',[])
   if {p['id'] for p in candidates}!=set(locked):raise ValueError('Place exactly the selected independent prop IDs; do not duplicate scene landmarks.')
   value['layout']['props']=[{**locked[p['id']],'pos':p['pos'],'yaw':p.get('yaw',0)} for p in candidates]
   value['layout']=bind_catalog(value['layout'],data['catalog']) if data['catalog'] else value['layout']
   people={p['id']:p for p in data['people']}
   for actor in value['layout'].get('actors',[]):
    geometry=people.get(actor.get('id'),{}).get('geometry')
    if geometry:
     actor['person_geometry']=copy.deepcopy(geometry);low,high=person_bounds(actor)
     actor['radius']=max(.26,math.hypot(max(abs(low[0]),abs(high[0])),max(abs(low[2]),abs(high[2]))))
    else:actor.pop('person_geometry',None)
   l=validate_layout(value['layout'])
   if l['duration']!=project['duration']:raise ValueError('Use the requested duration exactly.')
   expected={p['id']:p['role_color'] for p in data['people']}
   if {a['id'] for a in l['actors']}!=set(expected) or any(a['color'].lower()!=expected[a['id']] for a in l['actors']):raise ValueError('Keep exactly the selected people and their role colors.')
   if {p['id'] for p in l.get('props',[])}!={p['id'] for p in (data['catalog'] or {}).get('anchors',[])}|{p['id'] for p in data['props']}:raise ValueError('Only selected props/landmarks are allowed.')
   if not isinstance(value.get('camera_brief'),str) or not value['camera_brief'].strip():raise ValueError('Supply the camera intent.')
   return value
  result=client.complete_json('pd_workspace_plan',system,{'assets':data,'description':project['rough'],'duration':project['duration'],'repair':failure},validate=validate,max_tokens=3600)
  layout=result['value']['layout'];report=check_layout(layout)
  if report['errors']:failure=json.dumps(report);continue
  phase('Planning the camera')
  targets=['group']+[a['id'] for a in layout['actors']]+[p['id'] for p in layout.get('props',[])]
  def validate_shots(value):
   value['layout_hash']=fingerprint(layout);compiled,checked=compile_camera(layout,value)
   if checked['errors']:
    samples=[{'t':k['t'],'pos':[round(v,3) for v in k['pos']],'target':[round(v,3) for v in k['target']]} for k in compiled['keys'][::24]]
    raise ValueError('Camera rejected; repair only camera beats and preserve blocking. '+json.dumps({'errors':checked['errors'],'camera_samples':samples}))
   return value
  shots=client.complete_json('pd_workspace_camera','''Return {beats:[{t,target,framing:"wide"|"medium"|"close",angle,elevation}]}.
Use 2-12 strictly increasing times, first t=0, final t=duration EXACTLY. target is one allowed ID or literal group (never comma-separated IDs).
Angle degrees relative to subject forward: 0 front,90 right,180 rear; elevation -60..60. Use intermediate angles for an orbit.
Wide+group for multiple people, close+actor=head, close+prop=object insert. Keep camera clear of all geometry. Preserve the confirmed blocking.
The full current description is authoritative: retain emphasized camera movements, requested object inserts and final face targets, even if the summary brief omits them.
The tool interpolates between computed world camera positions; safe endpoints alone do not ensure a safe path. Use intermediate beats to route around people and obstacles.
If validation supplies camera_samples, adjust angle/elevation/framing/target timing to repair that trajectory without changing the layout.''',{'layout':layout,'duration':project['duration'],'allowed_targets':targets,'description':project['rough'],'camera_brief':result['value']['camera_brief'],'repair':failure},validate=validate_shots,max_tokens=1800)['value']
  camera,cr=compile_camera(layout,shots);report['errors']+=cr['errors'];report['warnings']+=cr['warnings'];report['valid']=not report['errors']
  if report['valid']:return {'id':uid(),'basis':basis(project),'asset_basis':fingerprint(data),'intent':{'description':project['rough'],'rough':project['rough'],'refinements':[],'asset_versions':[(a['id'],a['selected_version']) for a in project['assets'] if a['enabled']]},'layout':layout,'shots':shots,'asset':compile_asset(layout),'camera':camera,'report':report}
  failure=json.dumps(report)
 raise ValueError('Plan validation failed: '+failure)

def render_guide(take,directory):
 directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
 renderer=Path(runtime().__file__).parent/'previs/render.cjs'
 import shutil
 ff=shutil.which('ffmpeg');node=shutil.which('node')
 if not ff or not node:raise ValueError('Install ffmpeg and Node.js on PATH.')
 with tempfile.TemporaryDirectory(prefix='pd-render-') as temp:
  temp=Path(temp);(temp/'plan.json').write_text(json.dumps({'asset':take['asset'],'camera':take['camera'],'count':round(take['layout']['duration']*24)}),encoding='utf8')
  subprocess.run([node,str(renderer),str(temp/'plan.json')],capture_output=True,text=True,check=True,timeout=180)
  subprocess.run([ff,'-hide_banner','-loglevel','error','-y','-f','rawvideo','-pixel_format','rgb24','-video_size','640x360','-framerate','24','-i',str(temp/'frames.rgb'),'-c:v','libx264','-preset','fast','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart',str(directory/(take['id']+'.mp4'))],capture_output=True,text=True,check=True,timeout=120)
