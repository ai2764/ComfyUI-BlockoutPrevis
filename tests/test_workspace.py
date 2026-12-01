import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import workspace
from workspace import new_project, add_asset, add_version, choose_version, choose_take, bundle, basis, current_take, model_from_analysis

class WorkspaceTests(unittest.TestCase):
 def test_current_description_replaces_legacy_instructions_without_edit_history(self):
  p=new_project('legacy');p['rough']='Stand still';p['refinements']=['Old orbit'];p['takes']=[{'id':'old'}]
  setter=getattr(workspace,'set_description',None)
  self.assertTrue(callable(setter),'A single full-text description setter is required')
  setter(p,'Walk toward the door. Hold the camera still.')
  self.assertEqual(p['rough'],'Walk toward the door. Hold the camera still.')
  self.assertEqual(p['refinements'],[])
  self.assertEqual(p['takes'],[{'id':'old'}])
 def test_requested_person_dimensions_change_the_preview_and_enter_the_plan(self):
  geometry={'size':[.8,2.7,.5],'head_size':.5}
  v=add_version(self.p,self.a['id'],{'description':'Mia','geometry':geometry},'cached');choose_version(self.p,self.a['id'],v['id'])
  self.assertEqual(v['model']['parts'][0]['size'],[.8,2.2,.5])
  self.assertEqual(v['model']['anchors']['head'],[0,2.45,0])
  self.assertEqual(bundle(self.p)['people'][0]['geometry'],geometry)
  self.assertEqual(self.a['role_color'],v['model']['parts'][0]['color'])
 def test_invalid_custom_person_geometry_is_rejected(self):
  for geometry in [{'size':[1,-2,1]}, {'size':[1,100,1]}, {'head_size':float('nan')}, {'parts':[{}]}]:
   with self.subTest(geometry=geometry), self.assertRaises(ValueError):
    model_from_analysis(self.a,{'description':'Mia','geometry':geometry})
 def setUp(self):
  self.p=new_project('test');self.a=add_asset(self.p,'Mia','person','mia.png')
 def test_one_analysis_supplies_description_and_fixed_model(self):
  v=add_version(self.p,self.a['id'],{'description':'Pink-haired woman','geometry':{}},'vision')
  self.assertEqual(v['description'],'Pink-haired woman')
  self.assertEqual(len(v['model']['parts']),5)
  self.assertGreater(v['model']['parts'][-1]['pos'][2],0)
 def test_versions_survive_and_selection_is_explicit(self):
  first=add_version(self.p,self.a['id'],{'description':'First','geometry':{}},'vision')
  second=add_version(self.p,self.a['id'],{'description':'Second','geometry':{}},'cached')
  self.assertEqual(len(self.a['versions']),2)
  self.assertEqual(self.a['selected_version'],first['id'])
  choose_version(self.p,self.a['id'],second['id'])
  self.assertEqual(bundle(self.p)['people'][0]['description'],'Second')
 def test_rough_or_selected_version_invalidates_take(self):
  v=add_version(self.p,self.a['id'],{'description':'First','geometry':{}},'vision')
  self.p['takes']=[{'id':'take','basis':basis(self.p)}];self.p['selected_take']='take'
  self.assertIsNotNone(current_take(self.p));self.p['rough']='Walk forward'
  self.assertIsNone(current_take(self.p))
 def test_unanalyzed_asset_cannot_enter_plan(self):
  with self.assertRaises(ValueError):bundle(self.p)
 def test_duration_change_blocks_old_video(self):
  self.p['takes']=[{'id':'take','basis':basis(self.p)}];self.p['selected_take']='take'
  self.assertIsNotNone(current_take(self.p));self.p['duration']=5
  self.assertIsNone(current_take(self.p))
 def test_duration_json_number_roundtrip_keeps_take_current(self):
  self.p['duration']=10.0;self.p['takes']=[{'id':'take','basis':basis(self.p)}];self.p['selected_take']='take'
  self.p['duration']=10
  self.assertIsNotNone(current_take(self.p))
 def test_selecting_history_restores_its_exact_inputs(self):
  v=add_version(self.p,self.a['id'],{'description':'First','geometry':{}},'vision');choose_version(self.p,self.a['id'],v['id'])
  self.p['rough']='Stand still'
  take={'id':'first','basis':basis(self.p),'layout':{'duration':10},'intent':{'rough':self.p['rough'],'refinements':[],'asset_versions':[(self.a['id'],v['id'])]}}
  self.p['takes']=[take];self.p['rough']='Walk'
  second=add_version(self.p,self.a['id'],{'description':'Second','geometry':{}},'cached');choose_version(self.p,self.a['id'],second['id'])
  choose_take(self.p,'first')
  self.assertEqual(self.p['rough'],'Stand still');self.assertEqual(self.a['selected_version'],v['id']);self.assertIsNotNone(current_take(self.p))
 def test_prop_model_retains_open_mouth_and_description(self):
  a=add_asset(self.p,'Jar','prop','jar.png')
  v=add_version(self.p,a['id'],{'description':'Brown ceramic jar','geometry':{'kind':'jar','size':[1,1,1],'color':'#50372b','yaw':0}},'vision')
  self.assertGreater(len(v['model']['parts']),20)
  choose_version(self.p,a['id'],v['id'])
  self.a['enabled']=False;b=bundle(self.p)
  self.assertEqual(b['props'][0]['id'],a['id'])
