"""Explicit same-origin provider unload; no server lifecycle management."""
import urllib.parse
import urllib.request

def release_model(config):
    enabled = config.get('unload_before_generation', False)
    if type(enabled) is not bool:
        raise ValueError('Unload LLM before generation must be a boolean.')
    if not enabled:
        return
    url = config.get('unload_url', '').strip()
    if not url:
        raise ValueError('Set a model unload URL in LLM connection, or uncheck Unload LLM before generation.')
    source = urllib.parse.urlparse(config['base_url'])
    target = urllib.parse.urlparse(url)
    if target.username or target.password or target.query or target.fragment:
        raise ValueError('Model unload URL must not contain credentials, query parameters or fragments.')
    if (source.scheme, source.hostname, source.port) != (target.scheme, target.hostname, target.port):
        raise ValueError('The optional model unload URL must have the same origin as the LLM URL.')
    request = urllib.request.Request(url, data=b'', method='POST')
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()
