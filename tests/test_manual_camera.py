import copy,importlib.util,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pd_manual_test',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
pkg=importlib.util.module_from_spec(spec);sys.modules[spec.name]=pkg;spec.loader.exec_module(pkg)
from pd_manual_test.workspace import new_project,basis,current_take
from pd_manual_test.manual_camera import camera_take

class ManualCameraTests(unittest.TestCase):
 def setUp(self):
  self.p=new_project('Manual fixture');self.p.update(duration=8,rough='Follow the object')
  self.old={'id':'old','basis':basis(self.p),'asset_basis':'asset-fixture','intent':{'rough':self.p['rough'],'refinements':[],'asset_versions':[]},'layout':{'duration':8,'actors':[],'props':[],'motion_plan':{'roots':[],'camera':{'old':True},'beats':[{'old':True}]}},'asset':{'parts':[{'shape':'box','pos':[0,1,0],'size':[1,2,1],'color':'#ff0000','motion':[[0,[0,1,0],[0,0,0]],[8,[2,1,0],[0,0,0]]]}]},'camera':{'keys':[{'t':0,'pos':[0,2,8],'target':[0,1,0]},{'t':8,'pos':[2,2,8],'target':[2,1,0]}]},'shots':{'beats':[{'t':0,'target':'group','framing':'medium'},{'t':8,'target':'group','framing':'medium'}]},'file':{'filename':'old.mp4'}}
  self.p['takes']=[self.old];self.p['selected_take']='old'
  self.keys=[{'t':0,'pos':[-2,2,8],'target':[0,1,0]},{'t':4,'pos':[1,4,8],'target':[1,1,0]},{'t':8,'pos':[4,6,8],'target':[2,1,0]}]
 def test_camera_edit_versions_without_mutating_model_motion_or_project(self):
  before=copy.deepcopy(self.p);take=camera_take(self.p,'old',{'keys':self.keys})
  self.assertEqual(self.p,before);self.assertNotEqual(take['id'],'old');self.assertEqual(take['asset'],self.old['asset']);self.assertNotIn('file',take)
  self.assertEqual(take['basis'],basis(self.p));self.assertEqual(take['manual_camera']['source_take'],'old');self.assertEqual(take['manual_camera']['keys'],self.keys)
  self.assertEqual(len(take['camera']['keys']),193);self.assertEqual(take['camera']['keys'][96]['pos'],self.keys[1]['pos'])
  self.assertEqual(take['shots']['beats'][1]['t'],4);self.assertNotIn('camera',take['layout']['motion_plan'])
 def test_stale_or_nonselected_take_is_blocked(self):
  self.p['rough']='Changed';
  with self.assertRaisesRegex(ValueError,'current'):camera_take(self.p,'old',{'keys':self.keys})
 def test_invalid_camera_does_not_replace_valid_output(self):
  for mutate in [lambda k:k.__setitem__(0,{**k[0],'t':1}),lambda k:k[1]['pos'].__setitem__(0,float('nan')),lambda k:k[1].__setitem__('t',0)]:
   keys=copy.deepcopy(self.keys);mutate(keys)
   with self.assertRaises(ValueError):camera_take(self.p,'old',{'keys':keys})
  self.assertEqual(current_take(self.p)['file']['filename'],'old.mp4')
 def test_camera_target_must_not_cross_camera_between_keys(self):
  keys=[{'t':0,'pos':[0,2,0],'target':[0,2,1]},{'t':8,'pos':[0,2,0],'target':[0,2,-1]}]
  with self.assertRaisesRegex(ValueError,'between'):camera_take(self.p,'old',{'keys':keys})
 def test_rejects_body_geometry_and_interpolation_overrides(self):
  with self.assertRaises(ValueError):camera_take(self.p,'old',{'keys':self.keys,'asset':{}})
if __name__=='__main__':unittest.main()
