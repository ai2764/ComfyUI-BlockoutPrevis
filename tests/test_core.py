import json
import math
import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import check_layout, compile_asset, compile_camera, fingerprint


class CoreRegressionTests(unittest.TestCase):
    def test_custom_person_width_is_used_for_collision_clearance(self):
        self.layout['props']=[]
        for index,a in enumerate(self.layout['actors']):
            for key in a['keys']:key['pos']=[index*.6,0]
        self.layout['actors'][0]['person_geometry']={'size':[.8,2.7,.5],'head_size':.5}
        self.assertFalse(check_layout(self.layout)['valid'])
    def test_custom_person_is_baked_into_motion_and_camera_head_target(self):
        a=self.layout['actors'][0];a['person_geometry']={'size':[.8,2.7,.5],'head_size':.5}
        for key in a['keys']:key['pos']=[0,0];key['yaw']=90
        self.layout['actors']=[a];self.layout['props']=[]
        parts=compile_asset(self.layout)['parts']
        self.assertEqual(parts[0]['size'],[.8,2.2,.5])
        self.assertEqual(parts[1]['motion'][0][1][1],2.45)
        self.assertGreater(parts[4]['motion'][0][1][0],parts[1]['motion'][0][1][0])
        shots={'layout_hash':fingerprint(self.layout),'beats':[{'t':t,'target':a['id'],'framing':'close','angle':0,'elevation':0} for t in [0,10]]}
        camera,report=compile_camera(self.layout,shots)
        self.assertTrue(report['valid']);self.assertAlmostEqual(camera['keys'][0]['target'][1],2.45)
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.layout = json.loads((root/"examples/layout.json").read_text())
        self.shots = json.loads((root/"examples/shots.json").read_text())

    def test_continuous_crossing_between_keys(self):
        for actor in self.layout["actors"]:
            for key in actor["keys"]:
                key["pos"][1] = 0
        self.assertFalse(check_layout(self.layout)["valid"])

    def test_safe_parallel_pass(self):
        self.assertTrue(check_layout(self.layout)["valid"])

    def test_continuous_obstacle_crossing(self):
        self.layout["props"] = [{"id":"pillar","kind":"box","pos":[0,-.5],
                                 "size":[.3,3,.3],"color":"#aaaaaa"}]
        self.assertTrue(any("pillar" in e for e in check_layout(self.layout)["errors"]))

    def test_stale_camera_is_rejected(self):
        self.layout["actors"][0]["keys"][0]["pos"][0] += .1
        with self.assertRaisesRegex(ValueError,"Layout changed"):
            compile_camera(self.layout,self.shots)

    def test_face_marks_rotate_with_body(self):
        actor=self.layout["actors"][0]
        for key in actor["keys"]:
            key["yaw"]=90
        parts=compile_asset(self.layout)["parts"]
        head,nose=parts[1]["motion"][0][1],parts[4]["motion"][0][1]
        self.assertGreater(nose[0],head[0])
        self.assertAlmostEqual(nose[2],head[2])

    def test_camera_compile_has_fixed_time_samples(self):
        camera,report=compile_camera(self.layout,self.shots)
        self.assertTrue(report["valid"])
        self.assertEqual(len(camera["keys"]),241)
        self.assertEqual(camera["keys"][-1]["t"],10)

    def test_camera_collision_blocks_render(self):
        camera,_=compile_camera(self.layout,self.shots)
        x,y,z=camera["keys"][0]["pos"]
        self.layout["props"]=[{"id":"wall","kind":"box","pos":[x,z],
                              "size":[1,y+1,1],"color":"#aaaaaa"}]
        self.shots["layout_hash"]=fingerprint(self.layout)
        _,report=compile_camera(self.layout,self.shots)
        self.assertFalse(report["valid"])

    def group_camera(self, framing, angle=0, elevation=0):
        self.layout['props'] = []
        for actor, x in zip(self.layout['actors'], [-1.5, 1.5]):
            actor['keys'] = [{'t': t, 'pos': [x, 0], 'yaw': 35} for t in [0, 10]]
        shots = {'layout_hash': fingerprint(self.layout), 'beats': [
            {'t': t, 'target': 'group', 'framing': framing,
             'angle': angle, 'elevation': elevation} for t in [0, 10]]}
        return compile_camera(self.layout, shots)[0]['keys'][0]

    def test_group_wide_uses_horizontal_fov_for_pair_width(self):
        key = self.group_camera('wide')
        # A compact pair fits at the same padded distance as a full figure.
        self.assertAlmostEqual(math.dist(key['pos'], key['target']),
                               2.2 / (2 * math.tan(math.radians(21.5))) * 1.1)

    def test_group_close_changes_aim_height_and_distance(self):
        wide = self.group_camera('wide', angle=90)
        close = self.group_camera('close', angle=90)
        self.assertEqual(close['target'][1], 1.65)
        self.assertLess(math.dist(close['pos'], close['target']),
                        math.dist(wide['pos'], wide['target']))

    def test_group_wide_fits_rotated_actors_at_oblique_views(self):
        for angle, elevation in [(0, 0), (45, 30), (90, -10), (160, 50)]:
            key = self.group_camera('wide', angle, elevation)
            a, e = math.radians(angle), math.radians(elevation)
            outward = [math.sin(a)*math.cos(e), math.sin(e), math.cos(a)*math.cos(e)]
            right = [math.cos(a), 0, -math.sin(a)]
            up = [-math.sin(a)*math.sin(e), math.cos(e), -math.cos(a)*math.sin(e)]
            distance = math.dist(key['pos'], key['target'])
            for actor in self.layout['actors']:
                from core import transform_point
                for x, y, z in itertools.product([-.21, .21], [0, 1.82], [-.24, .24]):
                    world = transform_point([x, y, z], actor['keys'][0]['pos'], 35)
                    q = [v-t for v, t in zip(world, key['target'])]
                    depth = distance - sum(v*b for v, b in zip(q, outward))
                    self.assertGreater(depth, .035)
                    self.assertLess(abs(sum(v*b for v,b in zip(q, right))), depth*math.tan(math.radians(21.5))*640/360)
                    self.assertLess(abs(sum(v*b for v,b in zip(q, up))), depth*math.tan(math.radians(21.5)))

    def test_group_turn_keeps_full_figures_between_fitted_endpoints(self):
        self.group_camera('wide')
        shots = {'layout_hash': fingerprint(self.layout), 'beats': [
            {'t': t, 'target': 'group', 'framing': 'wide', 'angle': a, 'elevation': 0}
            for t,a in [(0,0),(10,90)]]}
        camera, report = compile_camera(self.layout, shots)
        self.assertTrue(report['valid'])
        for key in camera['keys']:
            distance = math.dist(key['pos'], key['target'])
            outward = [(v-t)/distance for v,t in zip(key['pos'], key['target'])]
            right = [outward[2],0,-outward[0]]
            for actor in self.layout['actors']:
                from core import transform_point
                for x,y,z in itertools.product([-.21,.21],[0,1.82],[-.24,.24]):
                    point = transform_point([x,y,z], actor['keys'][0]['pos'],35)
                    q = [v-t for v,t in zip(point,key['target'])]
                    depth = distance-sum(v*b for v,b in zip(q,outward))
                    self.assertLess(abs(q[1]),depth*math.tan(math.radians(21.5)),str(key['t']))
                    self.assertLess(abs(sum(v*b for v,b in zip(q,right))),depth*math.tan(math.radians(21.5))*640/360,str(key['t']))

    def test_opposite_group_views_require_intermediate_beat(self):
        self.group_camera('wide')
        shots = {'layout_hash': fingerprint(self.layout), 'beats': [
            {'t': t, 'target': 'group', 'framing': 'wide', 'angle': a, 'elevation': 0}
            for t,a in [(0,0),(10,180)]]}
        with self.assertRaisesRegex(ValueError, 'intermediate'):
            compile_camera(self.layout, shots)


if __name__=="__main__":
    unittest.main()
