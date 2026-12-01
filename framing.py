"""Conservative framing facts for the fixed 43-degree previs camera.

Frustum intersection is only potential visibility; this does not test occlusion.
"""
import itertools,math
from .core import pose,person_parts,person_bounds

def sub(a,b):return [x-y for x,y in zip(a,b)]
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def unit(v):return [x/math.sqrt(dot(v,v)) for x in v]

def corners(pos,size,yaw=0):
 angle=math.radians(yaw)
 return [[pos[0]+x*math.cos(angle)+z*math.sin(angle),pos[1]+y,pos[2]-x*math.sin(angle)+z*math.cos(angle)]
  for x,y,z in itertools.product(*[[-v/2,v/2] for v in size])]

def camera_basis(key):
 forward=unit(sub(key['target'],key['pos']));right=cross(forward,[0,1,0])
 if dot(right,right)==0:
  # Match Three.Matrix4.lookAt when the view direction is parallel to camera.up.
  forward=unit([forward[0],forward[1],forward[2]-.0001]);right=cross(forward,[0,1,0])
 right=unit(right);up=cross(right,forward)
 return forward,right,up

def project(points,key,far=100):
 forward,right,up=camera_basis(key)
 tan=math.tan(math.radians(43/2));aspect=640/360
 xyz=[(dot(sub(p,key['pos']),right),dot(sub(p,key['pos']),up),dot(sub(p,key['pos']),forward)) for p in points]
 planes=[lambda x,y,z:z-.035,lambda x,y,z:far-z,lambda x,y,z:x+z*tan*aspect,
  lambda x,y,z:-x+z*tan*aspect,lambda x,y,z:y+z*tan,lambda x,y,z:-y+z*tan]
 if any(all(plane(*p)<0 for p in xyz) for plane in planes):return {'outside':True}
 # A box crossing the near plane has no reliable projected bounding rectangle.
 if any(z<=.035 for x,y,z in xyz):return {'outside':False,'bbox_unknown':True}
 xy=[((1+x/(z*tan*aspect))/2,(1-y/(z*tan))/2) for x,y,z in xyz]
 xs,ys=zip(*xy);box=[min(xs),min(ys),max(xs),max(ys)]
 return {'outside':False,'box':[round(x,3) for x in box],
  'height_pct':round(max(0,min(1,box[3])-max(0,box[1]))*100,1),'cropped':any(x<0 or x>1 for x in box)}

def project_sphere(center,radius,key,far=100):
 bounds=project(corners(center,[radius*2]*3),key,far)
 if bounds['outside'] or bounds.get('bbox_unknown'):return bounds
 forward,right,up=camera_basis(key);offset=sub(center,key['pos']);x,y,z=dot(offset,right),dot(offset,up),dot(offset,forward)
 # Tangent slopes of the sphere in the camera's x/z and y/z planes.
 def slopes(axis):
  tangent=radius*math.sqrt(axis*axis+z*z-radius*radius);denominator=z*z-radius*radius
  return (axis*z-tangent)/denominator,(axis*z+tangent)/denominator
 left,right_slope=slopes(x);bottom,top=slopes(y);tan=math.tan(math.radians(43/2));aspect=640/360
 box=[(1+left/(tan*aspect))/2,(1-top/tan)/2,(1+right_slope/(tan*aspect))/2,(1-bottom/tan)/2]
 if box[2]<0 or box[0]>1 or box[3]<0 or box[1]>1:return {'outside':True}
 return {'outside':False,'box':[round(v,3) for v in box],'height_pct':round(max(0,min(1,box[3])-max(0,box[1]))*100,1),'cropped':any(v<0 or v>1 for v in box)}

def baked_pose(actor,time,duration):
 # compile_asset bakes duration*frame/count, then Three linearly interpolates
 # part centers and slerps their yaw. This differs from raw route interpolation.
 count=round(duration*24);left=min(count-1,max(0,math.floor(time/duration*count)))
 a=duration*left/count;b=duration*(left+1)/count;u=max(0,min(1,(time-a)/(b-a)))
 pa,ya=pose(actor,a);pb,yb=pose(actor,b);ya%=360;yb%=360;turn=yb-ya
 if abs(turn)>180:turn-=math.copysign(360,turn)
 return [x+(y-x)*u for x,y in zip(pa,pb)],ya+turn*u

