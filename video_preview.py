class PDPreviewVideo:
 CATEGORY='Previs Director'
 RETURN_TYPES=('VIDEO',)
 RETURN_NAMES=('video',)
 FUNCTION='preview'
 OUTPUT_NODE=True

 @classmethod
 def INPUT_TYPES(cls):
  return {'required':{'video':('VIDEO',)}}

 def preview(self,video):
  from comfy_extras.nodes_video import save_video_preview
  return {'ui':save_video_preview(video).as_dict(),'result':(video,)}
