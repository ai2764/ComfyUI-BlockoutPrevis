from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS
from .workspace_node import PDWorkspace
from .h3_bridge import PDH3Inputs
from .video_preview import PDPreviewVideo
from .authoring_task import PDWorkspaceTask
from .h3_actions import PDWorkspaceSnapshot
NODE_CLASS_MAPPINGS['PDWorkspace']=PDWorkspace
NODE_CLASS_MAPPINGS['PDH3Inputs']=PDH3Inputs
NODE_CLASS_MAPPINGS['PDPreviewVideo']=PDPreviewVideo
NODE_CLASS_MAPPINGS['PDWorkspaceTask']=PDWorkspaceTask
NODE_CLASS_MAPPINGS['PDWorkspaceSnapshot']=PDWorkspaceSnapshot
NODE_DISPLAY_NAME_MAPPINGS['PDWorkspace']='Blockout Previs · Asset & Previs Workspace'
NODE_DISPLAY_NAME_MAPPINGS['PDH3Inputs']='Previs Director · H3 Prompt & References'
NODE_DISPLAY_NAME_MAPPINGS['PDPreviewVideo']='Previs Director · Video Preview'
NODE_DISPLAY_NAME_MAPPINGS['PDWorkspaceTask']='Previs Director · Workspace Authoring'
NODE_DISPLAY_NAME_MAPPINGS={k:v.replace('Previs Director','Blockout Previs') for k,v in NODE_DISPLAY_NAME_MAPPINGS.items()}
for _node in NODE_CLASS_MAPPINGS.values():
 if getattr(_node,'CATEGORY','').startswith('Previs Director'):_node.CATEGORY=_node.CATEGORY.replace('Previs Director','Blockout Previs',1)
from .workbench_routes import register_routes
register_routes()
WEB_DIRECTORY = "./web"
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]

from .runtime_nodes import PDLLMConfig, PDPrevisH3
NODE_CLASS_MAPPINGS.update(PDLLMConfig=PDLLMConfig, PDPrevisH3=PDPrevisH3)
NODE_DISPLAY_NAME_MAPPINGS.update(PDLLMConfig="Blockout Previs · LLM Config", PDPrevisH3="Blockout Previs · H3 Guide Frames")
