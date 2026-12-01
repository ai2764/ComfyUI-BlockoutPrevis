import copy
import unittest
import test_core
from anchors import validate_catalog, bind_catalog, landmark_parts
from core import fingerprint, compile_asset, validate_layout


def catalog():
    return {'version':1,'scene_id':'courtyard','anchors':[{
        'id':'jar','kind':'jar','color':'#50372b','pos':[4,3],
        'size':[1,1.2,1],'yaw':0,'evidence':'visible open brown jar',
        'cues':['open rim','round belly'],'confidence':'high',
        'geometry_basis':'estimated'}]}


class AnchorTests(unittest.TestCase):
    def test_duplicate_ids_rejected(self):
        c=catalog(); c['anchors']*=2
        with self.assertRaises(ValueError): validate_catalog(c)

    def test_bind_keeps_scene_identity_and_invalidates_hash(self):
        fixture=test_core.CoreRegressionTests(); fixture.setUp(); original=copy.deepcopy(fixture.layout)
        bound=bind_catalog(original,catalog())
        self.assertNotEqual(fingerprint(bound),fingerprint(original))
        self.assertEqual(original,fixture.layout)
        self.assertEqual(bound['scene_catalog']['scene_id'],'courtyard')
        self.assertGreater(len(compile_asset(bound)['parts']),10)

    def test_conflicting_id_rejected(self):
        fixture=test_core.CoreRegressionTests(); fixture.setUp(); c=catalog()
        c['anchors'][0]['id']=fixture.layout['actors'][0]['id']
        with self.assertRaises(ValueError): bind_catalog(fixture.layout,c)

    def test_rebinding_is_idempotent_and_stale_geometry_rejected(self):
        fixture=test_core.CoreRegressionTests(); fixture.setUp(); c=catalog()
        bound=bind_catalog(fixture.layout,c)
        self.assertEqual(bound,bind_catalog(bound,c))
        bound['props'][-1]['pos'][0]+=1
        with self.assertRaisesRegex(ValueError,'disagree'): validate_layout(bound)

    def test_jar_has_open_rim(self):
        parts=landmark_parts(catalog()['anchors'][0])
        upper=[p for p in parts if p['pos'][1]>.95]
        self.assertGreater(len(upper),8)
        # No solid cap occupies the center of the rim.
        self.assertTrue(all(abs(p['pos'][0])+abs(p['pos'][2])>.2 for p in upper))

    def test_rockery_contains_visible_void(self):
        c=catalog()['anchors'][0]; c['kind']='rockery'
        parts=landmark_parts(c)
        self.assertGreaterEqual(len(parts),5)
        self.assertFalse(any(abs(p['pos'][0])<.1 and .3<p['pos'][1]<.8 for p in parts))
