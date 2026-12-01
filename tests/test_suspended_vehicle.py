"""The prewritten suspended rig solves contact; fixture LLM selects parameters."""
import copy,importlib.util,json,math,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pd_suspended_test',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
pkg=importlib.util.module_from_spec(spec);sys.modules[spec.name]=pkg;spec.loader.exec_module(pkg)
from pd_suspended_test.workspace import new_project,add_asset,add_version,choose_version,current_take,bundle
from pd_suspended_test.workbench_service import analyse,generate
from pd_suspended_test.h3_bridge import h3_context
from pd_suspended_test.framing import project as project_bounds,corners,exported_camera

def parameters():
 return {'kind':'suspended_vehicle','cab_size':[1.8,2,1.6],'hanger_drop':1.1,'wheel_radius':.22,'wheel_width':.18,
         'wheelbase':1.25,'cable':{'span_length':14,'rise':1.5,'heading':25},'clearance':2.2,'cabin_color':'#cc4455','background':[]}

def shot():
 return {'u_keys':[{'t':0,'u':.1},{'t':8,'u':.9}],
         'beats':[{'t':0,'target':'assembly','angle':75,'elevation':15,'framing':'wide'},
                  {'t':8,'target':'cabin','angle':30,'elevation':15,'framing':'medium'}]}

class Client:
 def __init__(self,value):self.value=value;self.calls=[]
 def complete_json(self,stage,system,payload,validate,**kwargs):
  self.calls.append((stage,system,payload));return {'value':validate(copy.deepcopy(self.value)),'timing':{'seconds':.25,'fixture':True}}

def workspace(g=None):
 p=new_project('Suspended fixture');p.update(duration=8,rough='Track the suspended cabin moving along its cable and show the hanger and wheels.')
 a=add_asset(p,'Cable exterior','scene','scene.png');v=add_version(p,a['id'],{'description':'Template approximation of a suspended cabin.','geometry':g or parameters()},'vision');choose_version(p,a['id'],v['id']);return p,a,v

