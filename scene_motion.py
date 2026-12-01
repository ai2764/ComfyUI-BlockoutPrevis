"""Full-3D selected assets and LLM-authored motion for the fixed previs renderer.

No scene-specific geometry or trajectories live here. Coordinates are authored by
the model; validation never moves invalid geometry into a plausible position.
"""
import copy
import math
import re
if __package__:
    from .core import number, vector
else:
    from core import number, vector


SCENE_ANALYSIS_SCHEMA = '''Return {description:string,geometry:{kind:"freeform_scene",parts:[PART],anchors:{name:[x,y,z]}}}.
Describe only visible appearance and spatial evidence. Single-image scale, depth and hidden surfaces are estimates.
PART = {shape:"box"|"sphere"|"wheel",pos:[x,y,z],size:[width,height,depth],color:"#rrggbb",rotation?:[rx,ry,rz],name?:string}.
Use 1-32 simple parts and 1-12 named semantic anchors. Anchor names: lowercase ASCII letters/digits/underscores, first a letter, max 40 characters.
All positions are true THREE-dimensional part CENTERS in meters. Y is up; +Z faces the reference camera; +X is image right. Rotations are XYZ Euler radians.
Wheel is a cylinder along local X: size=[width,diameter,diameter]; its last two dimensions must be equal.
Keep observed overhead, suspended and elevated structure at its estimated height. Do not drop hanging structures to the floor, omit their supports or substitute ground-based catalog templates.
Use thin boxes for long cables/supports and simple boxes/spheres/wheels for visible machinery and cabins. Separate parts that may move independently; give parts short descriptive names.
Choose ALL coordinates and dimensions from the image and modeling directions. Do not invent unseen mechanisms or duplicate entire repeated sheet views.
No detailed meshes, floor/paving obstacles, code, textures or articulated people. The renderer supplies a floor. Bounds: finite coordinates and rotations within +/-30, positive dimensions <=30m.
Do not animate during asset analysis; the later shot planner adds motion while preserving this selected geometry.'''

PLAN_SCHEMA = '''Return ONLY {roots:[{asset_id,keys:[[t,[x,y,z],[rx,ry,rz]],...]}],motions:[{asset_id,part_index,keys:[[t,[x,y,z],[rx,ry,rz]],...]}],camera:{keys:[{t,pos:[x,y,z],target:[x,y,z]}],far?:number},beats:[{t,target,framing:"wide"|"medium"|"close"}]}.
The selected source models are immutable. Never return replacement geometry/parts, change sizes/colors/shapes, or invent asset IDs.
Supply exactly ONE root track per selected asset. Roots transform that asset's entire local coordinate system: origin translation [x,y,z], XYZ Euler rotation radians. For an unchanged scene use an identity root explicitly; independently place selected people/props using their roots. Each root track has 2-24 increasing keys from t=0 to EXACT duration.
motions is a possibly empty list of independent PART pose tracks. part_index is the zero-based index in the selected model's parts array. Part pose keys use the ORIGINAL ASSET'S LOCAL coordinates (absolute centers/XYZ rotations, not displacements). The root transform is applied AFTER this local part pose. Root motion keeps a rigid asset together; use part motion only for mechanisms/components inside a scene/prop. Never animate a person's individual parts.
For connected moving structure, author coherent tracks for ALL parts that travel together. Keep fixed supports/cables still. Choose geometry-aware travel distance and camera positions yourself from the selected models and full description; validation will not invent a route.
All tracks begin at zero and end at duration; part tracks have 2-345 keys. Coordinates and Euler angles must be finite within +/-30. Preserve suspended structures' height and requested spatial relationships.
Camera has 2-12 strictly increasing keys from t=0 to duration, world-space meters, y>0, target at least .15m away. far optional 10..300. No smoothPath. The fixed renderer smoothsteps camera position/target between keys; part poses interpolate linearly with quaternion rotation.
beats has 2-12 increasing semantic timestamps from 0 to duration; target is an allowed asset ID, asset_id.anchor_name, or group. Describe requested framing honestly. These beats annotate the authored world camera; they do not compute a new camera.
Read the ENTIRE current description; there is no previous-shot instruction to inherit. No JavaScript or code. Only the fixed renderer executes this plan.'''


def is_freeform(analysis):
    return isinstance(analysis.get('geometry'),dict) and analysis['geometry'].get('kind') == 'freeform_scene'


