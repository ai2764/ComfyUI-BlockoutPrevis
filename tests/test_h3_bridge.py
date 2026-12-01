import copy,importlib.util,sys,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pd_bridge_test',root/'__init__.py',submodule_search_locations=[str(root)])
pkg=importlib.util.module_from_spec(spec);sys.modules['pd_bridge_test']=pkg;spec.loader.exec_module(pkg)
from pd_bridge_test.workspace import new_project,add_asset,add_version,choose_version,basis
from pd_bridge_test.h3_bridge import h3_context,validate_prompt,PDH3Inputs,prompt_context
from pd_bridge_test.workspace_node import PDWorkspace

KEYS=('subject_definitions','summary','retention_analysis','detailed_description','overall_soundscape','non_diegetic_music')
class BridgeTests(unittest.TestCase):
 def test_imported_video_without_semantic_beats_reports_actionable_error(self):
  p=self.project();p['takes'][0]['shots']={'author':'imported-world-camera'}
  with self.assertRaisesRegex(ValueError,'camera beats'):h3_context(p)
 def test_face_is_an_ordered_picture_for_the_same_actor_without_rebuilding_previs(self):
  p=self.project();before=basis(p);p['assets'][0].update(face_image='mia-face.png',face_image_sha256='f'*64)
  x=h3_context(p)
  self.assertEqual(basis(p),before)
  self.assertEqual([r['image']for r in x['references']],['Mia.png','mia-face.png','Tao.png'])
  self.assertEqual([r['picture_index']for r in x['references']],[1,2,3])
  self.assertEqual(x['references'][1]['identity_for'],p['assets'][0]['id'])
  self.assertEqual(x['references'][1]['content_sha256'],'f'*64)
  self.assertEqual(x['references'][0]['purpose'],'wardrobe_and_hair')
  self.assertEqual(len(x['guide_roles']),2)
 def test_face_requires_approved_bytes_and_counts_towards_picture_limit(self):
  p=self.project();p['assets'][0]['face_image']='face.png'
  with self.assertRaises(ValueError):h3_context(p)
  p=self.project()
  for a in p['assets']:a.update(face_image='face.png',face_image_sha256='f'*64)
  for i in range(3):
   a=add_asset(p,str(i),'person','ref.png');v=add_version(p,a['id'],{'description':'observed','geometry':{}},'vision');choose_version(p,a['id'],v['id']);a.update(face_image='face.png',face_image_sha256='f'*64)
  p['takes'][0]['basis']=basis(p)
  with self.assertRaises(ValueError):h3_context(p)
 def test_external_face_changes_invalidate_native_workspace_cache(self):
  p=self.project();p['assets'][0].update(face_image='face.png',face_image_sha256='f'*64)
  with tempfile.TemporaryDirectory() as temp:
   directory=Path(temp)
   for name in ['Mia.png','Tao.png','face.png']:(directory/name).write_bytes(b'original')
   with patch('pd_bridge_test.workbench_routes.read',return_value=p),patch('pd_bridge_test.workbench_routes.image_path',side_effect=lambda name:directory/name):
    before=PDWorkspace.IS_CHANGED(p['id']);(directory/'face.png').write_bytes(b'changed');after=PDWorkspace.IS_CHANGED(p['id'])
   self.assertNotEqual(before,after)
 def test_prompt_context_omits_duplicate_catalog_but_preserves_bound_geometry(self):
  context={'layout':{'actors':[{'id':'mia','keys':[{'t':0,'pos':[1,2],'yaw':0}]}],
    'props':[{'id':'door','pos':[3,4],'size':[1,2,.2],'evidence':'yellow door'}],
    'scene_catalog':{'anchors':[{'id':'door'}]}},
    'references':[{'name':'Mia','description':'approved appearance'}],
    'rendered_frame_facts':{'beats':[{'t':0,'people':[]}]},'camera_phases':[{'mode':'hold'}]}
  original=copy.deepcopy(context);compact=prompt_context(context)
  self.assertNotIn('scene_catalog',compact['layout'])
  self.assertEqual(compact['layout']['actors'],context['layout']['actors'])
  self.assertEqual(compact['layout']['props'],context['layout']['props'])
  for key in ['references','rendered_frame_facts','camera_phases']:self.assertEqual(compact[key],context[key])
  self.assertEqual(context,original)
 def project(self):
  p=new_project('Test')
  for label in ['Mia','Tao']:
   a=add_asset(p,label,'person',label+'.png');v=add_version(p,a['id'],{'description':label+' observed clothes','geometry':{}},'vision');v['image_sha256']='0'*64;choose_version(p,a['id'],v['id'])
  p['rough']='Mia moves toward Tao';p['duration']=12
  mia,tao=p['assets']
  actors=[{'id':mia['id'],'color':mia['role_color'],'keys':[{'t':0,'pos':[0,-2],'yaw':0},{'t':3,'pos':[0,0],'yaw':0},{'t':12,'pos':[0,0],'yaw':0}]},
   {'id':tao['id'],'color':tao['role_color'],'keys':[{'t':0,'pos':[8,0],'yaw':0},{'t':12,'pos':[8,0],'yaw':0}]}]
  camera={'keys':[{'t':0,'pos':[0,1,4],'target':[0,1,-2]},{'t':6,'pos':[4,2,12],'target':[4,1,0]},
   {'t':10,'pos':[8,1.65,.8],'target':[8,1.65,0]},{'t':12,'pos':[8,1.65,.8],'target':[8,1.65,0]}]}
  beats=[{'t':0,'target':mia['id'],'framing':'wide'},{'t':6,'target':'group','framing':'wide'},
   {'t':10,'target':tao['id'],'framing':'close'},{'t':12,'target':tao['id'],'framing':'close'}]
  p['takes']=[{'id':'take','basis':basis(p),'layout':{'duration':12,'actors':actors,'props':[]},'shots':{'beats':beats},'camera':camera}];p['selected_take']='take'
  return p
 def test_order_disabled_assets_and_legal_duration(self):
  p=self.project();a=add_asset(p,'Unused','person','unused.png');a['enabled']=False;p['takes'][0]['basis']=basis(p)
  x=h3_context(p)
  self.assertEqual([r['name'] for r in x['references']],['Mia','Tao'])
  self.assertEqual(x['duration_s'],294/24)
  self.assertEqual(x['guide_roles'][0]['color'],p['assets'][0]['role_color'])
 def test_stale_take_blocks_before_inference(self):
  p=self.project();p['rough']='Changed'
  with self.assertRaises(ValueError):h3_context(p)
 def test_running_job_blocks_current_take(self):
  p=self.project();p['job']={'status':'running'}
  with self.assertRaises(ValueError):h3_context(p)
 def test_external_image_changes_invalidate_cached_node(self):
  p=self.project()
  with tempfile.TemporaryDirectory() as temp:
   directory=Path(temp)
   for a in p['assets']:(directory/a['image']).write_bytes(b'original')
   with patch('pd_bridge_test.workbench_routes.read',return_value=p),patch('pd_bridge_test.workbench_routes.image_path',side_effect=lambda name:directory/name):
    before=PDWorkspace.IS_CHANGED(p['id'])
    (directory/'Mia.png').write_bytes(b'changed')
    after=PDWorkspace.IS_CHANGED(p['id'])
   self.assertNotEqual(before,after)
 def test_unapproved_model_blocks(self):
  p=self.project();p['assets'][0]['approved_version']=None
  with self.assertRaises(ValueError):h3_context(p)
 def test_more_than_nine_pictures_blocks(self):
  p=self.project()
  for i in range(8):
   a=add_asset(p,str(i),'person','ref.png');v=add_version(p,a['id'],{'description':'observed','geometry':{}},'vision');choose_version(p,a['id'],v['id'])
  p['takes'][0]['basis']=basis(p)
  with self.assertRaises(ValueError):h3_context(p)
 def test_six_sections_and_exact_picture_video_bindings(self):
  x=h3_context(self.project());v={k:'N/A' for k in KEYS};v['subject_definitions']='<Picture 1> Mia; <Picture 2> Tao; <Video 1> guide.'
  self.assertEqual(tuple(validate_prompt(v,x)),KEYS)
  for text in ['<Picture 1> Mia. <Video 1>', '<Picture 1> <Picture 2> <Video 2>', '<Picture 1> <Picture 2> <Video 1> <Audio 1>']:
   trial=copy.deepcopy(v);trial['subject_definitions']=text
   with self.assertRaises(ValueError):validate_prompt(trial,x)
  v['extra']='unexpected'
  with self.assertRaises(ValueError):validate_prompt(v,x)
 def test_computed_opening_visibility_and_final_head_framing(self):
  p=self.project();x=h3_context(p)
  self.assertIn('rendered_frame_facts',x)
  facts=x['rendered_frame_facts'];opening=facts['beats'][0]['people']
  self.assertEqual([a['name'] for a in opening if not a['outside']],['Mia'])
  self.assertIn('occlusion',facts['method'])
  self.assertGreater(facts['beats'][-1]['people'][1]['head_h_pct'],50)
 def test_head_height_uses_sphere_silhouette_instead_of_its_near_box_corners(self):
  x=h3_context(self.project());head=x['rendered_frame_facts']['beats'][-1]['people'][1]['head_h_pct']
  # A 0.34m head at 0.8m distance subtends ~55% of a43-degree image;
  # projecting its bounding cube incorrectly reports ~69%.
  self.assertAlmostEqual(head,55.2,delta=.6)
 def test_repeated_role_names_keep_both_asset_ids(self):
  p=self.project();p['assets'][1]['label']='Mia';p['takes'][0]['basis']=basis(p);x=h3_context(p)
  self.assertIn('rendered_frame_facts',x)
  people=x['rendered_frame_facts']['beats'][0]['people']
  self.assertEqual(len(people),2);self.assertEqual(len({a['id'] for a in people}),2)
 def test_definitely_outside_landmarks_are_reported_for_close_views(self):
  p=self.project();p['takes'][0]['layout']['props']=[{'id':'blue_pillar','kind':'box','pos':[20,0],'size':[1,3,1],'yaw':0},{'id':'red_box','kind':'box','pos':[0,0],'size':[1,1,1],'yaw':0}]
  facts=h3_context(p)['rendered_frame_facts']['beats']
  self.assertIn('outside_prop_ids',facts[0])
  self.assertIn('blue_pillar',facts[0]['outside_prop_ids']);self.assertNotIn('red_box',facts[0]['outside_prop_ids'])
 def test_hold_phase_and_padding_preserve_actual_arrival(self):
  x=h3_context(self.project());self.assertIn('camera_phases',x)
  final=x['camera_phases'][-1]
  self.assertEqual(final['mode'],'hold');self.assertEqual(final['end_s'],12.25)
  self.assertEqual(final['guide_end_s'],12);self.assertEqual(x['camera_phases'][0]['mode'],'travel')
 def test_static_camera_with_moving_subject_is_not_a_frozen_composition(self):
  p=self.project();t=p['takes'][0];t['camera']['keys'][1]=dict(t['camera']['keys'][0],t=6)
  x=h3_context(p);self.assertIn('camera_phases',x)
  self.assertEqual(x['camera_phases'][0]['mode'],'static_camera_with_subject_motion')
 def test_vertical_camera_transition_does_not_crash_prompt_context(self):
  p=self.project();p['takes'][0]['camera']['keys'][0]={'t':0,'pos':[0,4,0],'target':[0,0,0]}
  p['takes'][0]['layout']['actors'][0]['keys'][0]['pos']=[0,0]
  x=h3_context(p)
  self.assertIn('rendered_frame_facts',x)
  self.assertFalse(x['rendered_frame_facts']['beats'][0]['people'][0]['outside'])
 def test_final_framing_uses_last_exported_frame_not_unrendered_endpoint(self):
  p=self.project();t=p['takes'][0]
  t['camera']['keys'][-2]=dict(t['camera']['keys'][1],t=11.98)
  x=h3_context(p);self.assertIn('last_exported_frame_s',x['rendered_frame_facts'])
  last=x['rendered_frame_facts']['beats'][-1]
  self.assertEqual(x['rendered_frame_facts']['last_exported_frame_s'],round(287/24,3))
  self.assertLess(last['people'][1].get('head_h_pct',0),10)
 def test_equivalent_yaw_is_not_subject_motion(self):
  p=self.project();t=p['takes'][0]
  for a in t['layout']['actors']:
   a['keys']=[{'t':0,'pos':[0,0],'yaw':0},{'t':3,'pos':[0,0],'yaw':360},{'t':12,'pos':[0,0],'yaw':360}]
  t['camera']['keys']=[dict(t['camera']['keys'][0],t=k) for k in [0,6,10,12]]
  self.assertEqual(h3_context(p)['camera_phases'][0]['mode'],'hold')
 def test_people_follow_baked_motion_grid_for_noninteger_frame_duration(self):
  p=self.project();p['duration']=2.1;t=p['takes'][0];t['layout']['duration']=2.1
  t['layout']['actors'][0]['keys']=[{'t':time,'pos':[x,0],'yaw':0} for time,x in [(0,0),(.4,0),(10/24,10),(.42,0),(2.1,0)]]
  t['layout']['actors'][1]['keys']=[{'t':time,'pos':[8,0],'yaw':0} for time in [0,2.1]]
  t['camera']['keys']=[{'t':time,'pos':[0,1,4],'target':[0,1,0]} for time in [0,2.1]]
  t['shots']['beats']=[{'t':time,'target':p['assets'][0]['id'],'framing':'wide'} for time in [0,10/24,2.1]];t['basis']=basis(p)
  x=h3_context(p)
  self.assertFalse(x['rendered_frame_facts']['beats'][1]['people'][0]['outside'])
  self.assertTrue(all(phase['mode']=='hold' for phase in x['camera_phases']))

if __name__=='__main__':unittest.main()
