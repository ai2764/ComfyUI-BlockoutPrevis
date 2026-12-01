"""Load only approved uploaded image bytes inside ComfyUI's input boundary."""
import hashlib
import io
from pathlib import Path

def load_reference(snapshot, picture_index):
    import folder_paths
    import numpy as np
    import torch
    from PIL import Image, ImageOps
    refs = snapshot["references"]
    if type(picture_index) is not int or not 1 <= picture_index <= len(refs):
        raise ValueError("Picture index is not selected in this shot.")
    ref = refs[picture_index - 1]
    name = ref.get("image")
    if not isinstance(name, str) or not name:
        raise ValueError("Choose an uploaded input image.")
    path = Path(folder_paths.get_annotated_filepath(name)).resolve()
    base = Path(folder_paths.get_input_directory()).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise ValueError("Choose an uploaded input image.")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != ref.get("content_sha256"):
        raise ValueError("Reference bytes changed after approval. Read and approve the image again.")
    with Image.open(io.BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        pixels = np.array(image).astype(np.float32) / 255.0
    return torch.from_numpy(pixels).unsqueeze(0), ref
