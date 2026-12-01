"""Manual camera versions preserve approved geometry and subject animation."""
import copy,math
from .workspace import current_take,uid
from .scene_motion import validate_camera

def camera_take(project,source_take,camera):
 source=current_take(project)
 if not source or source['id']!=source_take:raise ValueError('Choose the current take and save shot inputs before editing its camera.')
 if not isinstance(camera,dict) or set(camera)-{'keys','far'}:raise ValueError('Edit camera keys only; geometry and subject motion are fixed.')
 camera=copy.deepcopy(camera);duration=source['layout']['duration'];validate_camera(camera,duration)
 keys=camera['keys'];sampled=[]
 for frame in range(round(duration*24)+1):
  t=min(frame/24,duration)
  after=next((i for i,k in enumerate(keys) if k['t']>t),len(keys)-1);after=max(1,after);a,b=keys[after-1:after+1]
  u=max(0,min(1,(t-a['t'])/(b['t']-a['t'])));u=u*u*(3-2*u)
  sampled.append({'t':t,**{field:[x+(y-x)*u for x,y in zip(a[field],b[field])] for field in ('pos','target')}})
 if sampled[-1]['t']!=duration:sampled.append(copy.deepcopy(keys[-1]))
 take=copy.deepcopy(source);take['id']=uid();take.pop('file',None);take.pop('timing',None);take.pop('memory_events',None)
 take['camera']={'keys':sampled,**({'far':camera['far']} if 'far' in camera else {})}
 take['manual_camera']={'source_take':source_take,'keys':copy.deepcopy(keys),'fps':24,'author':'manual'}
 take['shots']={'source':'manual','beats':[{'t':k['t'],'target':'manual_camera','framing':'manual','camera_position':k['pos'],'look_at':k['target']} for k in keys]}
 # Keep blocking, roots and part motions, but remove superseded camera instructions.
 for name in ('motion_plan','template_plan'):
  if isinstance(take['layout'].get(name),dict):
   for field in ('camera','beats','camera_beats'):take['layout'][name].pop(field,None)
 take['report']={'valid':True,'errors':[],'warnings':['Manual camera poses validated; inspect framing, occlusion and collisions in the preview. Subject geometry and animation unchanged.']}
 return take
