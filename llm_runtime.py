"""OpenAI-compatible authoring with bounded repair and per-call timing receipts."""
import copy
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .llm_config import llm_config

_ledger_lock = threading.Lock()


def parse_object(text):
    text = text.strip()
    text = re.sub(r'^<\|channel\|>final\s*(?:<\|constrain\|>JSON)?<\|message\|>', '', text).strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text).strip()
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError('Expected a JSON object.')
    return value


class LLMClient:
    def __init__(self, config, timing_path):
        self.config = llm_config(config['base_url'], config.get('text_model', ''), config.get('vision_model', ''),
                                 config.get('api_key_env', ''), config.get('timeout_s', 180))
        self.timing_path = Path(timing_path)

    def _record(self, record):
        self.timing_path.parent.mkdir(parents=True, exist_ok=True)
        with _ledger_lock, self.timing_path.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')

    def complete_json(self, stage, system, payload, *, validate, image_url=None, shot_id=None, asset_id=None, max_tokens=3072, rule_manifest=None):
        model = self.config['vision_model' if image_url else 'text_model']
        if not model.strip():
            raise ValueError('Set a vision model for image analysis and a text model for writing.')
        rule_manifest=copy.deepcopy(rule_manifest)
        if rule_manifest is not None:
            version=rule_manifest.get('version','')
            if not isinstance(version,str) or not re.fullmatch('[0-9a-f]{64}',version):raise ValueError('Invalid rule-bundle version.')
            bundles=self.timing_path.parent/'rule-bundles';bundles.mkdir(parents=True,exist_ok=True)
            with _ledger_lock:
                try:
                    with (bundles/(version+'.json')).open('x',encoding='utf-8') as stream:
                        json.dump({'manifest':rule_manifest,'system':system},stream,ensure_ascii=False,indent=2)
                except FileExistsError:pass
        stage_started = time.perf_counter()
        operation_id = uuid.uuid4().hex
        calls = []
        candidate, reason = None, None
        response_type = 'json_object'
        for attempt in range(1, 4):
            facts = copy.deepcopy(payload)
            if reason:
                facts['repair'] = {'reason': reason,
                                   'instruction': 'Return a complete repaired JSON object. Preserve the supplied references and authored intent.'}
            content = json.dumps(facts, ensure_ascii=False)
            if image_url:
                content = [{'type': 'text', 'text': content}, {'type': 'image_url', 'image_url': {'url': image_url}}]
            system_message=system
            if reason:
                system_message+='\nValidation repair: '+reason+'\nCorrect this error in the complete JSON response. Keep the authored facts; do not repeat the invalid candidate unchanged.'
            messages=[{'role': 'system', 'content': system_message}, {'role': 'user', 'content': content}]
            if reason and candidate:
                try:
                    previous=json.dumps(parse_object(candidate),ensure_ascii=False)
                except (ValueError,TypeError):
                    previous=candidate
                messages.extend([{'role':'assistant','content':previous},
                    {'role':'user','content':'The previous JSON failed validation: '+reason+'\nReturn a complete corrected JSON object. Follow the original authored facts and the system instructions.'}])
            body = {'model': model, 'messages': messages,
                    'max_tokens': max_tokens, 'temperature': 0.15, 'stream': False,
                    'response_format': {'type': response_type}}
            if 'qwen' in model.lower():
                body['chat_template_kwargs'] = {'enable_thinking': False}
            headers = {'Content-Type': 'application/json'}
            env_name = self.config.get('api_key_env')
            if env_name:
                key = os.environ.get(env_name)
                if not key:
                    raise ValueError(f'API key environment variable {env_name} is not set.')
                headers['Authorization'] = 'Bearer ' + key
            request = urllib.request.Request(self.config['base_url'] + '/chat/completions',
                data=json.dumps(body, ensure_ascii=False).encode(), headers=headers, method='POST')
            started = time.perf_counter()
            record = {'id': uuid.uuid4().hex, 'operation_id': operation_id, 'stage': stage, 'attempt': attempt,
                      'model': model, 'base_url': self.config['base_url'], 'shot_id': shot_id, 'asset_id': asset_id,
                      'started_at': datetime.now(timezone.utc).isoformat(), 'success': False}
            if rule_manifest is not None:record['rule_bundle']=copy.deepcopy(rule_manifest)
            response = None
            try:
                with urllib.request.urlopen(request, timeout=self.config['timeout_s']) as stream:
                    response = json.load(stream)
                record['elapsed_ms'] = round((time.perf_counter() - started) * 1000, 2)
                record['usage'] = response.get('usage', {})
                choices = response.get('choices') or []
                if not choices:
                    raise ValueError('Model returned no choices.')
                if choices[0].get('finish_reason') in {'length', 'max_tokens'}:
                    raise ValueError('Model response was truncated. No partial result was applied.')
                candidate = choices[0].get('message', {}).get('content') or ''
                responses = self.timing_path.parent / 'responses'
                responses.mkdir(parents=True, exist_ok=True)
                (responses / f'{operation_id}-{attempt}.json').write_text(json.dumps({
                    'stage': stage, 'model': model, 'content': candidate, 'usage': response.get('usage', {}),
                    **({'rule_bundle':rule_manifest} if rule_manifest is not None else {})},
                    ensure_ascii=False, indent=2), encoding='utf-8')
                value = validate(parse_object(candidate))
                record['success'] = True
                calls.append(record)
                self._record(record)
                return {'value': value, 'timing': {'stage': stage, 'model': model, 'calls': calls,
                        'llm_ms': round(sum(c['elapsed_ms'] for c in calls), 2),
                        'total_ms': round((time.perf_counter() - stage_started) * 1000, 2),
                        **({'rule_bundle':copy.deepcopy(rule_manifest)} if rule_manifest is not None else {})}}
            except Exception as exc:
                record.setdefault('elapsed_ms', round((time.perf_counter() - started) * 1000, 2))
                if isinstance(exc, urllib.error.HTTPError):
                    detail = exc.read(4096).decode(errors='replace')
                    exc.close()
                    try:
                        detail = json.loads(detail).get('error', detail)
                    except (ValueError, AttributeError):
                        pass
                    if isinstance(detail, dict):
                        detail = detail.get('message', str(detail))
                    detail = ' '.join(str(detail).split())[:400]
                    record['error'] = f'HTTP {exc.code}: {detail}'
                else:
                    record['error'] = str(exc)[:500]
                calls.append(record)
                self._record(record)
                if (isinstance(exc, urllib.error.HTTPError) and exc.code == 400 and attempt == 1
                        and 'response_format' in detail and ('text' in detail or 'not support' in detail.lower())):
                    response_type = 'text'
                    continue
                if (isinstance(exc, (urllib.error.URLError, TimeoutError)) or 'truncated' in str(exc).lower()
                        or attempt >= (3 if response_type == 'text' else 2)):
                    raise ValueError(f'{stage} failed: {record["error"].rstrip(".")}. Existing draft/prompt was kept.') from exc
                reason = str(exc)
