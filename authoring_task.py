"""Serialize opt-in shared-GPU workbench requests with ordinary Comfy jobs."""

class PDWorkspaceTask:
 CATEGORY='Previs Director/Internal'
 RETURN_TYPES=()
 FUNCTION='run'
 OUTPUT_NODE=True
 @classmethod
 def INPUT_TYPES(cls):return {'required':{'project_id':('STRING',),'job_id':('STRING',)}}
 def run(self,project_id,job_id):
  from .workbench_routes import execute_queued
  result=execute_queued(project_id,job_id)
  return {'ui':{'text':[result['job']['phase']]},'result':()}
