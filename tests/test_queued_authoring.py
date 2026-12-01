import copy,importlib.util,sys,unittest,json,tempfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pd_queue_test',ROOT/'__init__.py',submodule_search_locations=[str(ROOT)])
pkg=importlib.util.module_from_spec(spec);sys.modules['pd_queue_test']=pkg;spec.loader.exec_module(pkg)
from pd_queue_test import workbench_routes as routes

class QueuedAuthoringTests(unittest.TestCase):
 def setUp(self):
  self.execute=getattr(routes,'execute_queued',None)
  self.assertTrue(callable(self.execute),'Shared GPU authoring must run in a native queue task')
  self.p={'id':'project','revision':4,'config':{'shared_gpu':True,'base_url':'http://localhost:8081/v1','unload_url':'http://localhost:8081/unload'},
   'job':{'id':'job','status':'running','server':routes.SESSION,'payload':{'operation':'analyse','body':{'asset_id':'mia','hint':'taller'}}}}
 def test_internal_node_does_not_accept_an_operation_override(self):
  node=pkg.NODE_CLASS_MAPPINGS['PDWorkspaceTask']
  self.assertEqual(set(node.INPUT_TYPES()['required']),{'project_id','job_id'})
 def test_saved_payload_is_executed_inside_native_phase(self):
  def worker(p,operation,body,*,native=False):
   self.assertTrue(native);self.assertEqual(operation,'analyse');self.assertEqual(body,{'asset_id':'mia','hint':'taller'})
   p['job']['status']='done';return p
  with patch.object(routes,'read',side_effect=lambda _:copy.deepcopy(self.p)),patch.object(routes,'write') as write,patch.object(routes,'worker',side_effect=worker):
   result=self.execute('project','job')
  self.assertEqual(result['job']['status'],'done');self.assertNotIn('payload',result['job']);write.assert_called_once()
 def test_stale_queue_item_cannot_run_or_overwrite_a_newer_job(self):
  with patch.object(routes,'read',return_value=copy.deepcopy(self.p)),patch.object(routes,'write') as write,patch.object(routes,'worker') as worker:
   with self.assertRaisesRegex(ValueError,'current'):self.execute('project','stale')
  worker.assert_not_called();write.assert_not_called()
 def test_worker_failure_marks_only_its_own_job_failed(self):
  with patch.object(routes,'read',side_effect=lambda _:copy.deepcopy(self.p)),patch.object(routes,'write') as write,patch.object(routes,'worker',side_effect=RuntimeError('unload failed')):
   with self.assertRaisesRegex(RuntimeError,'unload failed'):self.execute('project','job')
  stored=write.call_args.args[0];self.assertEqual(stored['job']['status'],'error');self.assertNotIn('payload',stored['job'])
 def test_superseded_result_is_discarded(self):
  newer=copy.deepcopy(self.p);newer['job']['id']='new'
  completed=copy.deepcopy(self.p);completed['job']['status']='done'
  with patch.object(routes,'read',side_effect=[copy.deepcopy(self.p),newer]),patch.object(routes,'write') as write,patch.object(routes,'worker',return_value=completed):
   with self.assertRaisesRegex(ValueError,'superseded'):self.execute('project','job')
  write.assert_not_called()

 def test_foreign_server_job_is_not_executed(self):
  self.p['job']['server']='foreign-session'
  with patch.object(routes,'read',return_value=copy.deepcopy(self.p)),patch.object(routes,'write') as write,patch.object(routes,'worker') as worker:
   with self.assertRaisesRegex(ValueError,'current'):self.execute('project','job')
  worker.assert_not_called();write.assert_not_called()
 def test_deleted_pending_task_recovers_the_workspace(self):
  self.p['job'].update(native_enqueued=True,comfy_prompt_id='comfy-job')
  with tempfile.TemporaryDirectory() as temp:
   path=Path(temp)/'project.json';path.write_text(json.dumps(self.p),encoding='utf-8')
   with patch.object(routes,'project_path',return_value=path),patch.object(routes,'native_job_present',return_value=False,create=True):
    value=routes.read('project')
  self.assertEqual(value['job']['status'],'error');self.assertNotIn('payload',value['job'])
 def test_pre_enqueue_gap_is_not_mistaken_for_cancellation(self):
  with tempfile.TemporaryDirectory() as temp:
   path=Path(temp)/'project.json';path.write_text(json.dumps(self.p),encoding='utf-8')
   with patch.object(routes,'project_path',return_value=path),patch.object(routes,'native_job_present',return_value=False,create=True) as present:
    value=routes.read('project')
  self.assertEqual(value['job']['status'],'running');present.assert_not_called()
