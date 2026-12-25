"""Microsoft Foundry or the LiteLLM gateway over the OpenAI-compatible v1 API: embeddings and one strict-JSON answer."""
import json

from .http import request
from .models import EMBEDDING_DIM

BATCH = 200


def _post(settings, path: str, body: dict) -> dict:
    _, _, res = request('POST', f'{settings.model_endpoint.rstrip("/")}{settings.model_api_path}/{path}', body=body, retries=4,
                        headers={'Content-Type': 'application/json', 'api-key': settings.model_api_key})
    return res


def embed(settings, texts: list[str]) -> tuple[list[list[float]], int]:
    """Returns (vectors, tokens)."""
    vectors, tokens = [], 0
    for i in range(0, len(texts), BATCH):
        res = _post(settings, 'embeddings', {'model': settings.model_embeddings_deployment, 'input': texts[i:i + BATCH],
                                             'dimensions': EMBEDDING_DIM})
        vectors += [d['embedding'] for d in sorted(res['data'], key=lambda d: d['index'])]
        tokens += res['usage']['total_tokens']
    return vectors, tokens


def respond(settings, *, instructions: str, input: list, tools: list) -> dict:
    """One turn of the Responses API with function tools; returns the raw response."""
    return _post(settings, 'responses', {
        'model': settings.model_name, 'instructions': instructions, 'input': input, 'tools': tools, 'parallel_tool_calls': True,
        'reasoning': {'effort': 'low'}, 'max_output_tokens': 4000, 'store': False})


def output_text(output: list) -> str:
    return ''.join(c['text'] for o in output if o.get('type') == 'message' for c in o['content'] if c.get('type') == 'output_text')


def structured(settings, *, instructions: str, content: str, schema: dict) -> tuple[dict, int]:
    """Returns (parsed JSON, tokens)."""
    res = _post(settings, 'responses', {
        'model': settings.model_name, 'instructions': instructions, 'input': content,
        'reasoning': {'effort': 'low'}, 'max_output_tokens': 8000, 'store': False,
        'text': {'format': {'type': 'json_schema', 'name': 'result', 'strict': True, 'schema': schema}}})
    text = ''.join(c['text'] for o in res['output'] if o.get('type') == 'message'
                   for c in o['content'] if c.get('type') == 'output_text')
    if res.get('status') != 'completed' or not text:
        raise RuntimeError(f'incomplete LLM answer: {res.get("incomplete_details") or res.get("status")}')
    return json.loads(text), res['usage']['total_tokens']
