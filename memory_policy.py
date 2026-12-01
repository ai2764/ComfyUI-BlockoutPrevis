"""Opt-in model phases; server processes stay under the user's control."""
import threading,time
from contextlib import contextmanager
from urllib.parse import urlparse

LOCK=threading.RLock()

def validate_policy(config):
 enabled=config.get('shared_gpu',False)
 if type(enabled) is not bool:raise ValueError('Shared GPU must be a boolean.')
 if not enabled:return False
 target=urlparse(config.get('unload_url','').strip());source=urlparse(config.get('base_url',''))
 if target.scheme not in ('http','https') or not target.hostname:raise ValueError('Set a provider model unload URL before enabling shared GPU.')
 if target.username or target.password or target.query or target.fragment:raise ValueError('The unload URL must not contain credentials, query parameters or fragments.')
 if (source.scheme,source.hostname,source.port)!=(target.scheme,target.hostname,target.port):raise ValueError('The model unload URL must have the same origin as the LLM endpoint.')
 return True

def release_comfy():
 import comfy.model_management as memory
 memory.unload_all_models();memory.soft_empty_cache()

@contextmanager
def llm_phase(config,*,native=False):
 events=[]
 if not validate_policy(config):
  yield events
  return
 if not native:raise ValueError('Shared-GPU authoring must execute through the native ComfyUI queue.')
 with LOCK:
  start=time.perf_counter();release_comfy();events.append({'action':'release_comfy','seconds':round(time.perf_counter()-start,3)})
  try:yield events
  finally:
   start=time.perf_counter()
   from . import model_release as provider
   provider.release_model({**config,'unload_before_generation':True})
   events.append({'action':'release_llm','seconds':round(time.perf_counter()-start,3)})
