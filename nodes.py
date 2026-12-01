"""ComfyUI entry points for staged local-LLM previs."""
import json
from .core import validate_layout, fingerprint, check_layout, compile_asset, compile_camera
from .adapters import runtime
from .anchors import validate_catalog, bind_catalog

CATEGORY = "Previs Director"
LAYOUT_SCHEMA = """Return only {version:1,duration:number,actors:[{id,color:"#rrggbb",radius:0.26,
keys:[{t:number,pos:[x,z],yaw:number}]}],props:[{id,kind:"box"|"sphere"|"car",color:"#rrggbb",
pos:[x,z],size:[width,height,depth],yaw:0}]}.
IDs unique lowercase ASCII. Coordinates meters, Y up. Every 2D pos is EXACTLY [X,Z].
Yaw degrees +Z forward,+90 toward +X. One consistent unique role color per actor.
2-24 increasing route keys start0 end exactly duration. 1-12 actors, max24 props.
Use minimal neutral geometric props and colored human markers.
Plan only standing marks, root movement and facing. Use separate depths at crossings.
Keep actors clear of solid obstacles. Build doorway as separate wall pieces leaving an opening.
Preserve requested actor count, route directions and physical relationships.
Honor explicit user requirements. No camera or limb animation at this stage."""


def overview(layout):
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (900, 640), "#202b37")
    draw = ImageDraw.Draw(image)
    points = [k["pos"] for a in layout["actors"] for k in a["keys"]]
    points += [p["pos"] for p in layout.get("props", [])]
    low = [min(p[i] for p in points)-2 for i in range(2)]
    high = [max(p[i] for p in points)+2 for i in range(2)]
    scale = min(800/(high[0]-low[0]), 520/(high[1]-low[1]))
    def screen(p):
        return 50+(p[0]-low[0])*scale, 590-(p[1]-low[1])*scale
    for prop in layout.get("props", []):
        x,z=prop["pos"]
        w,_,d=prop["size"]
        # A conservative bounding square also shows yawed obstacles.
        radius=(w*w+d*d)**.5/2
        draw.rectangle((*screen([x-radius,z+radius]),*screen([x+radius,z-radius])),outline=prop["color"],width=2)
        draw.text(screen(prop["pos"]),prop["id"],fill="white")
    for actor in layout["actors"]:
        line=[screen(k["pos"]) for k in actor["keys"]]
        draw.line(line,fill=actor["color"],width=3)
        for key, (x,y) in zip(actor["keys"],line):
            draw.ellipse((x-4,y-4,x+4,y+4),fill=actor["color"])
            draw.text((x+6,y-12),str(key["t"])+"s",fill=actor["color"])
        draw.text((line[0][0]+6,line[0][1]+6),actor["id"],fill=actor["color"])
    draw.text((20,15),"TOP VIEW   X right / +Z up   meters",fill="white")
    return image


class PDPlanLayout:
    CATEGORY=CATEGORY
    RETURN_TYPES=("STRING",)
    RETURN_NAMES=("layout_json",)
    FUNCTION="plan"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{"llm_config":("SW_LLM_CONFIG",),"rough_shot":("STRING",{"multiline":True}),
                            "duration":("FLOAT",{"default":10,"min":2,"max":14.3,"step":.1}),
                            "attempt":("INT",{"default":0,"min":0})},
                "optional":{"scene_catalog":("STRING",{"forceInput":True})}}

    def plan(self,llm_config,rough_shot,duration,attempt,scene_catalog=""):
        if not rough_shot.strip():
            raise ValueError("Describe the shot and its cast.")
        catalog=validate_catalog(json.loads(scene_catalog)) if scene_catalog.strip() else None
        def validate(value):
            if catalog:
                # The planner must not regenerate catalog-owned props.
                value=bind_catalog(value,catalog)
            validate_layout(value)
            if value["duration"]!=duration:
                raise ValueError("Use the requested duration exactly.")
            return value
        result=runtime().author_client(llm_config).complete_json("pd_layout",LAYOUT_SCHEMA,
            {"rough_shot":rough_shot,"duration":duration,"attempt":attempt,
             "scene_catalog":catalog,"scene_rule":"Catalog anchors are fixed obstacles and camera targets. Do not duplicate their IDs in props. Plan routes around them."},validate=validate,max_tokens=3200)
        return (json.dumps(result["value"],ensure_ascii=False,indent=2),)


