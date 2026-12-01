import hashlib,json
from .workspace import current_take
class PDWorkspace:
 CATEGORY='Previs Director'
 RETURN_TYPES=('VIDEO','STRING','STRING','STRING')
 RETURN_NAMES=('selected_video','asset_json','camera_json','workspace_json')
 FUNCTION='capture'
 OUTPUT_NODE=False
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'project_id':('STRING',{'default':''})}}
 @classmethod
 def IS_CHANGED(cls,project_id):
  from .workbench_routes import image_path,read
  try:
   p=read(project_id)
   images=[name for a in p['assets'] if a['enabled'] for name in (a['image'],a.get('face_image') if a['type']=='person' else None) if name]
   return str(p['revision'])+':'+':'.join(hashlib.sha256(image_path(name).read_bytes()).hexdigest() for name in images)
  except Exception:return float('nan')
 def capture(self,project_id):
  from .workbench_routes import read
  return capture_project(read(project_id))

def capture_project(p):
  from comfy_execution.graph_utils import ExecutionBlocker
  from comfy_api.latest import InputImpl
  import folder_paths
  from pathlib import Path
  t=current_take(p)
  if not t:return ExecutionBlocker(None),ExecutionBlocker(None),ExecutionBlocker(None),json.dumps(p)
  file=t['file'];path=Path(folder_paths.get_output_directory())/file['subfolder']/file['filename']
  return InputImpl.VideoFromFile(path),json.dumps(t['asset']),json.dumps(t['camera']),json.dumps(p)
