"""Human-written suspended rig: the LLM selects parameters, not part coordinates."""
import copy,math,re
if __package__:
 from .core import number,vector,fingerprint
 from .scene_motion import quaternion,multiply,rotate,euler,sample_track,validate_model
else:
 from core import number,vector,fingerprint
 from scene_motion import quaternion,multiply,rotate,euler,sample_track,validate_model

MODE='suspended_vehicle_template_v1'
ANALYSIS_SCHEMA='''Optional HUMAN-WRITTEN tool: geometry={kind:"suspended_vehicle",cab_size:[w,h,d],hanger_drop,wheel_radius,wheel_width,wheelbase,cable:{span_length,rise,heading},clearance,cabin_color:"#rrggbb",background:[]}.
Use this alternative ONLY when modeling directions request a suspended_vehicle / suspended vehicle / cable-car template. Otherwise use the freeform_scene contract. Return the same outer {description,geometry} wrapper.
This tool approximates one cabin as a BOX with fixed two-wheel carriage and connected hanger below a straight cable. It is not complete reconstruction. You choose every parameter from the picture and modeling intent; the prewritten tool computes the individual positions and maintains topology.
Meters: cab width/height .6..3.5, depth .6..5.5; hanger_drop .2..3; wheel_radius .08...7, wheel_width .04...8; wheelbase .3..6 and >=2*wheel_radius+.1. cable.span_length is horizontal span6..22, rise is signed height change -4..4, heading degrees -180..180 from +Z toward +X. Total cable length must exceed wheelbase+2*radius+.5.
clearance .5..6 is the MINIMUM requested cabin-bottom clearance over the FULL travel range, not a part Y position. The tool may lift the whole rig further to keep the cable and every mechanism above this minimum too. No world coordinates, parts, anchors or motion in this parameter geometry.
background is 0..4 sparse blocks {side:"left"|"right",offset:1..10,along:0..1,size:[w,h,d],color:"#rrggbb"}. Block width .2..6,height .2..20,depth .2..8. Tool places them beyond the vehicle corridor; prefer [] when the demonstration should focus on mechanics.
The description records the source image: describe the ACTUAL visible cabin silhouette, materials, glazing/windows, weathering, lighting, suspension hardware and surrounding environment/city, including details omitted from the proxy.
Modeling directions constrain geometry only. A request to omit city blocks or use one plain box changes geometry.background/parts, never the observed appearance or final background. Do not describe the image as an empty scene, clean background, plain colored box or template approximation merely because the proxy is simplified.
Keep template provenance in geometry.kind and the tool's rig metadata, not in description. Geometry colors are proxy markers; describe the source object's visible color in ordinary visual terms rather than copying a selected marker hex value. Omit complex city reconstruction from GEOMETRY only.'''
PLAN_SCHEMA='''Use the human-written suspended_vehicle tool. Return ONLY {u_keys:[{t,u}],beats:[{t,target:"cabin"|"carriage"|"assembly",angle,elevation,framing:"wide"|"medium"|"close"}]}.
You select travel positions and semantic camera parameters; the fixed tool solves connected parts and actual world camera coordinates. Never return world positions, per-part motion or replacement dimensions.
u_keys has2..12 strictly increasing times from0 to EXACT duration, u in0..1. Stops and reversal are supported. u=0/1 are safe endpoints with both wheels on cable. Avoid implausibly fast travel; the tool checks per-frame wheel rotation.
beats has2..6 increasing times from0 to duration. angle degrees relative to cable forward, -720..720 and change <=150 per interval; elevation0..65 degrees; framing wide/medium/close controls safe fit padding. Camera remains bound to the chosen moving target; assembly includes the full cable and vehicle, carriage includes wheels/beam/hanger, cabin is the box cabin. Background is excluded from framing.
Use the entire current description. The approved rig parameters are immutable. This is coarse previs, without general physics or city reconstruction.'''

def is_suspended(analysis):
 return isinstance(analysis.get('geometry'),dict) and analysis['geometry'].get('kind')=='suspended_vehicle'

