import copy,importlib.util,json,sys,unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pd_actions_test',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
pkg=importlib.util.module_from_spec(spec);sys.modules['pd_actions_test']=pkg;spec.loader.exec_module(pkg)
from pd_actions_test import h3_actions as actions
from pd_actions_test.h3_bridge import SECTION_KEYS
from pd_actions_test.workspace import new_project,add_asset,add_version,choose_version,basis

def project():
 p=new_project('test');a=add_asset(p,'Mia','person','mia.png');v=add_version(p,a['id'],{'description':'Mia','geometry':{}},'vision');choose_version(p,a['id'],v['id'])
 p['rough']='Mia stays at the center.';p['duration']=2
 actor={'id':a['id'],'color':a['role_color'],'keys':[{'t':0,'pos':[0,0],'yaw':0},{'t':2,'pos':[0,0],'yaw':0}]}
 camera={'keys':[{'t':0,'pos':[0,1,5],'target':[0,1,0]},{'t':2,'pos':[0,1,5],'target':[0,1,0]}]}
 p['takes']=[{'id':'take','basis':basis(p),'layout':{'duration':2,'actors':[actor],'props':[]},'shots':{'beats':[{'t':0,'target':a['id'],'framing':'wide'},{'t':2,'target':a['id'],'framing':'wide'}]},'camera':camera,'file':{'filename':'take.mp4','subfolder':'previs-director/test','type':'output'}}];p['selected_take']='take'
 return p

def sections():return {k:('<Picture 1> Mia. <Video 1> guide.' if k=='subject_definitions' else 'No change.') for k in SECTION_KEYS}

class PromptActionsTests(unittest.TestCase):
 def test_manual_edit_is_accepted_exactly_and_not_rewritten(self):
  p=project();actions.accept_prompt(p,sections(),'llm');value=sections();value['detailed_description']='Keep the 10-degree orbit.'
  actions.edit_prompt(p,value);self.assertEqual(actions.accepted_prompt(p),value);self.assertEqual(p['h3_prompt']['origin'],'manual')
  value['summary']='mutated';self.assertNotEqual(actions.accepted_prompt(p)['summary'],'mutated')
 def test_changed_face_invalidates_prompt_even_without_rebuilding_guide(self):
  p=project();actions.accept_prompt(p,sections(),'llm');p['assets'][0].update(face_image='face.png',face_image_sha256='f'*64)
  with self.assertRaisesRegex(ValueError,'重新|current|stale'):actions.accepted_prompt(p)
  with self.assertRaises(ValueError):actions.edit_prompt(p,sections())
 def test_old_description_and_bad_picture_binding_are_rejected(self):
  p=project();actions.accept_prompt(p,sections(),'llm');p['rough']='Walk away'
  with self.assertRaises(ValueError):actions.accepted_prompt(p)
  p=project();bad=sections();bad['subject_definitions']='<Picture 2> <Video 1>'
  with self.assertRaises(ValueError):actions.accept_prompt(p,bad,'manual')
 def test_native_node_uses_accepted_prompt_without_llm(self):
  p=project();actions.accept_prompt(p,sections(),'llm')
  from pd_actions_test.h3_bridge import PDH3Inputs
  fake=type('Shared',(),{'__package__':'fake_shared','author_client':lambda *_:self.fail('LLM must not rewrite an accepted prompt')})()
  import types
  with patch('pd_actions_test.reference_media.load_reference',return_value=('image',None)),patch('pd_actions_test.h3_bridge.runtime',return_value=fake),patch.dict(sys.modules,{'folder_paths':types.SimpleNamespace(),'comfy_execution.graph_utils':types.SimpleNamespace(ExecutionBlocker=lambda _:None),'fake_shared.nodes':types.SimpleNamespace(load_reference=lambda *_:('image',))}):
   result=PDH3Inputs().write(json.dumps(p),0)
  self.assertEqual(json.loads(result['result'][0]),sections())

