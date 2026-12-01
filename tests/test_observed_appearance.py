"""Appearance comes from the image; proxy omissions are not H3 exclusions."""
import copy,importlib.util,json,sys,tempfile,types,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pd_appearance_test',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
pkg=importlib.util.module_from_spec(spec);sys.modules[spec.name]=pkg;spec.loader.exec_module(pkg)
from pd_appearance_test.workspace import new_project,add_asset,add_version,choose_version
from pd_appearance_test.workbench_service import analyse,generate
from pd_appearance_test.h3_bridge import PDH3Inputs,SECTION_KEYS,prompt_context

OBSERVED='A weathered rust-red cable car has glazed windows, warm interior lights and metal suspension hardware above a dense misty city of apartment blocks and blue-lit towers.'
GEOMETRY={'kind':'suspended_vehicle','cab_size':[1.8,2,1.6],'hanger_drop':1.1,'wheel_radius':.22,'wheel_width':.18,'wheelbase':1.25,
          'cable':{'span_length':14,'rise':1.5,'heading':25},'clearance':2.2,'cabin_color':'#a8322a','background':[]}
PLAN={'u_keys':[{'t':0,'u':.1},{'t':8,'u':.9}], 'beats':[{'t':0,'target':'cabin','angle':90,'elevation':10,'framing':'medium'},{'t':8,'target':'carriage','angle':90,'elevation':25,'framing':'close'}]}

class Client:
 def __init__(self,value):self.value=value;self.calls=[]
 def complete_json(self,stage,system,payload,validate,**kwargs):
  self.calls.append((stage,system,copy.deepcopy(payload),kwargs))
  return {'value':validate(copy.deepcopy(self.value)),'timing':{'fixture':True}}