def template_requested(hint):
 # This is an explicit tool selection in the existing modeling-directions field,
 # not an image classifier or automatic recovery from failed freeform output.
 return bool(re.match(r'^\s*(?:use\s+(?:the\s+)?suspended[_ ]vehicle\b|use\s+(?:the\s+)?connected\s+cable-car\s+template\b|use\s+a\s+suspended-vehicle\s+template\b|\[tool:suspended_vehicle\]|\u4f7f\u7528(?:\u540a\u6302\u7ec4\u5408|\u60ac\u6302\u8f66\u8f86|\u7f06\u8f66)\u6a21\u677f)',hint,re.I))

def validate_parameters(g):
 required={'kind','cab_size','hanger_drop','wheel_radius','wheel_width','wheelbase','cable','clearance','cabin_color','background'}
 if not isinstance(g,dict) or set(g)!=required or g['kind']!='suspended_vehicle':raise ValueError('Return exactly the suspended_vehicle parameter fields, without parts/world positions.')
 vector(g['cab_size'],3)
 for v,high in zip(g['cab_size'],[3.5,3.5,5.5]):number(v,.6,high)
 for name,low,high in [('hanger_drop',.2,3),('wheel_radius',.08,.7),('wheel_width',.04,.8),('wheelbase',.3,6),('clearance',.5,6)]:number(g[name],low,high)
 if g['wheelbase']<2*g['wheel_radius']+.1:raise ValueError('wheelbase must be at least 2*wheel_radius+.1 to separate the wheels.')
 cable=g['cable']
 if not isinstance(cable,dict) or set(cable)!={'span_length','rise','heading'}:raise ValueError('cable needs span_length, rise and heading.')
 number(cable['span_length'],6,22);number(cable['rise'],-4,4);number(cable['heading'],-180,180)
 if math.hypot(cable['span_length'],cable['rise'])<=g['wheelbase']+2*g['wheel_radius']+.5:raise ValueError('Cable is too short for the selected carriage and travel.')
 if not re.fullmatch(r'#[0-9a-fA-F]{6}',str(g['cabin_color'])):raise ValueError('cabin_color must be #rrggbb.')
 if not isinstance(g['background'],list) or len(g['background'])>4:raise ValueError('Use zero to four background blocks.')
 for b in g['background']:
  if not isinstance(b,dict) or set(b)!={'side','offset','along','size','color'} or b['side']not in ('left','right'):raise ValueError('Background blocks need side, offset, along, size and color.')
  number(b['offset'],1,10);number(b['along'],0,1);vector(b['size'],3)
  for value,high in zip(b['size'],[6,20,8]):number(value,.2,high)
  if not re.fullmatch(r'#[0-9a-fA-F]{6}',str(b['color'])):raise ValueError('Background color must be #rrggbb.')
 return g

def metrics(g):
 c=g['cable'];length=math.hypot(c['span_length'],c['rise']);slope=math.atan2(c['rise'],c['span_length']);heading=math.radians(c['heading'])
 q=multiply(quaternion([0,heading,0]),quaternion([-slope,0,0]));thickness=g['wheel_radius']*.12;beam=g['wheel_radius']*.5
 offset=g['wheel_radius']+thickness/2;beam_y=-offset-g['wheel_radius']-beam/2
 roof=beam_y-beam/2-g['hanger_drop'];cabin_y=roof-g['cab_size'][1]/2
 low=rotate(q,[0,cabin_y,0])[1]-g['cab_size'][1]/2*math.cos(slope)-g['cab_size'][2]/2*abs(math.sin(slope))
 travel=length-g['wheelbase']-2*g['wheel_radius'];cosine=math.cos(slope);sine=abs(math.sin(slope))
 # Short cabins / long wheelbases on steep slopes can put the carriage or
 # even a cable endpoint lower than the cabin. Lift the WHOLE rig to respect
 # the requested minimum clearance, rather than checking the cabin alone.
 wheel_low=-offset*cosine-g['wheelbase']/2*sine-g['wheel_radius']
 beam_low=beam_y*cosine-beam/2*cosine-(g['wheelbase']+2*g['wheel_radius'])/2*sine
 hanger_low=roof*cosine-beam/2*sine
 vehicle_low=min(low,wheel_low,beam_low,hanger_low)-sine*travel/2
 cable_low=-thickness/2*cosine-length/2*sine
 base=g['clearance']-min(vehicle_low,cable_low)
 return {'length':length,'travel':travel,'slope':slope,'heading':heading,'q':q,'rotation':euler(q),'thickness':thickness,'beam':beam,'offset':offset,'beam_y':beam_y,'roof':roof,'cabin_y':cabin_y,'base':base}

