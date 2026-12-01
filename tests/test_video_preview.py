import importlib,sys,tempfile,types,unittest
from pathlib import Path

root=Path(__file__).resolve().parents[1]
pkg=types.ModuleType('pd_video_test');pkg.__path__=[str(root)];sys.modules['pd_video_test']=pkg
from pd_video_test.workspace_node import PDWorkspace

class PreviewContractTests(unittest.TestCase):
 def test_workspace_does_not_force_unconnected_execution(self):
  self.assertFalse(getattr(PDWorkspace,'OUTPUT_NODE',False))

@unittest.skipUnless(importlib.util.find_spec('comfy_api'),'Run with ComfyUI Python and PYTHONPATH')
class NativeVideoPreviewTests(unittest.TestCase):
 def test_native_preview_is_temporary_cached_and_passes_same_video(self):
  import folder_paths,torch
  from fractions import Fraction
  from comfy_api.latest import InputImpl,Types
  from pd_video_test.video_preview import PDPreviewVideo
  old=folder_paths.get_temp_directory()
  with tempfile.TemporaryDirectory() as directory:
   folder_paths.set_temp_directory(directory)
   try:
    video=InputImpl.VideoFromComponents(Types.VideoComponents(images=torch.zeros((2,16,16,3)),audio=None,frame_rate=Fraction(24)))
    result=PDPreviewVideo().preview(video)
    self.assertIs(result['result'][0],video)
    media=result['ui']['images'][0]
    self.assertEqual(media['type'],'temp')
    saved=Path(directory)/media['subfolder']/media['filename']
    self.assertTrue(saved.is_file())
    reopened=InputImpl.VideoFromFile(saved)
    self.assertEqual(reopened.get_dimensions(),(16,16))
    self.assertEqual(PDPreviewVideo().preview(video)['ui'],result['ui'])
    self.assertEqual(len(list(Path(directory).rglob('*.mp4'))),1)
   finally:folder_paths.set_temp_directory(old)

if __name__=='__main__':unittest.main()
