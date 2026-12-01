"""Persistent visual landmarks and deliberately minimal fixed geometry."""
import copy
import math
import re

KINDS = ('jar', 'rockery', 'tree', 'facade', 'box', 'sphere', 'car')


def validate_catalog(catalog):
    if __package__:
        from .core import number, vector
    else:
        from core import number, vector
    return _validate(catalog, number, vector)


def _validate(catalog, number, vector):
    if not isinstance(catalog, dict) or catalog.get('version') != 1:
        raise ValueError('Scene catalog version must be 1.')
    pattern = r'[a-z][a-z0-9_]{0,39}'
    if not isinstance(catalog.get('scene_id'), str) or not re.fullmatch(pattern, catalog['scene_id']):
        raise ValueError('scene_id must be lowercase ASCII.')
    items = catalog.get('anchors')
    if not isinstance(items, list) or not 1 <= len(items) <= 12:
        raise ValueError('Supply 1 to 12 scene anchors.')
    ids = set()
    for a in items:
        if not isinstance(a, dict): raise ValueError('Anchor must be an object.')
        identifier = a.get('id')
        if not isinstance(identifier, str) or not re.fullmatch(pattern, identifier) or identifier in ids or identifier == 'group':
            raise ValueError('Anchor IDs must be unique lowercase ASCII.')
        ids.add(identifier)
        if a.get('kind') not in KINDS: raise ValueError('Unsupported landmark template.')
        if not isinstance(a.get('color'), str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', a['color']):
            raise ValueError('Anchor needs #rrggbb color.')
        vector(a.get('pos'), 2); vector(a.get('size'), 3)
        for v in a['size']: number(v, .1, 30)
        number(a.get('yaw', 0), -3600, 3600)
        if a.get('confidence') not in ('high', 'medium', 'low'):
            raise ValueError('Anchor needs evidence confidence.')
        if a.get('geometry_basis') not in ('estimated', 'user_confirmed'):
            raise ValueError('Mark geometry estimated or user_confirmed.')
        if not isinstance(a.get('evidence'), str) or not a['evidence'].strip():
            raise ValueError('Anchor needs visible evidence.')
        if not isinstance(a.get('cues'), list) or not 1 <= len(a['cues']) <= 8 or not all(isinstance(c,str) and c.strip() for c in a['cues']):
            raise ValueError('Anchor needs 1 to 8 recognition cues.')
    return catalog


def bind_catalog(layout, catalog):
    validate_catalog(catalog)
    result = copy.deepcopy(layout)
    # Idempotent rebinding removes only the previous catalog-owned objects.
    old_ids = {a['id'] for a in result.get('scene_catalog', {}).get('anchors', [])}
    props = [p for p in result.get('props', []) if p['id'] not in old_ids]
    occupied = {a['id'] for a in result['actors']} | {p['id'] for p in props}
    if occupied & {a['id'] for a in catalog['anchors']}:
        raise ValueError('Scene anchor ID conflicts with an actor or independent prop.')
    result['props'] = props + copy.deepcopy(catalog['anchors'])
    result['scene_catalog'] = copy.deepcopy(catalog)
    return result


def landmark_parts(anchor):
    """Local coordinates. Bounds stay inside the catalog's conservative box."""
    w,h,d = anchor['size']; color=anchor['color']; parts=[]
    def add(shape, pos, size, tint=color, rotation=None):
        p={'shape':shape,'pos':pos,'size':size,'color':tint}
        if rotation: p['rotation']=rotation
        parts.append(p)
    kind=anchor['kind']
    if kind=='jar':
        # Hollow polygon rings, no opaque sphere or cap across the mouth.
        for y,r in ((.08,.30),(.27,.44),(.49,.46),(.70,.40),(.88,.38)):
            for i in range(16):
                a=2*math.pi*i/16
                add('box',[math.sin(a)*w*r,h*y,math.cos(a)*d*r],
                    [w*.20,h*.23,d*.065],rotation=[0,a,0])
        add('box',[0,h*.025,0],[w*.48,h*.05,d*.48])
    elif kind=='rockery':
        # Asymmetric frame with a genuinely empty central window.
        for pos,size in (([-.30,.40,0],[.25,.8,.6]),([.28,.38,0],[.25,.76,.7]),
                         ([0,.08,0],[.8,.16,.8]),([0,.76,0],[.75,.16,.65]),
                         ([-.12,.91,.02],[.32,.18,.4])):
            add('box',[pos[0]*w,pos[1]*h,pos[2]*d],[size[0]*w,size[1]*h,size[2]*d])
    elif kind=='tree':
        add('box',[0,h*.3,0],[w*.10,h*.6,d*.10],'#66503c')
        for x,y,z,s in ((-.15,.72,0,.65),(.18,.75,.1,.6),(0,.86,-.15,.5)):
            add('sphere',[x*w,y*h,z*d],[w*s,h*.28,d*s])
    elif kind=='facade':
        # Canonical three-door facade; not a reconstruction of unseen rooms.
        add('box',[0,h*.42,-d*.18],[w,h*.84,d*.25])
        add('box',[0,h*.92,0],[w,h*.16,d],'#4a4b4d')
        for x in (-.30,0,.30):
            add('box',[x*w,h*.34,-d*.04],[w*.20,h*.65,d*.04],'#342c25')
    else:
        add('box',[0,h/2,0],[w,h,d])
    return parts