def rig_state(g,u,travel_distance=0):
 """Formula coordinates for a selected rig; no image-specific constants."""
 m=metrics(g);q=m['q'];origin=[0,m['base'],0];center_z=(u-.5)*m['travel'];parts=[]
 def point(local):return [a+b for a,b in zip(origin,rotate(q,local))]
 def part(name,shape,pos,size,color,rotation=None):
  parts.append({'name':name,'shape':shape,'pos':point(pos),'size':list(size),'color':color,'rotation':rotation if rotation is not None else m['rotation'][:]})
 part('cable','box',[0,0,0],[m['thickness'],m['thickness'],m['length']],'#606873')
 wheel_rotation=euler(multiply(q,quaternion([-travel_distance/g['wheel_radius'],0,0])))
 for name,sign in [('wheel_front',1),('wheel_rear',-1)]:
  part(name,'wheel',[0,-m['offset'],center_z+sign*g['wheelbase']/2],[g['wheel_width'],2*g['wheel_radius'],2*g['wheel_radius']],'#33404b',wheel_rotation[:])
 part('carriage','box',[0,m['beam_y'],center_z],[g['wheel_width'],m['beam'],g['wheelbase']+2*g['wheel_radius']],'#68747e')
 part('hanger','box',[0,m['roof']+g['hanger_drop']/2,center_z],[m['beam'],g['hanger_drop'],m['beam']],'#78838c')
 part('cabin','box',[0,m['cabin_y'],center_z],g['cab_size'],g['cabin_color'])
 yawq=quaternion([0,m['heading'],0]);corridor=max(g['cab_size'][0],g['wheel_width'])/2+.5
 for index,b in enumerate(g['background']):
  x=(corridor+b['offset']+b['size'][0]/2)*(1 if b['side']=='right' else -1)
  pos=rotate(yawq,[x,0,(b['along']-.5)*g['cable']['span_length']]);pos[1]=b['size'][1]/2
  parts.append({'name':'background_'+str(index),'shape':'box','pos':pos,'size':b['size'][:],'color':b['color'],'rotation':euler(yawq)})
 return {'parts':parts,'anchors':{'cabin':parts[5]['pos'][:],'carriage':parts[3]['pos'][:],
          'cable_start':point([0,0,-m['length']/2]),'cable_end':point([0,0,m['length']/2])}}

def model_from_parameters(analysis):
 g=validate_parameters(analysis['geometry']);state=rig_state(g,.5)
 model=validate_model({'observed':analysis['description'],**state})
 model['rig']={'authoring_mode':MODE,'parameters':copy.deepcopy(g),'topology':'Human-written two wheels, carriage beam, connected hanger and box cabin; formula placement, not freeform image reconstruction.'}
 return model

def validate_plan(plan,duration,g):
 if not isinstance(plan,dict) or set(plan)!={'u_keys','beats'}:raise ValueError('Return only u_keys and semantic beats, not world camera or part motion.')
 for name,limit in [('u_keys',12),('beats',6)]:
  keys=plan[name]
  if not isinstance(keys,list) or not 2<=len(keys)<=limit:raise ValueError(f'{name} needs 2..{limit} entries.')
  previous=-1
  for k in keys:
   if not isinstance(k,dict):raise ValueError('Keys and beats must be objects.')
   number(k.get('t'),0,duration)
   if k['t']<=previous:raise ValueError('Times must strictly increase.')
   previous=k['t']
   if name=='u_keys':
    if set(k)!={'t','u'}:raise ValueError('Travel keys contain t and u only.')
    number(k.get('u'),0,1)
   else:
    if set(k)!={'t','target','angle','elevation','framing'}or k.get('target')not in ('cabin','carriage','assembly')or k.get('framing')not in ('wide','medium','close'):raise ValueError('Use cabin/carriage/assembly targets and wide/medium/close framing.')
    number(k.get('angle'),-720,720);number(k.get('elevation'),0,65)
  if keys[0]['t']!=0 or keys[-1]['t']!=duration:raise ValueError('Travel and beats must cover the exact duration.')
 for a,b in zip(plan['beats'],plan['beats'][1:]):
  if abs(a['angle']-b['angle'])>150:raise ValueError('Add intermediate camera beats for angle changes larger than 150 degrees.')
 travel=metrics(g)['travel']
 for a,b in zip(plan['u_keys'],plan['u_keys'][1:]):
  if abs(b['u']-a['u'])*travel/(b['t']-a['t'])/24/g['wheel_radius']>=math.pi:raise ValueError('Travel is too fast for unambiguous 24fps wheel rotation; slow it down or choose a larger wheel.')
 return plan

