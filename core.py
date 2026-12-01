"""Versioned staging plans and deterministic geometry/camera compilation."""
import hashlib
import json
import math
import re

VERSION = 1
PALETTE = ("#ed518c", "#35cfd5", "#f0bd45", "#9271db", "#71b16d", "#d9814a")


def number(value, low=-30, high=30):
    if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high:
        raise ValueError(f"Expected a finite number in [{low}, {high}].")
    return value


def vector(value, length):
    if not isinstance(value, list) or len(value) != length:
        raise ValueError(f"Expected an array of {length} coordinates.")
    for component in value:
        number(component)
    return value


def fingerprint(layout):
    return hashlib.sha256(json.dumps(layout, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_layout(layout):
    if not isinstance(layout, dict):
        raise ValueError("Layout must be a JSON object.")
    if layout.get("version") != VERSION:
        raise ValueError("Layout version must be 1.")
    duration = number(layout.get("duration"), 2, 14.3)
    actors, props = layout.get("actors"), layout.get("props", [])
    if not isinstance(actors, list) or not 1 <= len(actors) <= 12:
        raise ValueError("Supply 1 to 12 actors.")
    if not isinstance(props, list) or len(props) > 24:
        raise ValueError("Supply at most 24 props.")
    ids, colors = set(), set()
    for item in actors + props:
        if not isinstance(item, dict):
            raise ValueError("Actors and props must be objects.")
        identifier = item.get("id")
        if not isinstance(identifier, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", identifier) or identifier in ids or identifier == "group":
            raise ValueError("Use unique lowercase IDs. group is reserved.")
        ids.add(identifier)
        color = item.get("color")
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("Every object needs a #rrggbb color.")
    for actor in actors:
        color = actor["color"].lower()
        if color in colors:
            raise ValueError("Each actor needs a distinct role color.")
        colors.add(color)
        number(actor.get("radius", .26), .26, 5)
        person_geometry(actor.get('person_geometry', {}))
        keys = actor.get("keys")
        if not isinstance(keys, list) or not 2 <= len(keys) <= 24:
            raise ValueError("Each actor needs 2 to 24 route keys.")
        previous = -1
        for key in keys:
            if not isinstance(key, dict):
                raise ValueError("Route keys must be objects.")
            number(key.get("t"), 0, duration)
            if key["t"] <= previous:
                raise ValueError("Route times must strictly increase.")
            previous = key["t"]
            vector(key.get("pos"), 2)
            number(key.get("yaw"), -3600, 3600)
        if keys[0]["t"] != 0 or keys[-1]["t"] != duration:
            raise ValueError("Routes must start at zero and end at duration.")
    for prop in props:
        if prop.get("kind") not in ("box", "sphere", "car", "jar", "rockery", "tree", "facade"):
            raise ValueError("Unsupported prop template.")
        vector(prop.get("pos"), 2)
        vector(prop.get("size"), 3)
        for dimension in prop["size"]:
            number(dimension, .02, 30)
        number(prop.get("yaw", 0), -3600, 3600)
    if "scene_catalog" in layout:
        if __package__:
            from .anchors import validate_catalog
        else:
            from anchors import validate_catalog
        validate_catalog(layout["scene_catalog"])
        for anchor in layout["scene_catalog"]["anchors"]:
            if next((p for p in props if p["id"] == anchor["id"]), None) != anchor:
                raise ValueError("Scene catalog and layout props disagree. Rebind the scene.")
    return layout


def pose(actor, time):
    keys = actor["keys"]
    for a, b in zip(keys, keys[1:]):
        if time <= b["t"]:
            u = max(0, min(1, (time - a["t"]) / (b["t"] - a["t"])))
            pos = [x + (y - x) * u for x, y in zip(a["pos"], b["pos"])]
            turn = (b["yaw"] - a["yaw"] + 180) % 360 - 180
            return pos, a["yaw"] + turn * u
    return keys[-1]["pos"], keys[-1]["yaw"]


def segment_box(a, b, low, high):
    """Closed segment / axis-aligned box intersection, including boundary contact."""
    start, end = 0.0, 1.0
    for origin, target, minimum, maximum in zip(a, b, low, high):
        delta = target - origin
        if abs(delta) < 1e-10:
            if not minimum <= origin <= maximum:
                return False
            continue
        u, v = sorted(((minimum - origin) / delta, (maximum - origin) / delta))
        start, end = max(start, u), min(end, v)
        if start > end:
            return False
    return True


def local_xz(point, prop):
    angle = math.radians(prop.get("yaw", 0))
    x, z = point[0] - prop["pos"][0], point[-1] - prop["pos"][1]
    return [x * math.cos(angle) - z * math.sin(angle),
            x * math.sin(angle) + z * math.cos(angle)]


def prop_hit(a, b, prop, clearance=0):
    width, height, depth = prop["size"]
    pa, pb = local_xz(a, prop), local_xz(b, prop)
    if len(a) == 3:
        pa, pb = [pa[0], a[1], pa[1]], [pb[0], b[1], pb[1]]
        return segment_box(pa, pb, [-width/2-clearance, -clearance, -depth/2-clearance],
                           [width/2+clearance, height+clearance, depth/2+clearance])
    return segment_box(pa, pb, [-width/2-clearance, -depth/2-clearance],
                       [width/2+clearance, depth/2+clearance])


def check_layout(layout):
    validate_layout(layout)
    errors, warnings = [], []
    actors = layout["actors"]
    for index, actor in enumerate(actors):
        for other in actors[index + 1:]:
            times = sorted({k["t"] for item in (actor, other) for k in item["keys"]})
            closest = float("inf")
            for t0, t1 in zip(times, times[1:]):
                p0, p1 = pose(actor, t0)[0], pose(actor, t1)[0]
                q0, q1 = pose(other, t0)[0], pose(other, t1)[0]
                relative = [p-q for p,q in zip(p0,q0)]
                velocity = [(p-q)-a for p,q,a in zip(p1,q1,relative)]
                speed = sum(v*v for v in velocity)
                u = max(0, min(1, -sum(p*v for p,v in zip(relative,velocity))/speed)) if speed else 0
                closest = min(closest, math.hypot(*(p+u*v for p,v in zip(relative,velocity))))
            required = actor_radius(actor) + actor_radius(other)
            if closest < required:
                errors.append(f"{actor['id']} / {other['id']} center spacing {closest:.3f} m < {required:.3f} m.")
        for a, b in zip(actor["keys"], actor["keys"][1:]):
            for prop in layout.get("props", []):
                if prop_hit(a["pos"], b["pos"], prop, actor_radius(actor)):
                    errors.append(f"{actor['id']} crosses {prop['id']} between {a['t']} and {b['t']} seconds.")
            dx, dz = (b["pos"][i]-a["pos"][i] for i in range(2))
            if math.hypot(dx, dz) > .1:
                facing = math.degrees(math.atan2(dx, dz))
                if abs((a["yaw"] - facing + 180) % 360 - 180) > 60:
                    warnings.append(f"{actor['id']} facing differs from travel after {a['t']} s.")
    return {"valid": not errors, "errors": sorted(set(errors)), "warnings": sorted(set(warnings))}


def person_geometry(value=None):
    value = {} if value is None else value
    if not isinstance(value, dict) or set(value) - {'size', 'head_size'}:
        raise ValueError('Person geometry supports only size:[width,total_height,depth] and head_size (diameter).')
    size = value.get('size', [.42, 1.82, .30])
    vector(size, 3)
    size = list(size)
    for dimension, low, high in zip(size, [.1,.3,.1], [3, 6, 3]):
        number(dimension, low, high)
    head = number(value.get('head_size', .34), .08, 2.5)
    if head >= size[1] * .9:
        raise ValueError('The head must leave room for a body below it.')
    return {'size': size, 'head_size': head}


def person_parts(color, geometry=None):
    parts = [
        {"shape": "box", "pos": [0, .74, 0], "size": [.42, 1.48, .30], "color": color},
        {"shape": "sphere", "pos": [0, 1.65, 0], "size": [.34, .34, .34], "color": color},
        *[{"shape": "sphere", "pos": [x, 1.69, .16], "size": [.045, .045, .035], "color": "#172434"} for x in (-.065, .065)],
        {"shape": "sphere", "pos": [0, 1.625, .19], "size": [.055, .06, .09], "color": "#172434"},
    ]
    if not geometry:
        return parts
    g = person_geometry(geometry)
    width, height, depth = g['size']
    head = g['head_size']
    center, scale = height-head/2, head/.34
    parts[0].update(pos=[0, round((height-head)/2, 6), 0], size=[width, round(height-head, 6), depth])
    parts[1].update(pos=[0, round(center, 6), 0], size=[head]*3)
    for part in parts[2:]:
        x, y, z = part['pos']
        part['pos'] = [round(x*scale, 6), round(center+(y-1.65)*scale, 6), round(z*scale, 6)]
        part['size'] = [round(v*scale, 6) for v in part['size']]
    return parts


def person_bounds(actor):
    parts = person_parts(actor.get('color', '#ffffff'), actor.get('person_geometry'))
    low = [min(p['pos'][i]-p['size'][i]/2 for p in parts) for i in range(3)]
    high = [max(p['pos'][i]+p['size'][i]/2 for p in parts) for i in range(3)]
    return low, high


def actor_radius(actor):
    if not actor.get('person_geometry'):
        return actor.get('radius', .26)
    low, high = person_bounds(actor)
    return max(actor.get('radius', .26), math.hypot(max(abs(low[0]),abs(high[0])), max(abs(low[2]),abs(high[2]))))


def transform_point(point, origin, yaw):
    angle = math.radians(yaw)
    x, y, z = point
    return [origin[0] + x*math.cos(angle) + z*math.sin(angle), y,
            origin[1] - x*math.sin(angle) + z*math.cos(angle)]


def compile_asset(layout):
    validate_layout(layout)
    parts = []
    for actor in layout["actors"]:
        sample_count = round(layout["duration"] * 24)
        poses = []
        for frame in range(sample_count + 1):
            time = layout["duration"] * frame / sample_count
            origin, yaw = pose(actor, time)
            poses.append((time, origin, yaw))
        for template in person_parts(actor["color"], actor.get('person_geometry')):
            part = dict(template)
            part["pos"] = transform_point(template["pos"], actor["keys"][0]["pos"], actor["keys"][0]["yaw"])
            part["motion"] = [[time, transform_point(template["pos"], origin, yaw),
                               [0, math.radians(yaw % 360), 0]] for time, origin, yaw in poses]
            parts.append(part)
    for prop in layout.get("props", []):
        width, height, depth = prop["size"]
        templates = [{"shape": "sphere" if prop["kind"] == "sphere" else "box",
                      "pos": [0, height/2, 0], "size": [width, height, depth], "color": prop["color"]}]
        if prop["kind"] == "car":
            templates = [
                {"shape": "box", "pos": [0, height*.36, 0], "size": [width, height*.5, depth], "color": prop["color"]},
                {"shape": "box", "pos": [0, height*.72, -depth*.14], "size": [width*.8, height*.55, depth*.45], "color": prop["color"]},
                *[{"shape": "wheel", "pos": [x, height*.2, z], "size": [width*.12, height*.4, height*.4], "color": "#303030"}
                  for x in (-width*.48, width*.48) for z in (-depth*.31, depth*.31)]
            ]
        elif prop["kind"] in ("jar", "rockery", "tree", "facade"):
            if __package__:
                from .anchors import landmark_parts
            else:
                from anchors import landmark_parts
            templates = landmark_parts(prop)
        for part in templates:
            part["pos"] = transform_point(part["pos"], prop["pos"], prop.get("yaw", 0))
            local_rotation = part.get("rotation", [0, 0, 0])
            part["rotation"] = [local_rotation[0], local_rotation[1] + math.radians(prop.get("yaw", 0)), local_rotation[2]]
            parts.append(part)
    return {"observed": layout.get("brief", "Previs blocking"), "parts": parts, "anchors": {"center": [0, 1, 0]}}


def target_info(layout, identifier, framing, time):
    if identifier == "group":
        positions = [pose(a, time)[0] for a in layout["actors"]]
        low, high = [min(p[i] for p in positions) for i in range(2)], [max(p[i] for p in positions) for i in range(2)]
        scale = max(person_geometry(a.get('person_geometry'))['size'][1]/1.82 for a in layout['actors'])
        height = {"wide": .9, "medium": 1.2, "close": 1.65}[framing]*scale
        extent = {"wide": 2.2, "medium": 1.25, "close": .55}[framing]*scale
        return [(low[0]+high[0])/2, height, (low[1]+high[1])/2], extent, 0
    actor = next((a for a in layout["actors"] if a["id"] == identifier), None)
    if actor:
        (x,z), yaw = pose(actor, time)
        height = {"wide": .9, "medium": 1.2, "close": 1.65}[framing]
        extent = {"wide": 2.2, "medium": 1.25, "close": .55}[framing]
        if actor.get('person_geometry'):
            g = person_geometry(actor['person_geometry'])
            height = g['size'][1]-g['head_size']/2 if framing == 'close' else height*g['size'][1]/1.82
            extent = g['head_size']/.34*.55 if framing == 'close' else max(extent*g['size'][1]/1.82, g['size'][0]*1.6, g['head_size']*1.6)
        return [x, height, z], extent, yaw
    prop = next((p for p in layout.get("props", []) if p["id"] == identifier), None)
    if not prop:
        raise ValueError(f"Unknown shot target {identifier}.")
    return [prop["pos"][0], prop["size"][1]/2, prop["pos"][1]], max(prop["size"])*1.2, prop.get("yaw", 0)


def group_fit_distance(layout, time, target, outward, extent, bottom):
    """Padded distance fitting selected body regions in the 43-degree 16:9 view."""
    tan_v = math.tan(math.radians(43/2))
    horizontal = math.hypot(outward[0], outward[2])
    right = [outward[2]/horizontal, 0, -outward[0]/horizontal] if horizontal > 1e-8 else [1, 0, 0]
    up = [outward[1]*right[2], horizontal, -outward[1]*right[0]]
    distance = extent/(2*tan_v)
    for actor in layout["actors"]:
        origin, actor_yaw = pose(actor, time)
        low, high = person_bounds(actor)
        floor = bottom*high[1]/1.82
        if bottom > 1:
            floor = min(floor, person_parts(actor['color'], actor.get('person_geometry'))[1]['pos'][1]-person_geometry(actor.get('person_geometry'))['head_size']/2)
        for x in (low[0], high[0]):
            for y in (floor, high[1]):
                for z in (min(-.24, low[2]), max(.24, high[2])):
                    point = transform_point([x, y, z], origin, actor_yaw)
                    q = [p-t for p,t in zip(point,target)]
                    offset = sum(v*b for v,b in zip(q,outward))
                    distance = max(distance,
                        abs(sum(v*b for v,b in zip(q,right)))/(tan_v*640/360)+offset,
                        abs(sum(v*b for v,b in zip(q,up)))/tan_v+offset)
    return distance*1.1


def compile_camera(layout, shots):
    validate_layout(layout)
    if not isinstance(shots, dict):
        raise ValueError("Semantic shots must be a JSON object.")
    if shots.get("layout_hash") != fingerprint(layout):
        raise ValueError("Layout changed. Confirm it and re-plan the camera.")
    beats = shots.get("beats")
    if not isinstance(beats, list) or not 2 <= len(beats) <= 12:
        raise ValueError("Supply 2 to 12 semantic shot beats.")
    previous = -1
    for beat in beats:
        if not isinstance(beat, dict):
            raise ValueError("Shot beats must be objects.")
        number(beat.get("t"), 0, layout["duration"])
        if beat["t"] <= previous or beat.get("framing") not in ("wide", "medium", "close"):
            raise ValueError("Beat times must increase and framing must be wide, medium or close.")
        previous = beat["t"]
        number(beat.get("angle"), -3600, 3600)
        number(beat.get("elevation"), -60, 60)
        target_info(layout, beat.get("target"), beat["framing"], beat["t"])
    if beats[0]["t"] != 0 or beats[-1]["t"] != layout["duration"]:
        raise ValueError("Shot beats must start at zero and end at duration.")
    for a,b in zip(beats,beats[1:]):
        if a['target'] == b['target'] == 'group':
            directions = []
            for beat in (a,b):
                angle,elevation = math.radians(beat['angle']),math.radians(beat['elevation'])
                directions.append([math.sin(angle)*math.cos(elevation),math.sin(elevation),math.cos(angle)*math.cos(elevation)])
            if abs(b['angle']-a['angle']) > 150 or sum(x*y for x,y in zip(*directions)) < math.cos(math.radians(150)):
                raise ValueError('Group turn is too large for a continuous fitted path; add intermediate camera beats (at most 150 degrees per interval).')

    def camera_at(beat, time):
        target, extent, yaw = target_info(layout, beat["target"], beat["framing"], time)
        tan_v = math.tan(math.radians(43/2))
        distance = extent / (2*tan_v)
        angle, elevation = math.radians(yaw+beat["angle"]), math.radians(beat["elevation"])
        if beat["target"] == "group":
            # Fit each requested body region in the actual 16:9 frustum. A
            # horizontal group span must not be interpreted as vertical FOV.
            outward = [math.sin(angle)*math.cos(elevation), math.sin(elevation), math.cos(angle)*math.cos(elevation)]
            bottom = {"wide": 0, "medium": .7, "close": 1.43}[beat["framing"]]
            distance = group_fit_distance(layout,time,target,outward,extent,bottom)
        else:
            distance *= 1.1
        horizontal = distance*math.cos(elevation)
        return [target[0]+horizontal*math.sin(angle), target[1]+distance*math.sin(elevation),
                target[2]+horizontal*math.cos(angle)], target

    keys, errors, warnings = [], [], []
    count = round(layout["duration"]*24)
    for frame in range(count + 1):
        time = layout["duration"]*frame/count
        end = next((i for i,b in enumerate(beats) if b["t"] >= time and i), len(beats)-1)
        a,b = beats[end-1],beats[end]
        u = max(0,min(1,(time-a["t"])/(b["t"]-a["t"])))
        u = u*u*(3-2*u)
        pa,ta = camera_at(a,time)
        pb,tb = camera_at(b,time)
        pos = [x+(y-x)*u for x,y in zip(pa,pb)]
        target = [x+(y-x)*u for x,y in zip(ta,tb)]
        if a["target"] == b["target"] == "group":
            # World-position interpolation follows a chord during a turn; fitting
            # endpoints alone can therefore crop people between those endpoints.
            distance = math.dist(pos,target)
            if distance < 1e-8:
                angle = math.radians(a["angle"]+(b["angle"]-a["angle"])*u)
                elevation = math.radians(a["elevation"]+(b["elevation"]-a["elevation"])*u)
                outward = [math.sin(angle)*math.cos(elevation), math.sin(elevation), math.cos(angle)*math.cos(elevation)]
            else:
                outward = [(p-t)/distance for p,t in zip(pos,target)]
            extent = {"wide":2.2,"medium":1.25,"close":.55}
            bottom = {"wide":0,"medium":.7,"close":1.43}
            needed = group_fit_distance(layout,time,target,outward,
                extent[a["framing"]]*(1-u)+extent[b["framing"]]*u,
                bottom[a["framing"]]*(1-u)+bottom[b["framing"]]*u)
            if distance < needed:
                pos = [t+v*needed for t,v in zip(target,outward)]
        if pos[1] <= .05 or math.dist(pos,target) < .15:
            errors.append("Camera goes below ground or intersects its target.")
        for prop in layout.get("props",[]):
            if prop_hit(pos,pos,prop,.10):
                errors.append(f"Camera enters {prop['id']}.")
            if prop_hit(pos,target,prop) and prop["id"] not in (a["target"],b["target"]):
                warnings.append(f"{prop['id']} occludes camera target.")
        for actor in layout["actors"]:
            (x,z), actor_yaw = pose(actor,time)
            low, high = person_bounds(actor)
            marker = {"pos":[x,z], "size":[2*max(abs(low[0]),abs(high[0])),high[1],2*max(abs(low[2]),abs(high[2]))], "yaw":actor_yaw}
            if prop_hit(pos,pos,marker,.10):
                errors.append(f"Camera enters actor {actor['id']}.")
            if actor["id"] not in (a["target"],b["target"]) and prop_hit(pos,target,marker):
                warnings.append(f"{actor['id']} occludes camera target.")
        if keys:
            for prop in layout.get("props",[]):
                if prop_hit(keys[-1]["pos"],pos,prop,.10):
                    errors.append(f"Camera path crosses {prop['id']}.")
        keys.append({"t":time,"pos":pos,"target":target})
    return {"keys":keys}, {"valid":not errors,"errors":sorted(set(errors)),"warnings":sorted(set(warnings))}