class PDExtractScene:
    CATEGORY=CATEGORY
    RETURN_TYPES=("STRING","STRING")
    RETURN_NAMES=("scene_catalog","receipt")
    FUNCTION="extract"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{"llm_config":("SW_LLM_CONFIG",),"image":("IMAGE",),
                            "scene_id":("STRING",{"default":"courtyard"}),
                            "requirements":("STRING",{"multiline":True,"default":"Preserve only distinctive visible landmarks."}),
                            "attempt":("INT",{"default":0,"min":0})}}

    def extract(self,llm_config,image,scene_id,requirements,attempt):
        import base64,io
        import numpy as np
        from PIL import Image
        if image.shape[0]!=1:
            raise ValueError("Supply exactly one reference image.")
        pixels=Image.fromarray((image[0].detach().cpu().numpy().clip(0,1)*255).astype(np.uint8)).convert("RGB")
        pixels.thumbnail((1000,1000)); stream=io.BytesIO(); pixels.save(stream,format="JPEG",quality=88)
        system='''Inspect the reference image. Return a minimal persistent visual scene catalog:
{version:1,scene_id,anchors:[{id,kind,color,pos:[x,z],size:[w,h,d],yaw,evidence,cues:[string],confidence,geometry_basis:"estimated"}]}.
Use 1-12 distinctive visible landmarks, unique lowercase ASCII IDs, #rrggbb colors.
kind is jar|rockery|tree|facade|box. Fixed jar has hollow mouth, rockery has an asymmetric opening,
tree has trunk and canopy, facade has THREE dark doors and a roof. Use box if a template's recognition cues do not match.
Y up, meters, pos exactly [X,Z], yaw degrees +Z forward,+90 toward +X. Coordinates and dimensions are estimates from ONE view.
Use ground center as origin, camera side +Z, image right +X. Preserve relative placement and plausible human scale.
Keep only visible distinguishing silhouettes, openings, proportions and color masses. Do not invent hidden detail or objects.
confidence high|medium|low refers to visible identity, not metric accuracy. evidence and cues describe only visible facts.
Honor user requirements. Do not add actors or camera animation. Geometry must remain marked estimated.'''
        def validate(value):
            if value.get("scene_id")!=scene_id: raise ValueError("Keep scene_id unchanged.")
            if any(a.get("geometry_basis")!="estimated" for a in value.get("anchors",[])):
                raise ValueError("Single-image geometry must be marked estimated.")
            return validate_catalog(value)
        result=runtime().author_client(llm_config).complete_json("pd_scene",system,
            {"scene_id":scene_id,"requirements":requirements,"attempt":attempt},validate=validate,
            image_url="data:image/jpeg;base64,"+base64.b64encode(stream.getvalue()).decode(),max_tokens=2600)
        receipt={"timing":result.get("timing"),"warning":"Single-view pose and dimensions are estimates. Review before approval; hidden geometry is not reconstructed."}
        return json.dumps(result["value"],ensure_ascii=False,indent=2),json.dumps(receipt,ensure_ascii=False)


class PDReviewLayout:
    CATEGORY=CATEGORY
    RETURN_TYPES=("STRING","STRING")
    RETURN_NAMES=("confirmed_layout","report")
    FUNCTION="review"
    OUTPUT_NODE=True

    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{"layout_json":("STRING",{"multiline":True}),
                            "approved_hash":("STRING",{"default":""})}}

    def review(self,layout_json,approved_hash):
        import numpy as np
        import torch
        from nodes import PreviewImage
        from comfy_execution.graph_utils import ExecutionBlocker
        layout=validate_layout(json.loads(layout_json))
        report=check_layout(layout)
        digest=fingerprint(layout)
        approved=report["valid"] and digest==approved_hash
        pixels=torch.from_numpy(np.array(overview(layout))).float().div(255).unsqueeze(0)
        ui=PreviewImage().save_images(pixels,"previs-director-layout")["ui"]
        ui.update(candidate=[digest],text=[json.dumps(report,ensure_ascii=False,indent=2)])
        return {"ui":ui,"result":(layout_json if approved else ExecutionBlocker(None),json.dumps(report))}


