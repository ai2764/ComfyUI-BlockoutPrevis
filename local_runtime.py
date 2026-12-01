"""Package-owned renderer and LLM client; no custom-node registry lookup."""
import json
from pathlib import Path
import subprocess
import tempfile

RENDERER = Path(__file__).parent / "previs" / "render.cjs"

def author_client(config):
    import folder_paths
    from .llm_runtime import LLMClient
    return LLMClient(config, Path(folder_paths.get_user_directory()) / "previs_director" / "llm_calls.jsonl")

def render_frames(plan):
    import numpy as np
    import torch

    with tempfile.TemporaryDirectory(prefix="shot-previs-") as directory:
        directory = Path(directory)
        source = directory / "plan.json"
        source.write_text(json.dumps(plan), encoding="utf-8")
        try:
            subprocess.run(["node", str(RENDERER), str(source)], check=True, timeout=180,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        except FileNotFoundError as exc:
            raise RuntimeError("Install Node.js and the previs renderer dependencies.") from exc
        except subprocess.CalledProcessError as exc:
            raise RuntimeError("Three.js render failed. " + exc.stderr[-1600:]) from exc
        with (directory / "frames.rgb").open("rb") as stream:
            frames = np.fromfile(stream, dtype=np.uint8).reshape(plan["count"], 360, 640, 3)
    return torch.from_numpy(frames).float().div_(255)