class ObservedAppearanceTests(unittest.TestCase):
 def test_freeform_writer_keeps_motion_and_framing_without_duplicate_proxy_data(self):
  roots=[{'asset_id':'car','keys':[[0,[0,2,-4],[0,0,0]],[8,[0,2,4],[0,0,0]]]}]
  motions=[{'asset_id':'car','part_index':1,'keys':[[0,[0,2,0],[0,0,0]],[8,[0,2,0],[0,0,1]]]}]
  box={'outside':False,'height_pct':45,'box':[.2,.2,.8,.7],'cropped':False}
  context={'layout':{'version':2,'mode':'freeform_scene','duration':8,'actors':[],'props':[],
    'asset_bindings':[{'id':'car','label':'Vehicle','type':'prop','root':roots[0]['keys'],
      'source_anchors':{'top':[0,3,0]},'source_parts':[{'name':'cabin','pos':[0,1,0],'size':[2,2,1],'color':'#aa0000'}]*24}],
    'motion_plan':{'roots':roots,'motions':motions,'camera':{'keys':[{'t':0,'pos':[0,4,8],'target':[0,4,0]}]},'beats':[{'t':0,'target':'car','framing':'wide'}]}},
    'references':[{'asset_id':'car','description':OBSERVED}],
    'rendered_frame_facts':{'method':'Measured bounds','beats':[{'t':0,'target':'car','target_box':box,'objects':[{'id':'car','box':box},{'id':'scene','outside':False}]}]},
    'camera_phases':[{'mode':'travel','start_s':0,'end_s':8}]}
  original=copy.deepcopy(context);compact=prompt_context(context)
  self.assertEqual(compact['references'],context['references'])
  self.assertEqual(compact['camera_phases'],context['camera_phases'])
  self.assertEqual(compact['layout']['asset_bindings'][0]['root'],roots[0]['keys'])
  self.assertEqual(compact['layout']['motion_plan']['motions'],motions)
  self.assertEqual(compact['layout']['asset_bindings'][0]['part_names'][1],'cabin')
  self.assertNotIn('source_parts',compact['layout']['asset_bindings'][0])
  self.assertEqual(compact['rendered_frame_facts']['beats'][0]['target_box'],box)
  self.assertEqual(compact['rendered_frame_facts']['beats'][0]['objects'],[{'id':'scene','outside':False}])
  self.assertLess(len(json.dumps(compact)),len(json.dumps(context))*.65)
  self.assertEqual(context,original)

 def test_template_prompt_payload_compacts_only_duplicate_layout_geometry(self):
  context={'layout':{'version':2,'mode':'suspended_vehicle','authoring_mode':'suspended_vehicle_template_v1','duration':8,
                     'template_plan':PLAN,'asset_bindings':[{'source_parts':[{'color':'#a8322a'}]}],'rig_parameters':GEOMETRY,'actors':[],'props':[]},
           'references':[{'description':OBSERVED,'image':'scene.png'}],
           'rendered_frame_facts':{'moving_parts':['cabin'],'beats':[{'t':0,'target':'cabin'}]},
           'camera_phases':[{'mode':'travel','start_s':0,'end_s':8}], 'take_id':'same-take'}
  original=copy.deepcopy(context);compact=prompt_context(context)
  self.assertEqual(set(compact['layout']),{'version','mode','authoring_mode','duration','template_plan'})
  for key in ['references','rendered_frame_facts','camera_phases','take_id']:self.assertEqual(compact[key],context[key])
  self.assertEqual(context,original)
  context['layout']['mode']='freeform_scene'
  self.assertIn('rig_parameters',prompt_context(context)['layout'])
  self.assertIn('asset_bindings',prompt_context(context)['layout'])

 def test_scene_analysis_scopes_omission_to_proxy_and_keeps_observed_city(self):
  p=new_project('Appearance');a=add_asset(p,'Cable exterior','scene','scene.png')
  client=Client({'description':OBSERVED,'geometry':GEOMETRY})
  result=analyse(a,client,'data:image/png;base64,fixture','Use the connected cable-car template. Omit city blocks from the proxy.')
  system=client.calls[0][1];payload=client.calls[0][2]
  self.assertIn('description records the source image',system)
  self.assertIn('Modeling directions constrain geometry only',system)
  self.assertNotIn('explicitly call the model a template approximation',system)
  self.assertEqual(payload['field_contract']['description'],'observed_source_appearance')
  self.assertEqual(payload['field_contract']['geometry'],'proxy_only')
  self.assertEqual(result['value']['description'],OBSERVED)
  self.assertEqual(result['value']['geometry']['background'],[])

 def test_cached_proxy_retry_preserves_actual_observation_verbatim(self):
  p=new_project('Cached appearance');a=add_asset(p,'Cable exterior','scene','scene.png')
  version=add_version(p,a['id'],{'description':OBSERVED,'geometry':GEOMETRY},'vision');choose_version(p,a['id'],version['id'])
  client=Client({'description':'A plain red template box with no city.','geometry':GEOMETRY})
  result=analyse(a,client,None,'Keep no background proxy blocks.')
  self.assertEqual(result['value']['description'],OBSERVED)
  self.assertIsNone(client.calls[0][3]['image_url'])
  self.assertIn('observed source description verbatim',client.calls[0][1])

 def test_h3_writer_receives_image_appearance_authority_without_proxy_exclusions(self):
  p=new_project('H3 appearance');p.update(duration=8,rough='Follow the cable car, then rise toward the wheel mechanism.')
  a=add_asset(p,'Cable exterior','scene','scene.png');v=add_version(p,a['id'],{'description':OBSERVED,'geometry':GEOMETRY},'vision');choose_version(p,a['id'],v['id'])
  take=generate(p,Client(PLAN),{},lambda _:None);p['takes']=[take];p['selected_take']=take['id']
  sections={k:('<Picture 1> source appearance. <Video 1> motion.'if k=='subject_definitions'else'Follow the guide.')for k in SECTION_KEYS}
  client=Client(sections);shared=types.SimpleNamespace(__package__='appearance_shared',author_client=lambda _:client)
  rule=types.SimpleNamespace(text='Base writing rules.',manifest=lambda:{'fixture':True})
  with tempfile.TemporaryDirectory() as output,patch('pd_appearance_test.reference_media.load_reference',return_value=('approved-picture',None)),patch('pd_appearance_test.h3_bridge.runtime',return_value=shared),patch.dict(sys.modules,{
      'appearance_shared.nodes':types.SimpleNamespace(load_reference=lambda *_:('approved-picture',None)),
      'appearance_shared.authoring_skill':types.SimpleNamespace(load_rule_bundle=lambda _:rule),
      'folder_paths':types.SimpleNamespace(get_output_directory=lambda:output),
      'comfy_execution.graph_utils':types.SimpleNamespace(ExecutionBlocker=lambda _:None)}):
   PDH3Inputs().write(json.dumps(p),0,native=False)
  system=client.calls[0][1];context=client.calls[0][2]
  self.assertIn('Proxy omitted geometry is not a negative appearance constraint',system)
  self.assertIn('Do not transcribe numeric camera angle/elevation',system)
  self.assertIn('Do not quote proxy hex colors',system)
  self.assertIn('at most 550 English words',system)
  for phrase in ['detailed_description <=180','subject_definitions <=100','summary <=40','retention_analysis <=120','overall_soundscape <=40','non_diegetic_music must be N/A']:
   self.assertIn(phrase,system)
  self.assertEqual(context['references'][0]['description'],OBSERVED)
  self.assertNotIn('rig_parameters',context['layout'])
  self.assertNotIn('asset_bindings',context['layout'])
  self.assertEqual(context['layout']['template_plan'],PLAN)
  # Prompt-only compaction must not compact the frozen workspace/VIDEO source.
  from pd_appearance_test import h3_actions
  h3_actions.accept_prompt(p,sections,'manual')
  graph={'w':{'class_type':'PDWorkspace','inputs':{'project_id':p['id']}},'prompt':{'class_type':'PDH3Inputs','inputs':{'workspace_json':['w',3]}},
         'decode':{'class_type':'GetVideoComponents','inputs':{'video':['w',0]}},'adapt':{'class_type':'ShotPrevisH3','inputs':{'frames_24fps':['decode',0]}},
         'h3':{'class_type':'MiniMaxH3ReferenceToVideo','inputs':{'prompt':['prompt',0],'ref_images.ref_image_0':['prompt',1],'ref_videos.ref_video_0':['adapt',0],'length':['adapt',1]}},
         'save':{'class_type':'SaveVideo','inputs':{'video':['h3',0]}}}
  with patch.object(h3_actions,'verify_media',return_value='unchanged-guide'):
   frozen,outputs,receipt=h3_actions.prepare_submission(p,graph,'w')
  snapshot=json.loads(frozen['w']['inputs']['snapshot_json'])['project']
  self.assertEqual(snapshot['takes'][0]['layout']['rig_parameters'],GEOMETRY)
  self.assertEqual(frozen['decode']['inputs']['video'],['w',0])
  self.assertEqual(receipt['take_id'],take['id'])

if __name__=='__main__':unittest.main()