def interval(keys,t):
 end=max(1,next((i for i,k in enumerate(keys)if k['t']>t),len(keys)-1));a,b=keys[end-1:end+1]
 return a,b,max(0,min(1,(t-a['t'])/(b['t']-a['t'])))

def u_at(plan,t):
 a,b,u=interval(plan['u_keys'],t);return a['u']+(b['u']-a['u'])*u

def part_points(part,t=0):
 import itertools
 pos,q=sample_track(part['motion'],t)if'motion'in part else(part['pos'],quaternion(part['rotation']))
 return [[a+b for a,b in zip(pos,rotate(q,list(offset)))]for offset in itertools.product(*[[-v/2,v/2]for v in part['size']])]

INDICES={'cabin':[5],'carriage':[1,2,3,4],'assembly':[0,1,2,3,4,5]}

def focus_bounds(parts,beats,t):
 a,b,u=interval(beats,t);u=u*u*(3-2*u);bounds=[]
 for beat in [a,b]:
  pts=[p for i in INDICES[beat['target']]for p in part_points(parts[i],t)]
  bounds.append(([min(p[i]for p in pts)for i in range(3)],[max(p[i]for p in pts)for i in range(3)]))
 low,high=([x+(y-x)*u for x,y in zip(bounds[0][j],bounds[1][j])]for j in [0,1])
 return low,high,a,b,u

def framing_points(take,t):
 import itertools
 low,high,*_=focus_bounds(take['asset']['parts'],take['shots']['beats'],t)
 return [list(p)for p in itertools.product(*zip(low,high))]

def camera_at(parts,beats,t,heading):
 import itertools
 low,high,a,b,u=focus_bounds(parts,beats,t);target=[(x+y)/2 for x,y in zip(low,high)]
 angle=heading+math.radians(a['angle']+(b['angle']-a['angle'])*u);elevation=math.radians(a['elevation']+(b['elevation']-a['elevation'])*u)
 outward=[math.sin(angle)*math.cos(elevation),math.sin(elevation),math.cos(angle)*math.cos(elevation)]
 right=[math.cos(angle),0,-math.sin(angle)];up=[-math.sin(elevation)*math.sin(angle),math.cos(elevation),-math.sin(elevation)*math.cos(angle)]
 tan=math.tan(math.radians(43/2));distance=.2
 for p in itertools.product(*zip(low,high)):
  q=[x-y for x,y in zip(p,target)];depth=sum(x*y for x,y in zip(q,outward))
  distance=max(distance,abs(sum(x*y for x,y in zip(q,right)))/(tan*640/360)+depth,abs(sum(x*y for x,y in zip(q,up)))/tan+depth)
 padding={'wide':1.35,'medium':1.2,'close':1.1};distance=distance*(padding[a['framing']]+(padding[b['framing']]-padding[a['framing']])*u)+.15
 pos=[x+distance*y for x,y in zip(target,outward)];vector(pos,3);vector(target,3)
 if pos[1]<=.035:raise ValueError('Camera fit is below ground; increase clearance or elevation.')
 return {'t':t,'pos':pos,'target':target}

