"""Keep the distributed UI, documentation and examples in English."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class EnglishReleaseTests(unittest.TestCase):
 def test_distributed_text_has_no_chinese_characters(self):
  failures=[]
  for path in ROOT.rglob('*'):
   if not path.is_file() or any(part in {'.git','node_modules','__pycache__'} for part in path.relative_to(ROOT).parts):continue
   try:text=path.read_text(encoding='utf-8')
   except UnicodeError:continue
   # Decode JSON as well: escaped workflow labels must not hide old UI text.
   if path.suffix=='.json':text=json.dumps(json.loads(text),ensure_ascii=False)
   if re.search(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]',text):failures.append(str(path.relative_to(ROOT)))
  self.assertEqual(failures,[], 'Translate release text before packaging: '+', '.join(failures))

 def test_workbench_document_declares_english(self):
  html=(ROOT/'web/workbench.html').read_text(encoding='utf-8')
  self.assertIn('lang="en"',html)
  self.assertIn('LLM Connection',html)
