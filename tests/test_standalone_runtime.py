"""Exercise the local runtime without installing any other custom node package."""
import hashlib
import importlib
import json
from pathlib import Path
import sys
import tempfile
import threading
import types
import unittest
import numpy
import torch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "pd_standalone_test"
pkg = types.ModuleType(PACKAGE)
pkg.__path__ = [str(ROOT)]
sys.modules[PACKAGE] = pkg

class StandaloneTests(unittest.TestCase):
    def module(self, name):
        return importlib.import_module(PACKAGE + "." + name)

    def test_runtime_does_not_lookup_another_node_package(self):
        adapter = self.module("adapters")
        with patch.dict(sys.modules, {"nodes": types.SimpleNamespace(NODE_CLASS_MAPPINGS={})}):
            runtime = adapter.runtime()
        self.assertEqual(Path(runtime.RENDERER).parent, ROOT / "previs")
        self.assertTrue(callable(runtime.author_client))
        self.assertTrue(callable(runtime.render_frames))

    def test_local_nodes_and_legacy_config_wire_type(self):
        nodes = self.module("runtime_nodes")
        value, = nodes.PDLLMConfig().configure("http://localhost:1234/v1/", "text", "vision", "", 120)
        self.assertEqual(value["base_url"], "http://localhost:1234/v1")
        self.assertEqual(nodes.PDLLMConfig.RETURN_TYPES, ("SW_LLM_CONFIG",))
        with self.assertRaises(ValueError):
            nodes.PDLLMConfig().configure("http://user:secret@localhost/v1", "m", "m", "", 120)

    def test_reference_verifies_exact_decoded_bytes_and_rejects_escape(self):
        media = self.module("reference_media")
        from PIL import Image
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp) / "input"
            base.mkdir()
            path = base / "ref.png"
            Image.new("RGB", (2, 3), (255, 0, 0)).save(path)
            ref = {"image": "ref.png", "content_sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            folders = types.SimpleNamespace(get_input_directory=lambda: str(base), get_annotated_filepath=lambda name: str(base / name))
            with patch.dict(sys.modules, {"folder_paths": folders}):
                image, _ = media.load_reference({"references": [ref]}, 1)
                self.assertEqual(tuple(image.shape), (1, 3, 2, 3))
                self.assertEqual(image[0, 0, 0].tolist(), [1., 0., 0.])
                path.write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError, "changed"):
                    media.load_reference({"references": [ref]}, 1)
                with self.assertRaises(ValueError):
                    media.load_reference({"references": [{"image": "../outside.png"}]}, 1)

    def test_frame_adapter_pads_with_last_frame_and_rejects_overflow(self):
        import torch
        nodes = self.module("runtime_nodes")
        frames = torch.arange(6.).reshape(6, 1, 1, 1)
        padded, length = nodes.PDPrevisH3().adapt(frames)
        self.assertEqual(length, 22)
        self.assertTrue(torch.equal(padded[:6], frames))
        self.assertTrue(torch.equal(padded[6:], frames[-1:].repeat(16, 1, 1, 1)))
        with self.assertRaises(ValueError):
            nodes.PDPrevisH3().adapt(torch.zeros(363, 1, 1, 1))

    def test_http_client_repairs_invalid_json_without_a_remote_runtime(self):
        llm = self.module("llm_runtime")
        requests = []
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                reply = "invalid" if len(requests) == 1 else '{"ok":true}'
                data = json.dumps({"choices": [{"message": {"content": reply}, "finish_reason": "stop"}]}).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data)
            def log_message(self, *args): pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory() as temp:
                client = llm.LLMClient({"base_url": "http://127.0.0.1:" + str(server.server_port) + "/v1", "text_model": "fixture"}, Path(temp) / "calls.jsonl")
                result = client.complete_json("test", "JSON only", {}, validate=lambda value: value)
                self.assertEqual(result["value"], {"ok": True})
                self.assertEqual(len(result["timing"]["calls"]), 2)
                self.assertIn("repair", json.loads(requests[1]["messages"][1]["content"]))
        finally:
            server.shutdown()
            server.server_close()

    def test_bundled_api_examples_have_no_missing_node_links(self):
        for path in (ROOT / "examples").glob("*.api.json"):
            graph = json.loads(path.read_text(encoding="utf-8"))
            for node in graph.values():
                for value in node.get("inputs", {}).values():
                    if isinstance(value, list) and len(value) == 2 and isinstance(value[0], str) and type(value[1]) is int:
                        self.assertIn(value[0], graph, str(path))

    def test_prompt_rules_are_local_and_versioned(self):
        rules = self.module("authoring_skill").load_rule_bundle("prompt_write")
        self.assertEqual(len(rules.version), 64)
        self.assertIn("subject_definitions", rules.text)

if __name__ == "__main__":
    unittest.main()