def validate_track(keys, duration, limit=345):
    if not isinstance(keys,list) or not 2 <= len(keys) <= limit:
        raise ValueError(f'Motion needs 2 to {limit} pose keys.')
    previous=-1
    for key in keys:
        if not isinstance(key,list) or len(key)!=3:
            raise ValueError('A pose key is [time,[x,y,z],[rx,ry,rz]].')
        number(key[0],0,duration)
        if key[0]<=previous:raise ValueError('Pose times must strictly increase.')
        previous=key[0];vector(key[1],3);vector(key[2],3)
    if keys[0][0]!=0 or keys[-1][0]!=duration:
        raise ValueError('Pose keys must start at zero and end at the requested duration.')
    return keys


def validate_model(model):
    if not isinstance(model,dict) or not isinstance(model.get('observed'),str) or not model['observed'].strip():
        raise ValueError('A 3D model needs its observed description.')
    parts=model.get('parts')
    if not isinstance(parts,list) or not 1<=len(parts)<=32:raise ValueError('Supply 1 to 32 total simple 3D parts.')
    for p in parts:
        if not isinstance(p,dict) or p.get('shape') not in ('box','sphere','wheel'):raise ValueError('Part shape must be box, sphere or wheel.')
        vector(p.get('pos'),3);vector(p.get('size'),3)
        if any(n<=0 for n in p['size']):raise ValueError('Part dimensions must be positive.')
        if p['shape']=='wheel' and abs(p['size'][1]-p['size'][2])>1e-8:raise ValueError('Wheel size is [width,diameter,diameter]; both diameters must match the fixed cylinder renderer.')
        if 'rotation' in p:vector(p['rotation'],3)
        if not re.fullmatch(r'#[a-fA-F0-9]{6}',str(p.get('color'))):raise ValueError('Part color must be #rrggbb.')
        if 'name' in p and (not isinstance(p['name'],str) or len(p['name'])>120):raise ValueError('Part name must be a short string.')
        if 'motion' in p:
            keys=p['motion']
            if not isinstance(keys,list) or not keys or not isinstance(keys[-1],list) or not keys[-1]:raise ValueError('Invalid part motion.')
            validate_track(keys,number(keys[-1][0],.001,14.3))
    anchors=model.get('anchors')
    if not isinstance(anchors,dict) or not 1<=len(anchors)<=12:raise ValueError('Supply 1 to 12 semantic 3D anchors.')
    for name,pos in anchors.items():
        if not isinstance(name,str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,39}',name):raise ValueError('Use lowercase ASCII semantic anchor names up to 40 characters.')
        vector(pos,3)
    return model


def scene_model(analysis):
    g=analysis['geometry']
    if set(g)-{'kind','parts','anchors'}:raise ValueError('Freeform scene geometry uses kind, parts and anchors only.')
    if isinstance(g.get('parts'),list) and any(isinstance(p,dict) and 'motion' in p for p in g['parts']):
        raise ValueError('Scene analysis must be static; add motion only in the later shot plan.')
    return validate_model({'observed':analysis['description'],'parts':copy.deepcopy(g.get('parts')),'anchors':copy.deepcopy(g.get('anchors'))})


def quaternion(euler):
    x,y,z=(v/2 for v in euler);a,b,c=math.cos(x),math.cos(y),math.cos(z);d,e,f=math.sin(x),math.sin(y),math.sin(z)
    return [d*b*c+a*e*f,a*e*c-d*b*f,a*b*f+d*e*c,a*b*c-d*e*f]


def multiply(a,b):
    x,y,z,w=a;X,Y,Z,W=b
    return [w*X+x*W+y*Z-z*Y,w*Y-x*Z+y*W+z*X,w*Z+x*Y-y*X+z*W,w*W-x*X-y*Y-z*Z]


def rotate(q,v):
    return multiply(multiply(q,[*v,0]),[-q[0],-q[1],-q[2],q[3]])[:3]


def euler(q):
    x,y,z,w=q
    m13=max(-1,min(1,2*(x*z+y*w)))
    if abs(m13)<.9999999:return [math.atan2(2*(x*w-y*z),1-2*(x*x+y*y)),math.asin(m13),math.atan2(2*(z*w-x*y),1-2*(y*y+z*z))]
    return [math.atan2(2*(y*z+x*w),1-2*(x*x+z*z)),math.asin(m13),0]