def people_at(take,key,roles):
 names={r['id']:r['name'] for r in roles};people=[]
 for actor in take['layout']['actors']:
  pos,yaw=baked_pose(actor,key['t'],take['layout']['duration'])
  # Bounds of core.person_parts, including head and direction cues.
  parts=person_parts(actor.get('color','#ffffff'),actor.get('person_geometry'));low,high=person_bounds(actor)
  body=project(corners([pos[0],high[1]/2,pos[1]],[2*max(abs(low[0]),abs(high[0])),high[1],2*max(abs(low[2]),abs(high[2]))],yaw),key)
  torso=project(corners([pos[0],parts[0]['pos'][1],pos[1]],parts[0]['size'],yaw),key)
  head=project_sphere([pos[0],parts[1]['pos'][1],pos[1]],parts[1]['size'][0]/2,key)
  row={'id':actor['id'],'name':names.get(actor['id'],actor['id']),'outside':body['outside']}
  boxes=[part['box'] for part in [torso,head] if 'box' in part]
  if boxes:row['body_h_pct']=round(max(0,min(1,max(b[3] for b in boxes))-max(0,min(b[1] for b in boxes)))*100,1)
  if 'height_pct' in head:row['head_h_pct']=head['height_pct']
  people.append(row)
 return {'t':round(key['t'],3),'people':people}

def same(a,b):return len(a)==len(b) and all(abs(x-y)<1e-5 for x,y in zip(a,b))

def exported_camera(take):
 source=take['camera']['keys'];keys=[]
 for frame in range(round(take['layout']['duration']*24)):
  time=frame/24
  end=next((i for i,k in enumerate(source) if k['t']>time),len(source)-1)
  end=max(1,end);a,b=source[end-1:end+1];u=(time-a['t'])/(b['t']-a['t']);u=u*u*(3-2*u)
  keys.append({'t':time,**{name:[x+(y-x)*u for x,y in zip(a[name],b[name])] for name in ['pos','target']}})
 return keys

def framing_context(take,roles,duration):
 if take['layout'].get('mode')=='suspended_vehicle':
  from .suspended_vehicle import framing_context as suspended_framing_context
  return suspended_framing_context(take,roles,duration)
 if take['layout'].get('mode')=='freeform_scene':
  from .scene_motion import framing_context as scene_framing_context
  return scene_framing_context(take,roles,duration)
 if len(take['camera']['keys'])<2 or len(take['shots']['beats'])<2:raise ValueError('The selected take needs a compiled camera and at least two beats.')
 keys=exported_camera(take);beats=take['shots']['beats'];props={p['id']:p for p in take['layout']['props']}
 views=[]
 for beat in beats:
  key=min(keys,key=lambda k:abs(k['t']-beat['t']));row=people_at(take,key,roles)
  row.update(requested_t=beat['t'],target=beat['target'],framing=beat['framing'])
  row['outside_prop_ids']=[p['id'] for p in props.values() if project(corners([p['pos'][0],p['size'][1]/2,p['pos'][1]],p['size'],p.get('yaw',0)),key)['outside']]
  if beat['target'] in props:
   p=props[beat['target']];row['target_box']=project(corners([p['pos'][0],p['size'][1]/2,p['pos'][1]],p['size'],p.get('yaw',0)),key)
   if 'cropped' in row['target_box']:row['target_box']['bounds_cropped']=row['target_box'].pop('cropped')
  views.append(row)
 events=[];states={}
 for key in keys:
  for person in people_at(take,key,roles)['people']:
   if states.get(person['id'])!=person['outside'] or person['id'] not in states:
    events.append({'t':round(key['t'],3),'id':person['id'],'name':person['name'],'outside':person['outside']});states[person['id']]=person['outside']
 phases=[]
 for i,(start,end) in enumerate(zip(beats,beats[1:])):
  segment=[k for k in keys if start['t']<=k['t']<=end['t']]
  camera_still=bool(segment) and all(same(k['pos'],segment[0]['pos']) and same(k['target'],segment[0]['target']) for k in segment)
  actors_still=True
  for actor in take['layout']['actors']:
   poses=[baked_pose(actor,k['t'],take['layout']['duration']) for k in segment]
   actors_still &= all(same(p[0],poses[0][0]) and abs((p[1]-poses[0][1]+180)%360-180)<1e-5 for p in poses)
  mode='not_sampled' if not segment else 'hold' if camera_still and actors_still else 'static_camera_with_subject_motion' if camera_still else 'travel'
  stop=duration if i==len(beats)-2 else end['t']
  phases.append({'label':f'{start["t"]:g}-{stop:g}s:','start_s':start['t'],'end_s':stop,'guide_end_s':end['t'],
   'mode':mode,'from_beat':i,'to_beat':i+1})
 return {'rendered_frame_facts':{'method':'Actual exported43-degree camera and baked motion. Outside uses conservative whole-marker bounds. Body height combines torso box and spherical head silhouette; head height uses sphere tangents. These heights ignore occlusion. Prop heights/cropping refer to conservative box bounds, not the exact object silhouette.',
  'frame_count':len(keys),'last_exported_frame_s':round(keys[-1]['t'],3),'beats':views,'actor_frustum_events':events},'camera_phases':phases}