def compile_take(project,data,plan):
 source=data['models'][0];g=source['model']['rig']['parameters'];duration=number(project['duration'],2,14.3);validate_plan(plan,duration,g)
 times=[i/24 for i in range(round(duration*24))]+[duration];first_u=u_at(plan,0);travel=metrics(g)['travel']
 asset=copy.deepcopy(source['model']);asset.pop('rig',None)
 for index,p in enumerate(asset['parts']):
  if index in [0]or index>=6:continue
  p['motion']=[]
 for t in times:
  u=u_at(plan,t);state=rig_state(g,u,(u-first_u)*travel)
  for index in range(1,6):
   p=state['parts'][index];vector(p['pos'],3);vector(p['rotation'],3)
   asset['parts'][index]['motion'].append([t,p['pos'],p['rotation']])
 for p in asset['parts']:
  if 'motion'in p:p['pos']=p['motion'][0][1][:];p['rotation']=p['motion'][0][2][:]
 asset['anchors']=rig_state(g,first_u)['anchors'];validate_model(asset)
 camera={'keys':[camera_at(asset['parts'],plan['beats'],t,metrics(g)['heading'])for t in times],'far':200}
 # An independent frustum calculation verifies every actual exported pose.
 from .framing import project as project_bounds
 for key in camera['keys'][:-1]:
  low,high,*_=focus_bounds(asset['parts'],plan['beats'],key['t'])
  from itertools import product
  box=project_bounds([list(p)for p in product(*zip(low,high))],key,200)
  if box['outside']or box.get('cropped',True):raise ValueError('Fitted camera failed exported-frame frustum validation.')
 from .workspace import uid,basis
 binding={'id':source['id'],'label':source['label'],'type':'scene','part_start':0,'part_count':len(asset['parts']),
          'source_parts':[{k:copy.deepcopy(v)for k,v in p.items()if k!='motion'}for p in source['model']['parts']],
          'source_anchors':copy.deepcopy(source['model']['anchors'])}
 return {'id':uid(),'basis':basis(project),'asset_basis':fingerprint(data),'authoring_mode':MODE,
         'intent':{'description':project['rough'],'rough':project['rough'],'refinements':[],'asset_versions':[(a['id'],a['selected_version'])for a in project['assets']if a['enabled']]},
         'layout':{'version':2,'mode':'suspended_vehicle','authoring_mode':MODE,'duration':duration,'actors':[],'props':[],
                   'rig_parameters':copy.deepcopy(g),'template_plan':copy.deepcopy(plan),'asset_bindings':[binding]},
         'shots':{'beats':copy.deepcopy(plan['beats'])},'asset':asset,'camera':camera,
         'report':{'valid':True,'errors':[],'warnings':['Prewritten template approximation; full city reconstruction, general occlusion/physics and H3 following are not guaranteed.'],
                   'scope':'Template formula checks: two-wheel cable contact, rigid hanger/cabin connection, full-range cabin clearance and every exported frame fitted to interpolated target bounds. Not general physics or semantic/H3 acceptance.'}}

def generate_suspended(project,data,client,phase):
 if len(data['models'])!=1:raise ValueError('The suspended_vehicle tool currently supports one selected scene alone. Disable unrelated assets; use the other branches for mixed scenes.')
 phase('Planning travel and template-bound camera')
 def validate(value):compile_take(project,data,value);return value
 result=client.complete_json('pd_workspace_suspended_plan',PLAN_SCHEMA,{'parameters':data['models'][0]['model']['rig']['parameters'],'description':project['rough'],'duration':project['duration']},validate=validate,max_tokens=1800)
 take=compile_take(project,data,result['value']);take['timing']=[result.get('timing',{})];return take

def framing_context(take,roles,duration):
 from .scene_motion import framing_context as actual_context
 from .framing import exported_camera,project as project_bounds
 result=actual_context(take,roles,duration);keys=exported_camera(take)
 for row,beat in zip(result['rendered_frame_facts']['beats'],take['shots']['beats']):
  key=min(keys,key=lambda k:abs(k['t']-beat['t']))
  row['target_box']=project_bounds(framing_points(take,key['t']),key,take['camera']['far'])
  if 'cropped'in row['target_box']:row['target_box']['bounds_cropped']=row['target_box'].pop('cropped')
 result['rendered_frame_facts']['authoring_mode']=MODE
 result['rendered_frame_facts']['tool_attribution']='Human-written rig/contact/camera solver; LLM selected parameters, travel and semantic beats, not every world coordinate.'
 return result