def sample_track(keys,t):
    end=next((i for i,k in enumerate(keys) if k[0]>t),len(keys)-1);end=max(1,end)
    a,b=keys[end-1:end+1];u=max(0,min(1,(t-a[0])/(b[0]-a[0])))
    position=[x+(y-x)*u for x,y in zip(a[1],b[1])]
    qa,qb=quaternion(a[2]),quaternion(b[2]);dot=sum(x*y for x,y in zip(qa,qb))
    if dot<0:qb=[-x for x in qb];dot=-dot
    if dot>.9995:q=[x+(y-x)*u for x,y in zip(qa,qb)];norm=math.sqrt(sum(x*x for x in q));q=[x/norm for x in q]
    else:
        theta=math.acos(max(-1,min(1,dot)));s=math.sin(theta)
        q=[(x*math.sin((1-u)*theta)+y*math.sin(u*theta))/s for x,y in zip(qa,qb)]
    return position,q


def validate_camera(camera,duration):
    if not isinstance(camera,dict) or set(camera)-{'keys','far'}:raise ValueError('Camera accepts keys and optional far only.')
    keys=camera.get('keys')
    if not isinstance(keys,list) or not 2<=len(keys)<=12:raise ValueError('Supply 2 to 12 camera keys.')
    previous=-1
    for k in keys:
        if not isinstance(k,dict):raise ValueError('Camera key must be an object.')
        number(k.get('t'),0,duration);vector(k.get('pos'),3);vector(k.get('target'),3)
        if k['t']<=previous or k['pos'][1]<=0 or math.dist(k['pos'],k['target'])<.15:
            raise ValueError('Camera times increase, height stays positive and target must be at least .15m away.')
        previous=k['t']
    if keys[0]['t']!=0 or keys[-1]['t']!=duration:raise ValueError('Camera must cover the exact clip duration.')
    for a,b in zip(keys,keys[1:]):
        # The renderer applies the same smoothstep to pos and target, so their
        # difference traverses this line segment for the entire interval.
        offset=[x-y for x,y in zip(a['target'],a['pos'])]
        finish=[x-y for x,y in zip(b['target'],b['pos'])]
        delta=[y-x for x,y in zip(offset,finish)];squared=sum(x*x for x in delta)
        u=max(0,min(1,-sum(x*y for x,y in zip(offset,delta))/squared)) if squared else 0
        if math.sqrt(sum((x+u*d)**2 for x,d in zip(offset,delta)))<.15:
            raise ValueError('Camera and target approach within .15m between keys; repair the camera path.')
    if 'far' in camera:number(camera['far'],10,300)
    return camera