class PDPlanCamera:
    CATEGORY=CATEGORY
    RETURN_TYPES=("STRING",)
    RETURN_NAMES=("shots_json",)
    FUNCTION="plan"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{"llm_config":("SW_LLM_CONFIG",),
                            "confirmed_layout":("STRING",{"forceInput":True}),
                            "camera_brief":("STRING",{"multiline":True}),
                            "attempt":("INT",{"default":0,"min":0})}}

    def plan(self,llm_config,confirmed_layout,camera_brief,attempt):
        layout=validate_layout(json.loads(confirmed_layout))
        if not camera_brief.strip():
            raise ValueError("Describe the camera intent.")
        def validate(value):
            value["layout_hash"]=fingerprint(layout)
            compile_camera(layout,value)
            return value
        system="""Return {beats:[{t,target,framing:"wide"|"medium"|"close",angle,elevation}]}.
2-12 increasing beats from0 to duration. target is an actual actor/prop ID or group.
angle is relative to subject forward, in degrees:0 front,90 right,180 rear.
elevation is viewing angle above/below subject, -60..60 degrees.
Choose target, framing, angle and timing to fulfill the user's camera direction.
The fixed tool computes positions and framing distance. Do not write camera coordinates.
Use wide+group for an ensemble, close+actor for a head shot, close+prop for an insert.
Keep actor/prop identity explicit. Preserve the confirmed blocking."""
        result=runtime().author_client(llm_config).complete_json("pd_camera",system,
            {"layout":layout,"camera_brief":camera_brief,"attempt":attempt},validate=validate,max_tokens=1100)
        return (json.dumps(result["value"],ensure_ascii=False,indent=2),)


class PDCompile:
    CATEGORY=CATEGORY
    RETURN_TYPES=("STRING","STRING","STRING")
    RETURN_NAMES=("asset_json","camera_json","report")
    FUNCTION="compile"
    OUTPUT_NODE=True

    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{"confirmed_layout":("STRING",{"multiline":True}),
                            "shots_json":("STRING",{"multiline":True})}}

    def compile(self,confirmed_layout,shots_json):
        from comfy_execution.graph_utils import ExecutionBlocker
        layout=json.loads(confirmed_layout)
        report=check_layout(layout)
        camera,camera_report=compile_camera(layout,json.loads(shots_json))
        report["errors"]+=camera_report["errors"]
        report["warnings"]+=camera_report["warnings"]
        report["valid"]=not report["errors"]
        outputs=(json.dumps(compile_asset(layout)),json.dumps(camera)) if report["valid"] else (ExecutionBlocker(None),ExecutionBlocker(None))
        text=json.dumps(report,ensure_ascii=False,indent=2)
        return {"ui":{"text":[text]},"result":(*outputs,text)}


class PDRender:
    CATEGORY=CATEGORY
    RETURN_TYPES=("VIDEO","IMAGE")
    RETURN_NAMES=("video","frames_24fps")
    FUNCTION="render"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required":{"asset_json":("STRING",{"forceInput":True}),"camera_json":("STRING",{"forceInput":True})}}

    def render(self,asset_json,camera_json):
        from fractions import Fraction
        from comfy_api.latest import InputImpl,Types
        asset,camera=json.loads(asset_json),json.loads(camera_json)
        end=camera["keys"][-1]["t"]
        if not 2<=end<=14.3:
            raise ValueError("Supported duration is 2 to14.3 seconds.")
        frames=runtime().render_frames({"asset":asset,"camera":camera,"count":round(end*24)})
        video=InputImpl.VideoFromComponents(Types.VideoComponents(images=frames,audio=None,frame_rate=Fraction(24)))
        return video,frames


NODE_CLASS_MAPPINGS={cls.__name__:cls for cls in (PDExtractScene,PDPlanLayout,PDReviewLayout,PDPlanCamera,PDCompile,PDRender)}
NODE_DISPLAY_NAME_MAPPINGS={
    "PDExtractScene":"Previs Director · Extract Visual Anchors",
    "PDPlanLayout":"Previs Director · Plan 2D Blocking",
    "PDReviewLayout":"Previs Director · Review Layout",
    "PDPlanCamera":"Previs Director · Plan Semantic Camera",
    "PDCompile":"Previs Director · Compile and Check",
    "PDRender":"Previs Director · Render Guide"}
