import importlib.util,sys,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pd_test',root/'__init__.py',submodule_search_locations=[str(root)])
pkg=importlib.util.module_from_spec(spec);sys.modules['pd_test']=pkg;spec.loader.exec_module(pkg)
from pd_test.workspace import new_project,add_asset,add_version,choose_version,bundle
from pd_test.workbench_service import analyse

class Client:
 def __init__(self):self.calls=[]
 def complete_json(self,stage,system,payload,**kwargs):
  self.calls.append({'stage':stage,'system':system,'image':kwargs.get('image_url'),'payload':payload})
  geometry={'size':[.42,1.82,.30],'head_size':.34} if payload.get('directions') else {}
  return {'value':kwargs['validate']({'description':'Observed woman','geometry':geometry}),'timing':{}}

class AuthoringTests(unittest.TestCase):
 def test_single_vision_result_and_cached_geometry_retry(self):
  p=new_project('Test');a=add_asset(p,'Mia','person','mia.png');c=Client()
  first=analyse(a,c,'data:image/jpeg;base64,test');v=add_version(p,a['id'],first['value'],'vision');choose_version(p,a['id'],v['id'])
  second=analyse(a,c,None,'Keep the face direction clear')
  self.assertEqual(len(c.calls),2);self.assertIsNone(c.calls[1]['image'])
  self.assertIn('in English',c.calls[0]['system'])
  self.assertNotIn('in Chinese',c.calls[0]['system'])
  self.assertEqual(c.calls[1]['payload']['cached_analysis'],first['value'])
  self.assertEqual(second['value']['description'],first['value']['description'])
 def test_generated_but_unapproved_model_is_not_used(self):
  p=new_project('Test');a=add_asset(p,'Mia','person','mia.png');add_version(p,a['id'],{'description':'Observed woman','geometry':{}},'vision')
  with self.assertRaises(ValueError):bundle(p)
 def test_retry_uses_previewed_version_without_changing_approval(self):
  p=new_project('Test');a=add_asset(p,'Mia','person','mia.png');c=Client()
  v1=add_version(p,a['id'],{'description':'First','geometry':{}},'vision');choose_version(p,a['id'],v1['id'])
  v2=add_version(p,a['id'],{'description':'Second','geometry':{}},'vision')
  result=analyse(a,c,None,'Retry current preview',source_version=v2['id'])
  self.assertEqual(result['value']['description'],'Second')
  self.assertEqual(a['approved_version'],v1['id'])