def compile_plan(models,plan,duration):
    """Validate IDs and assemble only transforms on top of approved geometry."""
    number(duration,2,14.3)
    if not isinstance(plan,dict) or set(plan)!={'roots','motions','camera','beats'}:raise ValueError('Return roots, motions, camera and beats only; selected geometry is immutable.')
    sources={m['id']:m for m in models}
    roots=plan['roots'];motions=plan['motions']
    if not isinstance(roots,list) or len(roots)!=len(sources) or {r.get('asset_id') for r in roots if isinstance(r,dict)}!=set(sources):
        raise ValueError('Supply exactly one root track per selected asset ID.')
    roots={r['asset_id']:validate_track(r.get('keys'),duration,24) for r in roots}
    if not isinstance(motions,list):raise ValueError('motions must be a list.')
    tracks={}
    for row in motions:
        if not isinstance(row,dict) or row.get('asset_id') not in sources:raise ValueError('Unknown motion asset ID.')
        identifier=row['asset_id'];index=row.get('part_index');source=sources[identifier]
        if source['type']=='person':raise ValueError('Person parts stay rigid; animate the asset root instead.')
        if type(index)!=int or not 0<=index<len(source['model']['parts']):raise ValueError('Motion part_index is outside the selected model.')
        if (identifier,index) in tracks:raise ValueError('Duplicate part motion.')
        tracks[identifier,index]=validate_track(row.get('keys'),duration)
    validate_camera(plan['camera'],duration)
    targets={'group'}|set(sources)|{m['id']+'.'+name for m in models for name in m['model']['anchors']}
    beats=plan['beats']
    if not isinstance(beats,list) or not 2<=len(beats)<=12:raise ValueError('Supply 2 to 12 semantic camera beats.')
    previous=-1
    for beat in beats:
        if not isinstance(beat,dict):raise ValueError('Each beat is an object.')
        number(beat.get('t'),0,duration)
        if beat['t']<=previous or beat.get('target') not in targets or beat.get('framing') not in ('wide','medium','close'):
            raise ValueError('Camera beats need increasing times, allowed targets and wide/medium/close framing.')
        previous=beat['t']
    if beats[0]['t']!=0 or beats[-1]['t']!=duration:raise ValueError('Camera beats must cover the duration.')
    parts=[];anchors={};bindings=[]
    # Bake root transforms at the same fixed 24fps grid used for production.
    times=sorted({duration}|{i/24 for i in range(round(duration*24))})
    for ordinal,source in enumerate(models):
        identifier=source['id'];root=roots[identifier];model=source['model'];first=len(parts)
        for index,p in enumerate(model['parts']):
            local=tracks.get((identifier,index),p.get('motion'))
            keys=[]
            for t in times:
                origin,rq=sample_track(root,t)
                pos,pq=sample_track(local,t) if local else (p['pos'],quaternion(p.get('rotation',[0,0,0])))
                world=[x+y for x,y in zip(origin,rotate(rq,pos))];rotation=euler(multiply(rq,pq))
                vector(world,3);vector(rotation,3)
                keys.append([t,[round(v,8) for v in world],[round(v,8) for v in rotation]])
            compiled=copy.deepcopy(p);compiled.update(pos=keys[0][1],rotation=keys[0][2]);compiled.pop('motion',None)
            if any(k[1:]!=keys[0][1:] for k in keys[1:]):compiled['motion']=keys
            parts.append(compiled)
        origin,rq=sample_track(root,0);anchor_names={}
        for anchor_index,(name,pos) in enumerate(model['anchors'].items()):
            alias=f'a{ordinal}_{name}'
            if len(alias)>40:alias=f'a{ordinal}_k{anchor_index}'
            if alias in anchors:raise ValueError('Compiled anchor aliases must be unique.')
            anchor_names[name]=alias;anchors[alias]=[x+y for x,y in zip(origin,rotate(rq,pos))]
        bindings.append({'id':identifier,'label':source['label'],'type':source['type'],'part_start':first,'part_count':len(parts)-first,
                         'source_anchors':copy.deepcopy(model['anchors']),'root':copy.deepcopy(root),
                         'anchor_names':anchor_names,
                         'source_parts':[{k:copy.deepcopy(v) for k,v in p.items() if k!='motion'} for p in model['parts']]})
    result=validate_model({'observed':' / '.join(m['model']['observed'] for m in models),'parts':parts,'anchors':anchors})
    return result,bindings


def generate_scene(project,data,client,phase):
    from .workspace import basis,uid
    from .core import fingerprint
    models=data['models']
    if sum(len(m['model']['parts']) for m in models)>32:
        raise ValueError('Selected models exceed 32 total 3D parts. Simplify a new asset version or disable unused assets; approved geometry will not be truncated.')
    if sum(len(m['model']['anchors']) for m in models)>12:
        raise ValueError('Selected models exceed 12 total semantic anchors. Simplify a new asset version; approved anchors will not be truncated.')
    for m in models:validate_model(m['model'])
    phase('Planning 3D scene motion and camera')
    def validate(value):
        compile_plan(models,value,project['duration']);return value
    result=client.complete_json('pd_workspace_scene_motion',PLAN_SCHEMA,{'assets':models,'description':project['rough'],'duration':project['duration']},
                                validate=validate,max_tokens=4800)
    plan=result['value'];asset,bindings=compile_plan(models,plan,project['duration'])
    return {'id':uid(),'basis':basis(project),'asset_basis':fingerprint(data),
            'intent':{'description':project['rough'],'rough':project['rough'],'refinements':[],
                      'asset_versions':[(a['id'],a['selected_version']) for a in project['assets'] if a['enabled']]},
            'layout':{'version':2,'mode':'freeform_scene','duration':project['duration'],'actors':[],'props':[],
                      'asset_bindings':bindings,'motion_plan':plan},
            'shots':{'beats':copy.deepcopy(plan['beats'])},'asset':asset,'camera':copy.deepcopy(plan['camera']),
            'report':{'valid':True,'errors':[],'warnings':['Full-3D structural validation only; collisions, occlusion and semantic adherence require preview review.']},
            'timing':[result.get('timing',{})]}


