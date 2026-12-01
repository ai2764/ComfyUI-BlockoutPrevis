"""CPU fixtures: model-authored 3D geometry is preserved through the native bridge."""
import copy, importlib.util, json, math, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pd_dynamic_test', ROOT/'__init__.py', submodule_search_locations=[str(ROOT)])
pkg = importlib.util.module_from_spec(spec); sys.modules[spec.name] = pkg; spec.loader.exec_module(pkg)
from pd_dynamic_test.workspace import new_project, add_asset, add_version, choose_version, bundle, basis, current_take
from pd_dynamic_test.workbench_service import analyse, generate
from pd_dynamic_test.h3_bridge import h3_context


def geometry():
    return {'kind':'freeform_scene', 'parts':[
        {'shape':'box','pos':[0,6,0],'size':[12,.08,.08],'color':'#555555'},
        {'shape':'box','pos':[-3,4,0],'size':[1.8,2,1.5],'color':'#cc4455'},
        {'shape':'box','pos':[-3,5.5,0],'size':[.1,1,.1],'color':'#555555'}],
        'anchors':{'cable':[0,6,0], 'cabin':[-3,4,0]}}


def project():
    p=new_project('Elevated fixture'); p.update(rough='The cabin travels along the cable. Show the hanger above it.',duration=2)
    a=add_asset(p,'Cable exterior','scene','cable.png')
    v=add_version(p,a['id'],{'description':'A suspended cabin beneath a cable.','geometry':geometry()},'vision')
    choose_version(p,a['id'],v['id']); return p,a,v


def plan(a):
    return {'roots':[{'asset_id':a['id'],'keys':[[0,[0,0,0],[0,0,0]],[2,[0,0,0],[0,0,0]]]}],
        'motions':[{'asset_id':a['id'],'part_index':1,'keys':[[0,[-3,4,0],[0,0,0]],[2,[3,4,0],[0,0,0]]]},
                   {'asset_id':a['id'],'part_index':2,'keys':[[0,[-3,5.5,0],[0,0,0]],[2,[3,5.5,0],[0,0,0]]]}],
        'camera':{'keys':[{'t':0,'pos':[0,7,12],'target':[0,5,0]},{'t':2,'pos':[0,7,12],'target':[0,5,0]}]},
        'beats':[{'t':0,'target':a['id'],'framing':'wide'},{'t':2,'target':a['id'],'framing':'wide'}]}


class Client:
    def __init__(self,value): self.value=value; self.calls=[]
    def complete_json(self,stage,system,payload,validate,**kwargs):
        self.calls.append((stage,system,payload,kwargs))
        return {'value':validate(copy.deepcopy(self.value)), 'timing':{'seconds':.125,'fixture':True}}


