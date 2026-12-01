"""Standalone connection and H3 guide adapters with compatible socket types."""
from .llm_config import llm_config

class PDLLMConfig:
    CATEGORY = "Blockout Previs"
    RETURN_TYPES = ("SW_LLM_CONFIG",)
    RETURN_NAMES = ("llm_config",)
    FUNCTION = "configure"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "base_url": ("STRING", {"default": "http://127.0.0.1:1234/v1"}),
            "text_model": ("STRING", {"default": ""}),
            "vision_model": ("STRING", {"default": ""}),
            "api_key_env": ("STRING", {"default": ""}),
            "timeout_s": ("INT", {"default": 120, "min": 1, "max": 600})}}

    def configure(self, base_url, text_model, vision_model, api_key_env, timeout_s):
        return (llm_config(base_url, text_model, vision_model, api_key_env, timeout_s),)

def legal_h3_frames(frames):
    import torch

    count = len(frames)
    if not 5 <= count <= 360:
        raise ValueError("Supply 5 to 360 frames at 24 fps.")
    length = 5 + ((count - 5 + 16) // 17) * 17
    if length > 360:
        raise ValueError("The padded guide exceeds H3's 15-second reference limit.")
    if length > count:
        hold = frames[-1:].expand(length - count, *frames.shape[1:])
        frames = torch.cat((frames, hold))
    return frames, length


class PDPrevisH3:
    CATEGORY = "Blockout Previs"
    RETURN_TYPES = ("IMAGE", "INT")
    RETURN_NAMES = ("ref_video_frames", "h3_length")
    FUNCTION = "adapt"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"frames_24fps": ("IMAGE",)}}

    def adapt(self, frames_24fps):
        return legal_h3_frames(frames_24fps)
