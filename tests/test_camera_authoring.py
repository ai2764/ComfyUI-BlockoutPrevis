import copy,importlib.util,json,sys,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pd_camera_test',root/'__init__.py',submodule_search_locations=[str(root)])
pkg=importlib.util.module_from_spec(spec);sys.modules['pd_camera_test']=pkg;spec.loader.exec_module(pkg)
from pd_camera_test.workspace import new_project,add_asset,add_version,choose_version
from pd_camera_test.workbench_service import generate

class CameraAuthoringTests(unittest.TestCase):
 def test_authoring_reads_current_full_text_without_previous_shot_or_history(self):
  p=new_project('Current');p['rough']='Mia holds still. Static wide camera.';p['refinements']=[]
  a=add_asset(p,'Mia','person','mia.png');v=add_version(p,a['id'],{'description':'Mia','geometry':{}},'vision');choose_version(p,a['id'],v['id'])
  p['takes']=[{'id':'old','layout':{'old_directive':'orbit'},'shots':{'old_directive':'orbit'}}];p['selected_take']='old'
  class Client:
   def complete_json(inner,stage,system,payload,validate,**kwargs):
    self.assertNotIn('previous',payload)
    self.assertNotIn('refinements',payload)
    self.assertEqual(payload['description'],p['rough'])
    if stage=='pd_workspace_plan':
     return {'value':validate({'scope':'both','layout':{'version':1,'duration':10,'actors':[{'id':a['id'],'color':a['role_color'],'keys':[{'t':0,'pos':[0,0],'yaw':0},{'t':10,'pos':[0,0],'yaw':0}]}],'props':[]},'camera_brief':'Static wide'})}
    return {'value':validate({'beats':[{'t':0,'target':a['id'],'framing':'wide','angle':0,'elevation':0},{'t':10,'target':a['id'],'framing':'wide','angle':0,'elevation':0}]})}
  self.assertTrue(generate(p,Client(),{},lambda text:None)['report']['valid'])
 def test_bare_layout_reports_the_required_wrapper_for_bounded_repair(self):
  p=new_project('Wrapper');p['rough']='Hold Mia in front';a=add_asset(p,'Mia','person','mia.png');v=add_version(p,a['id'],{'description':'Mia','geometry':{}},'vision');choose_version(p,a['id'],v['id'])
  class BareClient:
   def complete_json(self,stage,system,payload,validate,**kwargs):
    return {'value':validate({'version':1,'duration':10,'actors':[],'props':[]})}
  with self.assertRaisesRegex(ValueError,'scope.*layout.*camera_brief'):generate(p,BareClient(),{},lambda text:None)
 def test_collision_is_repaired_by_camera_call_without_rerolling_layout(self):
  p=new_project('Test');p['rough']='Keep people apart; move camera';p['duration']=10
  actors=[]
  for name,x in [('Mia',-1.0),('Tao',1.0)]:
   a=add_asset(p,name,'person',name+'.png');v=add_version(p,a['id'],{'description':name,'geometry':{}},'vision');choose_version(p,a['id'],v['id'])
   actors.append({'id':a['id'],'color':a['role_color'],'radius':.26,'keys':[{'t':0,'pos':[x,0],'yaw':0},{'t':10,'pos':[x,0],'yaw':0}]})
  layout={'version':1,'duration':10,'actors':actors,'props':[]}
  target=actors[0]['id']
  # At medium distance, a right-side camera on Mia is inside Tao's marker.
  bad={'beats':[{'t':0,'target':target,'framing':'medium','angle':90,'elevation':0},{'t':10,'target':target,'framing':'medium','angle':90,'elevation':0}]}
  good={'beats':[{'t':0,'target':'group','framing':'wide','angle':0,'elevation':10},{'t':10,'target':'group','framing':'wide','angle':0,'elevation':10}]}
  calls=[];rejections=[]
  class Client:
   def complete_json(self,stage,system,payload,**kwargs):
    calls.append(stage)
    if stage=='pd_workspace_plan':return {'value':kwargs['validate']({'scope':'both','layout':copy.deepcopy(layout),'camera_brief':'Keep camera outside people'})}
    try:kwargs['validate'](copy.deepcopy(bad))
    except ValueError as e:rejections.append(str(e))
    return {'value':kwargs['validate'](copy.deepcopy(good))}
  take=generate(p,Client(),{},lambda text:None)
  self.assertTrue(take['report']['valid'])
  self.assertEqual(calls,['pd_workspace_plan','pd_workspace_camera'])
  self.assertEqual(len(rejections),1)
  self.assertIn('Camera',rejections[0])
  self.assertIn('camera_samples',rejections[0])

if __name__=='__main__':unittest.main()