class DynamicSceneTests(unittest.TestCase):
    def test_independent_prop_can_use_the_same_freeform_primitives_as_scene(self):
        p=new_project('Independent geometry');a=add_asset(p,'Vehicle','prop','vehicle.png')
        client=Client({'description':'One simple hanging cabin.','geometry':geometry()})
        result=analyse(a,client,'data:image/png;base64,fixture','Keep only the cabin and a connected support.')
        v=add_version(p,a['id'],result['value'],'vision');choose_version(p,a['id'],v['id'])
        data=bundle(p)
        self.assertEqual(data['props'],[])
        self.assertEqual(data['models'][0]['model']['parts'],geometry()['parts'])
        self.assertEqual(data['manifest'][0]['type'],'prop')

    def test_scene_analysis_does_not_silently_fall_back_to_ground_catalog(self):
        p=new_project('New 3D analysis');a=add_asset(p,'Scene','scene','scene.png')
        legacy={'version':1,'scene_id':'scene','anchors':[{'id':'wall','kind':'box','pos':[1,2],
            'size':[1,2,1],'yaw':0,'color':'#555555','evidence':'wall','cues':['wall'],
            'confidence':'medium','geometry_basis':'estimated'}]}
        with self.assertRaisesRegex(ValueError,'freeform_scene'):
            analyse(a,Client({'description':'Wrong floor catalog','geometry':legacy}),'data:image/png;base64,fixture')

    def test_root_rotation_moves_rigid_parts_and_person_parts_cannot_be_overridden(self):
        p,a,v=project()
        person=add_asset(p,'Mia','person','combined-sheet.png')
        pv=add_version(p,person['id'],{'description':'One combined character sheet','geometry':{}},'vision');choose_version(p,person['id'],pv['id'])
        value=plan(a);value['roots'].append({'asset_id':person['id'],'keys':[[0,[1,2,0],[0,0,0]],[2,[1,2,0],[0,math.pi/2,0]]]})
        take=generate(p,Client(value),{},lambda _:None)
        body,head,eye_a,eye_b,nose=take['asset']['parts'][3:]
        self.assertAlmostEqual(head['motion'][-1][1][1]-body['motion'][-1][1][1],pv['model']['parts'][1]['pos'][1]-pv['model']['parts'][0]['pos'][1])
        self.assertGreater(nose['motion'][-1][1][0],body['motion'][-1][1][0])
        value['motions'].append({'asset_id':person['id'],'part_index':0,'keys':[[0,[0,0,0],[0,0,0]],[2,[1,0,0],[0,0,0]]]})
        with self.assertRaisesRegex(ValueError,'rigid'):generate(p,Client(value),{},lambda _:None)

    def test_elevated_geometry_and_approval_remain_immutable(self):
        p,a,v=project(); original=copy.deepcopy(v)
        self.assertEqual(v['model']['parts'][0]['pos'],[0,6,0])
        self.assertEqual(bundle(p)['models'][0]['model'],v['model'])
        take=generate(p,Client(plan(a)),{},lambda _:None)
        self.assertEqual(v,original)
        self.assertEqual(take['asset']['parts'][0]['pos'],[0,6,0])
        moving=take['asset']['parts'][1]
        self.assertEqual(moving['size'],geometry()['parts'][1]['size'])
        self.assertEqual(moving['motion'][-1][1],[3,4,0])
        self.assertEqual(take['timing'],[{'seconds':.125,'fixture':True}])

    def test_scene_only_take_preserves_current_output_and_h3_motion(self):
        p,a,v=project(); take=generate(p,Client(plan(a)),{},lambda _:None)
        take['file']={'filename':'test.mp4','subfolder':'previs-director/test','type':'output'}
        p['takes'].append(take); p['selected_take']=take['id']
        self.assertIs(current_take(p),take)
        context=h3_context(p)
        self.assertEqual(context['guide_roles'],[])
        self.assertEqual(context['camera_phases'][0]['mode'],'static_camera_with_subject_motion')
        self.assertEqual(context['layout']['motion_plan']['motions'][0]['keys'][-1][1],[3,4,0])
        self.assertEqual(context['rendered_frame_facts']['frame_count'],48)
        self.assertEqual(context['references'][0]['asset_id'],a['id'])
        from pd_dynamic_test.workspace_node import capture_project
        blockers=types.ModuleType('comfy_execution.graph_utils');blockers.ExecutionBlocker=lambda v:v
        api=types.ModuleType('comfy_api.latest');api.InputImpl=types.SimpleNamespace(VideoFromFile=lambda p:('VIDEO',str(p)))
        folders=types.ModuleType('folder_paths');folders.get_output_directory=lambda:'C:/fixture-output'
        with patch.dict(sys.modules,{'comfy_execution.graph_utils':blockers,'comfy_api.latest':api,'folder_paths':folders}):
            video,asset_json,camera_json,workspace_json=capture_project(p)
        self.assertEqual(video[0],'VIDEO')
        self.assertEqual(json.loads(asset_json),take['asset'])
        self.assertEqual(json.loads(camera_json),take['camera'])
        self.assertEqual(json.loads(workspace_json)['selected_take'],take['id'])
        from pd_dynamic_test import h3_actions
        from pd_dynamic_test.h3_bridge import SECTION_KEYS
        sections={k:('<Picture 1> scene. <Video 1> moving guide.' if k=='subject_definitions' else 'Preserve the guide.') for k in SECTION_KEYS}
        h3_actions.accept_prompt(p,sections,'manual')
        graph={'w':{'class_type':'PDWorkspace','inputs':{'project_id':p['id']}},
               'prompt':{'class_type':'PDH3Inputs','inputs':{'workspace_json':['w',3]}},
               'decode':{'class_type':'GetVideoComponents','inputs':{'video':['w',0]}},
               'adapt':{'class_type':'ShotPrevisH3','inputs':{'frames_24fps':['decode',0]}},
               'h3':{'class_type':'MiniMaxH3ReferenceToVideo','inputs':{'prompt':['prompt',0],
                     'ref_images.ref_image_0':['prompt',1],'ref_videos.ref_video_0':['adapt',0],'length':['adapt',1]}},
               'save':{'class_type':'SaveVideo','inputs':{'video':['h3',0]}}}
        with patch.object(h3_actions,'verify_media',return_value='fixture-hash'):
            frozen,outputs,receipt=h3_actions.prepare_submission(p,graph,'w')
        self.assertEqual(frozen['w']['class_type'],'PDWorkspaceSnapshot')
        self.assertEqual(frozen['decode']['inputs']['video'],['w',0])
        self.assertEqual(receipt['take_id'],take['id'])
        self.assertEqual(outputs,['save'])
        p['rough']+=' Changed'; self.assertIsNone(current_take(p))

    def test_new_scene_analysis_uses_3d_contract_but_cached_legacy_stays_catalog(self):
        p=new_project('Analysis');a=add_asset(p,'Scene','scene','scene.png')
        client=Client({'description':'Suspended cabin','geometry':geometry()})
        analyse(a,client,'data:image/png;base64,fixture')
        self.assertIn('freeform_scene',client.calls[0][1])
        legacy={'version':1,'scene_id':'scene','anchors':[{'id':'wall','kind':'box','pos':[1,2],
            'size':[1,2,1],'yaw':0,'color':'#555555','evidence':'wall','cues':['wall'],
            'confidence':'medium','geometry_basis':'estimated'}]}
        v=add_version(p,a['id'],{'description':'Wall','geometry':legacy},'vision');choose_version(p,a['id'],v['id'])
        person=add_asset(p,'Mia','person','mia.png');pv=add_version(p,person['id'],{'description':'Mia','geometry':{}},'vision');choose_version(p,person['id'],pv['id'])
        old=Client({'description':'ignored','geometry':copy.deepcopy(legacy)})
        analyse(a,old,None,'Make wall taller')
        self.assertNotIn('models',bundle(p))
        self.assertIn('EXACTLY TWO',old.calls[0][1])
        self.assertEqual(v['model']['parts'][0]['pos'][1],1)

    def test_bad_motion_and_camera_are_validation_errors(self):
        p,a,v=project()
        for change in ['unknown_id','bad_index','time','nan','bad_camera','missing_root','changed_geometry']:
            bad=plan(a)
            if change=='unknown_id':bad['motions'][0]['asset_id']='invented'
            elif change=='bad_index':bad['motions'][0]['part_index']=999
            elif change=='time':bad['motions'][0]['keys'][-1][0]=3
            elif change=='nan':bad['motions'][0]['keys'][0][1][1]=float('nan')
            elif change=='bad_camera':bad['camera']['keys'][0]['pos'][1]=-1
            elif change=='missing_root':bad['roots']=[]
            else:bad['parts']=[]
            with self.subTest(change=change), self.assertRaises(ValueError):
                generate(p,Client(bad),{},lambda _:None)

    def test_camera_target_cannot_collapse_between_valid_keys(self):
        p,a,v=project();value=plan(a)
        value['camera']={'keys':[{'t':0,'pos':[0,1,0],'target':[0,1,1]},
                                 {'t':2,'pos':[0,1,0],'target':[0,1,-1]}]}
        with self.assertRaisesRegex(ValueError,'between'):
            generate(p,Client(value),{},lambda _:None)

    def test_wheel_diameters_match_the_fixed_renderer(self):
        p=new_project('Wheel fixture');a=add_asset(p,'Mechanism','scene','wheel.png')
        g=geometry();g['parts'][1].update(shape='wheel',size=[.2,1,.3])
        with self.assertRaisesRegex(ValueError,'diameter'):
            add_version(p,a['id'],{'description':'Wheel','geometry':g},'vision')

    def test_anchor_target_facts_do_not_claim_whole_scene_bounds_as_the_anchor(self):
        p,a,v=project();value=plan(a)
        for beat in value['beats']:beat['target']=a['id']+'.cabin'
        take=generate(p,Client(value),{},lambda _:None);p['takes']=[take];p['selected_take']=take['id']
        first=h3_context(p)['rendered_frame_facts']['beats'][0]
        self.assertNotIn('target_box',first)
        self.assertEqual(first['camera_target'],value['camera']['keys'][0]['target'])

    def test_analysis_cannot_add_animation_before_shot_planning(self):
        p=new_project('Static analysis');a=add_asset(p,'Scene','scene','scene.png');g=geometry()
        g['parts'][1]['motion']=[[0,[-3,4,0],[0,0,0]],[2,[3,4,0],[0,0,0]]]
        with self.assertRaisesRegex(ValueError,'analysis'):
            add_version(p,a['id'],{'description':'Cabin','geometry':g},'vision')

    def test_long_anchor_names_do_not_overwrite_each_other(self):
        p=new_project('Long names');p.update(rough='Show the cabin.',duration=2)
        a=add_asset(p,'Scene','scene','scene.png');g=geometry()
        g['anchors']={'a'*39+'x':[0,6,0],'a'*39+'y':[-3,4,0]}
        v=add_version(p,a['id'],{'description':'Cabin','geometry':g},'vision');choose_version(p,a['id'],v['id'])
        take=generate(p,Client(plan(a)),{},lambda _:None)
        self.assertEqual(len(take['asset']['anchors']),2)
        self.assertEqual(set(take['layout']['asset_bindings'][0]['anchor_names']),set(g['anchors']))

    def test_pan_tilt_is_not_physical_camera_travel(self):
        p,a,v=project();value=plan(a);value['motions']=[]
        value['camera']['keys'][1]['target']=[2,5,0]
        take=generate(p,Client(value),{},lambda _:None);p['takes']=[take];p['selected_take']=take['id']
        phase=h3_context(p)['camera_phases'][0]
        self.assertEqual(phase['mode'],'pan_tilt')
        self.assertFalse(phase['camera_position_motion'])
        self.assertTrue(phase['camera_target_motion'])

    def test_person_head_facts_respect_the_same_far_plane_as_body(self):
        p,a,v=project();person=add_asset(p,'Mia','person','combined-sheet.png')
        pv=add_version(p,person['id'],{'description':'Mia','geometry':{}},'vision');choose_version(p,person['id'],pv['id'])
        value=plan(a);value['roots'].append({'asset_id':person['id'],'keys':[[0,[0,0,20],[0,0,0]],[2,[0,0,20],[0,0,0]]]})
        value['camera']={'far':10,'keys':[{'t':0,'pos':[0,1.65,0],'target':[0,1.65,1]},{'t':2,'pos':[0,1.65,0],'target':[0,1.65,1]}]}
        take=generate(p,Client(value),{},lambda _:None);p['takes']=[take];p['selected_take']=take['id']
        row=h3_context(p)['rendered_frame_facts']['beats'][0]['people'][0]
        self.assertTrue(row['outside'])
        self.assertNotIn('head_h_pct',row)

    def test_legacy_prop_only_can_generate_without_a_person(self):
        p=new_project('Prop only');p.update(rough='Orbit the box.',duration=2)
        a=add_asset(p,'Box','prop','box.png');v=add_version(p,a['id'],{'description':'Box','geometry':{'kind':'box','size':[1,1,1],'color':'#999999'}},'vision');choose_version(p,a['id'],v['id'])
        value=plan(a);value['motions']=[]
        take=generate(p,Client(value),{},lambda _:None)
        self.assertTrue(take['report']['valid'])
        self.assertEqual(take['layout']['actors'],[])


if __name__=='__main__':unittest.main()