def framing_context(take,roles,duration):
    """Measure exported full-3D parts, including component movement and height."""
    import itertools
    from .framing import exported_camera,project,project_sphere,same
    keys=exported_camera(take);bindings=take['layout']['asset_bindings'];beats=take['shots']['beats'];parts=take['asset']['parts']
    names={r['id']:r['name'] for r in roles};far=take['camera'].get('far',100)
    def pose(p,t):
        return sample_track(p['motion'],t) if 'motion' in p else (p['pos'],quaternion(p.get('rotation',[0,0,0])))
    def points(p,t):
        pos,q=pose(p,t)
        return [[a+b for a,b in zip(pos,rotate(q,list(offset)))] for offset in itertools.product(*[[-s/2,s/2] for s in p['size']])]
    def view(key):
        rows=[];objects=[]
        for binding in bindings:
            group=parts[binding['part_start']:binding['part_start']+binding['part_count']]
            box=project([point for p in group for point in points(p,key['t'])],key,far)
            if 'cropped' in box:box['bounds_cropped']=box.pop('cropped')
            row={'id':binding['id'],'name':binding['label'],'outside':box['outside']}
            if binding['type']=='person':
                if 'height_pct' in box:row['body_h_pct']=box['height_pct']
                center,_=pose(group[1],key['t']);head=project_sphere(center,group[1]['size'][0]/2,key,far)
                if 'height_pct' in head:row['head_h_pct']=head['height_pct']
                row['name']=names.get(row['id'],row['name']);rows.append(row)
            else:objects.append({**row,'box':box})
        return {'t':round(key['t'],3),'people':rows,'objects':objects}
    views=[]
    for beat in beats:
        key=min(keys,key=lambda k:abs(k['t']-beat['t']));row=view(key)
        row.update(requested_t=beat['t'],target=beat['target'],framing=beat['framing'],
                   camera_target=[round(v,3) for v in key['target']])
        row['outside_prop_ids']=[p['id'] for p in row['objects'] if p['outside']]
        # A semantic point does not supply an object's size, and a scene anchor
        # need not move with any particular part. Report the actual camera aim
        # rather than falsely treating the entire scene bounds as that anchor.
        target=next((p for p in row['objects'] if p['id']==beat['target']),None)
        if target:row['target_box']=target['box']
        views.append(row)
    events=[];states={}
    for key in keys:
        for person in view(key)['people']:
            if states.get(person['id'])!=person['outside'] or person['id'] not in states:
                events.append({'t':round(key['t'],3),'id':person['id'],'name':person['name'],'outside':person['outside']});states[person['id']]=person['outside']
    phases=[]
    for i,(start,end) in enumerate(zip(beats,beats[1:])):
        segment=[k for k in keys if start['t']<=k['t']<=end['t']]
        position_still=bool(segment) and all(same(k['pos'],segment[0]['pos']) for k in segment)
        target_still=bool(segment) and all(same(k['target'],segment[0]['target']) for k in segment)
        camera_still=position_still and target_still
        still=True
        for part in parts:
            if 'motion' not in part or not segment:continue
            p0,q0=pose(part,segment[0]['t'])
            for key in segment[1:]:
                p,q=pose(part,key['t'])
                if not same(p,p0) or abs(sum(a*b for a,b in zip(q,q0)))<1-1e-8:still=False;break
        mode='not_sampled' if not segment else 'hold' if camera_still and still else 'static_camera_with_subject_motion' if camera_still else 'pan_tilt' if position_still else 'travel'
        phases.append({'label':f'{start["t"]:g}-{(duration if i==len(beats)-2 else end["t"]):g}s:',
                       'start_s':start['t'],'end_s':duration if i==len(beats)-2 else end['t'],'guide_end_s':end['t'],
                       'mode':mode,'from_beat':i,'to_beat':i+1})
        phases[-1].update(camera_position_motion=not position_still,camera_target_motion=not target_still,subject_motion=not still)
        if mode=='pan_tilt':phases[-1]['camera_instruction']='Keep camera position fixed; change its aim by pan/tilt only. No physical translation.'
    moving=[]
    for binding in bindings:
        for index in range(binding['part_count']):
            p=parts[binding['part_start']+index]
            if 'motion' not in p:continue
            start,q0=pose(p,keys[0]['t']);end,q1=pose(p,keys[-1]['t'])
            moving.append({'asset_id':binding['id'],'part_index':index,'name':p.get('name','part_'+str(index)),
                           'first_exported_pos':[round(x,3) for x in start],'last_exported_pos':[round(x,3) for x in end]})
    return {'rendered_frame_facts':{'method':'Actual exported 24fps camera and full-3D transformed part bounds. Bounds are conservative, including elevated geometry and moving components; no occlusion or collision proof.',
            'frame_count':len(keys),'last_exported_frame_s':round(keys[-1]['t'],3),'beats':views,'actor_frustum_events':events,'moving_parts':moving},
            'camera_phases':phases}
