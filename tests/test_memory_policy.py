import importlib.util,sys,threading,unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]

class MemoryPolicyTests(unittest.TestCase):
 def setUp(self):
  self.assertTrue((ROOT/'memory_policy.py').exists(),'Optional shared-GPU phase coordination is required')
  name='pd_memory_test'
  spec=importlib.util.spec_from_file_location(name,ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
  pkg=importlib.util.module_from_spec(spec);sys.modules[name]=pkg;spec.loader.exec_module(pkg)
  self.m=__import__(name+'.memory_policy',fromlist=['llm_phase']);self.trace=[]
  self.comfy_patch=patch.object(self.m,'release_comfy',side_effect=lambda:self.trace.append('comfy-release'));self.comfy_patch.start();self.addCleanup(self.comfy_patch.stop)
  owner=self
  class Handler(BaseHTTPRequestHandler):
   def do_POST(handler):
    owner.trace.append('llm-release');handler.send_response(503 if handler.path=='/fail' else 200);handler.end_headers()
   def log_message(self,*args):pass
  self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
  self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
  origin='http://127.0.0.1:'+str(self.server.server_port)
  self.config={'base_url':origin+'/v1','shared_gpu':True,'unload_url':origin+'/unload'}
 def test_default_off_leaves_both_model_servers_untouched(self):
  with self.m.llm_phase({'base_url':'http://llm.example.invalid:8081/v1'}):self.trace.append('llm')
  self.assertEqual(self.trace,['llm'])
 def test_opt_in_orders_comfy_release_then_authoring_then_llm_release(self):
  with self.m.llm_phase(self.config,native=True):self.trace.append('llm')
  self.assertEqual(self.trace,['comfy-release','llm','llm-release'])
 def test_authoring_error_still_releases_llm(self):
  with self.assertRaisesRegex(ValueError,'authoring failed'):
   with self.m.llm_phase(self.config,native=True):raise ValueError('authoring failed')
  self.assertEqual(self.trace,['comfy-release','llm-release'])
 def test_bad_unload_url_stops_before_releasing_comfy(self):
  config={**self.config,'unload_url':'http://other.invalid/unload'}
  with self.assertRaisesRegex(ValueError,'same origin'):
   with self.m.llm_phase(config,native=True):self.trace.append('llm')
  self.assertEqual(self.trace,[])
 def test_missing_endpoint_and_invalid_boolean_are_rejected(self):
  for config in [{**self.config,'unload_url':''},{**self.config,'shared_gpu':'false'}]:
   with self.subTest(config=config),self.assertRaises(ValueError):
    with self.m.llm_phase(config,native=True):pass
  self.assertEqual(self.trace,[])
 def test_failed_unload_cannot_return_a_successful_phase(self):
  with self.assertRaises(Exception):
   with self.m.llm_phase({**self.config,'unload_url':self.config['base_url'].replace('/v1','/fail')},native=True):self.trace.append('llm')
  self.assertEqual(self.trace,['comfy-release','llm','llm-release'])
 def test_shared_gpu_external_thread_is_rejected_even_when_queue_would_be_idle(self):
  with patch.object(self.m,'queue_idle',return_value=True,create=True),self.assertRaisesRegex(ValueError,'native.*queue'):
   with self.m.llm_phase(self.config):self.trace.append('llm')
  self.assertEqual(self.trace,[])
