"""Portable connection settings; retain the existing compatible wire schema."""
import re
from urllib.parse import urlparse

def llm_config(base_url, text_model, vision_model="", api_key_env="", timeout_s=120):
    url = urlparse(base_url)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("Use an http(s) OpenAI-compatible base URL without credentials or query parameters.")
    if api_key_env and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", api_key_env):
        raise ValueError("api_key_env must be an environment variable name, never an API key.")
    return {"schema": "shot-workspace-llm/1", "base_url": base_url.rstrip("/"),
            "text_model": text_model, "vision_model": vision_model, "api_key_env": api_key_env,
            "timeout_s": int(timeout_s)}