class SubmissionTests(unittest.TestCase):
 def graph(self,p):return {'w':{'class_type':'PDWorkspace','inputs':{'project_id':p['id']}},'prompt':{'class_type':'PDH3Inputs','inputs':{'workspace_json':['w',3]}},'decode':{'class_type':'GetVideoComponents','inputs':{'video':['w',0]}},'adapt':{'class_type':'PDPrevisH3','inputs':{'frames_24fps':['decode',0]}},'h3':{'class_type':'MiniMaxH3ReferenceToVideo','inputs':{'prompt':['prompt',0],'ref_videos.ref_video_0':['adapt',0],'length':['adapt',1],'ref_images.ref_image_0':['prompt',1]}},'save':{'class_type':'SaveVideo','inputs':{'video':['h3',0]}},'unrelated':{'class_type':'SaveVideo','inputs':{'video':['other',0]}},'other':{'class_type':'LoadVideo','inputs':{}}}
 def test_legacy_adapter_graph_remains_accepted_when_installed(self):
  p=project();actions.accept_prompt(p,sections(),'llm');graph=self.graph(p)
  graph['adapt']['class_type']='ShotPrevisH3'
  with patch.object(actions,'verify_media',return_value='fixture-sha'):
   frozen,outputs,receipt=actions.prepare_submission(p,graph,'w')
  self.assertEqual(frozen['adapt']['class_type'],'ShotPrevisH3')
  self.assertEqual(outputs,['save'])
 def test_only_owned_h3_branch_is_frozen_and_edits_cannot_change_snapshot(self):
  p=project();actions.accept_prompt(p,sections(),'llm');graph=self.graph(p)
  with patch.object(actions,'verify_media',return_value='guidehash'):
   selected,outputs,snapshot=actions.prepare_submission(p,graph,'w')
  self.assertEqual(set(selected),{'w','prompt','decode','adapt','h3','save'});self.assertEqual(outputs,['save']);self.assertEqual(selected['w']['class_type'],'PDWorkspaceSnapshot')
  frozen=json.loads(selected['w']['inputs']['snapshot_json']);p['h3_prompt']['sections']['summary']='changed'
  self.assertNotEqual(frozen['project']['h3_prompt']['sections']['summary'],'changed');self.assertEqual(snapshot['take_id'],'take')
  self.assertEqual(graph['w']['class_type'],'PDWorkspace')
 def test_disconnected_ambiguous_and_wrong_workspace_are_rejected(self):
  p=project();actions.accept_prompt(p,sections(),'llm');g=self.graph(p)
  with patch.object(actions,'verify_media',return_value='guidehash'):
   bad=copy.deepcopy(g);bad['w']['inputs']['project_id']='another'
   with self.assertRaises(ValueError):actions.prepare_submission(p,bad,'w')
   bad=copy.deepcopy(g);bad.pop('save')
   with self.assertRaises(ValueError):actions.prepare_submission(p,bad,'w')
   bad=copy.deepcopy(g);bad['h3b']=copy.deepcopy(g['h3']);bad['saveb']={'class_type':'SaveVideo','inputs':{'video':['h3b',0]}}
   with self.assertRaises(ValueError):actions.prepare_submission(p,bad,'w')
 def test_old_literal_prompt_wrong_pictures_and_external_guide_cannot_bypass_edits(self):
  p=project();actions.accept_prompt(p,sections(),'llm')
  for key,value in [('prompt','old literal prompt'),('ref_images.ref_image_0',['w',0]),('ref_images.ref_image_1',['prompt',1]),('ref_videos.ref_video_0',['other',0]),('length',294)]:
   graph=self.graph(p);graph['h3']['inputs'][key]=value
   with self.subTest(key=key),patch.object(actions,'verify_media',return_value='guidehash'):
    with self.assertRaises(ValueError):actions.prepare_submission(p,graph,'w')
 def test_preview_completion_is_not_treated_as_a_h3_movie(self):
  receipt={'id':'job','status':'queued','output_node_ids':['save'],'outputs':[]}
  history={'status':{'status_str':'success','messages':[]},'outputs':{'preview':{'images':[{'filename':'preview.mp4','type':'output'}]},'save':{'images':[{'filename':'film.mp4','subfolder':'test','type':'output'}]}}}
  actions.refresh_generation(receipt,history,[],[])
  self.assertEqual(receipt['status'],'completed');self.assertEqual([f['filename'] for f in receipt['outputs']],['film.mp4'])
 def test_cancelled_queue_item_is_recoverable_after_three_misses(self):
  job={'id':'job','status':'queued','output_node_ids':['save'],'outputs':[]}
  for _ in range(3):actions.refresh_generation(job,None,[],[])
  self.assertEqual(job['status'],'interrupted')

class SubmitRouteTests(unittest.IsolatedAsyncioTestCase):
 async def test_native_queue_receives_only_frozen_h3_branch_and_returns_receipt(self):
  import types
  from pd_actions_test import workbench_routes as routes
  p=project();actions.accept_prompt(p,sections(),'llm');stored=copy.deepcopy(p);queued=[]
  class Queue:
   def put(self,item):queued.append(item)
  server=types.SimpleNamespace(number=0,prompt_queue=Queue())
  async def validate(*_):return (True,None,['save'],{})
  def write(value):
   nonlocal stored
   stored=copy.deepcopy(value)
  with patch.dict(sys.modules,{'server':types.SimpleNamespace(PromptServer=types.SimpleNamespace(instance=server)),'execution':types.SimpleNamespace(validate_prompt=validate)}),patch.object(routes,'read',side_effect=lambda _:copy.deepcopy(stored)),patch.object(routes,'write',side_effect=write),patch.object(actions,'verify_media',return_value='guidehash'):
   response=await routes.submit_h3(p['id'],{'revision':p['revision'],'prompt':SubmissionTests().graph(p),'node_id':'w'})
  self.assertEqual(len(queued),1);self.assertEqual(queued[0][2]['w']['class_type'],'PDWorkspaceSnapshot');self.assertNotIn('unrelated',queued[0][2]);self.assertEqual(response['h3_jobs'][-1]['status'],'queued')
 async def test_revision_change_during_native_validation_prevents_queueing(self):
  import types
  from pd_actions_test import workbench_routes as routes
  p=project();actions.accept_prompt(p,sections(),'llm');stored=copy.deepcopy(p);queued=[]
  async def validate(*_):stored['revision']+=1;return (True,None,['save'],{})
  server=types.SimpleNamespace(number=0,prompt_queue=types.SimpleNamespace(put=lambda item:queued.append(item)))
  with patch.dict(sys.modules,{'server':types.SimpleNamespace(PromptServer=types.SimpleNamespace(instance=server)),'execution':types.SimpleNamespace(validate_prompt=validate)}),patch.object(routes,'read',side_effect=lambda _:copy.deepcopy(stored)),patch.object(routes,'write'),patch.object(actions,'verify_media',return_value='guidehash'):
   with self.assertRaises(ValueError):await routes.submit_h3(p['id'],{'revision':p['revision'],'prompt':SubmissionTests().graph(p),'node_id':'w'})
  self.assertEqual(queued,[])