class SuspendedVehicleTests(unittest.TestCase):
 def test_template_is_explicit_and_does_not_mutate_source(self):
  p,a,v=workspace();old=copy.deepcopy(v);c=Client(shot());take=generate(p,c,{},lambda _:None)
  self.assertEqual(v,old);self.assertEqual(take['authoring_mode'],'suspended_vehicle_template_v1')
  self.assertEqual(take['layout']['mode'],'suspended_vehicle');self.assertEqual(len([p for p in v['model']['parts']if p['shape']=='wheel']),2)
  self.assertEqual(c.calls[0][0],'pd_workspace_suspended_plan');self.assertIn('human-written',c.calls[0][1])
  self.assertEqual(take['timing'],[{'seconds':.25,'fixture':True}]);self.assertTrue(take['report']['valid'])

 def test_wheels_touch_cable_and_hanger_connects_rigid_parts(self):
  p,a,v=workspace()
  from pd_suspended_test.suspended_vehicle import rig_state
  from pd_suspended_test.scene_motion import quaternion,rotate
  g=parameters();length=math.hypot(g['cable']['span_length'],g['cable']['rise']);slope=math.atan2(g['cable']['rise'],g['cable']['span_length']);heading=math.radians(g['cable']['heading'])
  tangent=[math.sin(heading)*math.cos(slope),math.sin(slope),math.cos(heading)*math.cos(slope)]
  normal=[-math.sin(heading)*math.sin(slope),math.cos(slope),-math.cos(heading)*math.sin(slope)]
  for u in [0,.25,.5,.9,1]:
   state=rig_state(g,u);parts={p['name']:p for p in state['parts']};cable=parts['cable'];r=g['wheel_radius'];thickness=cable['size'][1]
   for name in ['wheel_front','wheel_rear']:
    center=parts[name]['pos'];relative=[x-y for x,y in zip(center,cable['pos'])]
    along=sum(x*y for x,y in zip(relative,tangent));perp=[x-along*y for x,y in zip(relative,tangent)]
    self.assertAlmostEqual(math.sqrt(sum(x*x for x in perp)),r+thickness/2,places=6)
    self.assertLessEqual(abs(along),length/2)
   hanger=parts['hanger'];beam=parts['carriage'];cab=parts['cabin']
   def end(part,sign):return [x+y for x,y in zip(part['pos'],rotate(quaternion(part['rotation']),[0,sign*part['size'][1]/2,0]))]
   for actual,expected in [(end(hanger,1),end(beam,-1)),(end(hanger,-1),end(cab,1))]:
    self.assertLess(math.dist(actual,expected),1e-6)
   self.assertEqual(cab['rotation'],hanger['rotation'])
   cabpoints=[[x+y for x,y in zip(cab['pos'],rotate(quaternion(cab['rotation']),q))]for q in corners([0,0,0],cab['size'])]
   self.assertGreaterEqual(min(q[1]for q in cabpoints),g['clearance']-1e-6)

 def test_follow_camera_keeps_requested_subject_inside_every_exported_frame(self):
  p,a,v=workspace();take=generate(p,Client(shot()),{},lambda _:None)
  from pd_suspended_test.suspended_vehicle import framing_points
  self.assertEqual(len(take['camera']['keys']),193)
  for key in exported_camera(take):
   points=framing_points(take,key['t']);box=project_bounds(points,key,take['camera']['far'])
   self.assertFalse(box['outside']);self.assertFalse(box.get('cropped',True));self.assertGreater(key['pos'][1],0)

 def test_hold_and_reverse_travel_are_real_component_movement(self):
  p,a,v=workspace();value=shot();value['u_keys']=[{'t':0,'u':.8},{'t':3,'u':.8},{'t':5,'u':.2},{'t':8,'u':.7}]
  take=generate(p,Client(value),{},lambda _:None);cab=next(p for p in take['asset']['parts']if p['name']=='cabin')
  poses={round(k[0],6):k[1]for k in cab['motion']}
  self.assertEqual(poses[0],poses[3]);self.assertGreater(math.dist(poses[3],poses[5]),1)
  delta1=[b-a for a,b in zip(poses[3],poses[5])];delta2=[b-a for a,b in zip(poses[5],poses[8])]
  self.assertLess(sum(a*b for a,b in zip(delta1,delta2)),0)

 def test_scene_only_take_and_h3_same_source_context_remain_current(self):
  p,a,v=workspace();take=generate(p,Client(shot()),{},lambda _:None);p['takes']=[take];p['selected_take']=take['id']
  self.assertIs(current_take(p),take);context=h3_context(p)
  self.assertEqual(context['guide_roles'],[]);self.assertEqual(context['references'][0]['asset_id'],a['id'])
  self.assertEqual(context['layout']['authoring_mode'],'suspended_vehicle_template_v1')
  self.assertEqual(context['rendered_frame_facts']['frame_count'],192)
  self.assertTrue(context['rendered_frame_facts']['moving_parts'])
  self.assertIn('formula',take['report']['scope'])

 def test_analysis_selects_explicit_template_and_cached_freeform_does_not_migrate(self):
  p=new_project('Analysis');a=add_asset(p,'Scene','scene','scene.png');client=Client({'description':'Observed cabin','geometry':parameters()})
  result=analyse(a,client,'data:image/png;base64,fixture','Use the suspended_vehicle parameter template.')
  self.assertEqual(result['value']['geometry']['kind'],'suspended_vehicle');self.assertIn('suspended_vehicle',client.calls[0][1])
  v=add_version(p,a['id'],{'description':'Freeform','geometry':{'kind':'freeform_scene','parts':[{'shape':'box','pos':[0,3,0],'size':[1,1,1],'color':'#cc4455'}],'anchors':{'center':[0,3,0]}}},'vision');choose_version(p,a['id'],v['id'])
  with self.assertRaises(ValueError):analyse(a,Client({'description':'Freeform','geometry':parameters()}),None,'Retry')

 def test_bad_parameters_and_world_coordinate_plan_are_rejected(self):
  for field,value in [('clearance',-.1),('wheelbase',.1),('wheel_radius',float('nan'))]:
   g=parameters();g[field]=value
   with self.subTest(field=field),self.assertRaises(ValueError):workspace(g)
  p,a,v=workspace();bad=shot();bad['camera']={'keys':[]}
  with self.assertRaises(ValueError):generate(p,Client(bad),{},lambda _:None)

 def test_template_choice_must_be_explicit_in_new_scene_directions(self):
  p=new_project('No silent switch');a=add_asset(p,'Scene','scene','scene.png')
  for hint in ['', 'Do not use the suspended_vehicle template.']:
   with self.subTest(hint=hint),self.assertRaisesRegex(ValueError,'explicit'):
    analyse(a,Client({'description':'Cabin','geometry':parameters()}),'data:image/png;base64,fixture',hint)

 def test_artist_facing_english_template_names_are_explicit_selections(self):
  p=new_project('Natural tool names');a=add_asset(p,'Scene','scene','scene.png')
  for hint in ['Use the connected cable-car template. Keep the cabin simple.','Use a suspended-vehicle template.']:
   with self.subTest(hint=hint):
    result=analyse(a,Client({'description':'Cabin','geometry':parameters()}),'data:image/png;base64,fixture',hint)
    self.assertEqual(result['value']['geometry']['kind'],'suspended_vehicle')

 def test_descending_rig_and_sparse_background_keep_clearance_and_corridor(self):
  from pd_suspended_test.suspended_vehicle import rig_state
  from pd_suspended_test.scene_motion import quaternion,rotate
  g=parameters();g['cable'].update(rise=-3,heading=-90);g['clearance']=.5
  g['background']=[{'side':'left','offset':1,'along':.5,'size':[3,9,4],'color':'#333333'}]
  p,a,v=workspace(g)
  for u in [0,.2,.5,.8,1]:
   state=rig_state(g,u);cab=state['parts'][5]
   pts=[[x+y for x,y in zip(cab['pos'],rotate(quaternion(cab['rotation']),q))]for q in corners([0,0,0],cab['size'])]
   self.assertGreaterEqual(min(q[1]for q in pts),g['clearance']-1e-6)
   building=state['parts'][6];local=rotate(quaternion([0,-math.radians(g['cable']['heading']),0]),building['pos'])
   self.assertGreater(abs(local[0])-building['size'][0]/2,g['cab_size'][0]/2)

 def test_long_carriage_on_steep_cable_cannot_put_mechanics_underground(self):
  from pd_suspended_test.suspended_vehicle import rig_state
  from pd_suspended_test.scene_motion import quaternion,rotate
  for rise in [-4,4]:
   g=parameters();g.update(cab_size=[.6,.6,.6],hanger_drop=.2,wheel_radius=.08,wheel_width=.04,wheelbase=6,clearance=.5);g['cable'].update(span_length=6,rise=rise,heading=0)
   p,a,v=workspace(g)
   for u in [0,.5,1]:
    for part in rig_state(g,u)['parts']:
     if part['shape']=='wheel':minimum=part['pos'][1]-g['wheel_radius']
     else:minimum=min([x+y for x,y in zip(part['pos'],rotate(quaternion(part['rotation']),corner))][1]for corner in corners([0,0,0],part['size']))
     with self.subTest(rise=rise,u=u,name=part['name']):self.assertGreaterEqual(minimum,g['clearance']-1e-6)

if __name__=='__main__':unittest.main()
