from types import SimpleNamespace

from app import foundry


def _url_called(monkeypatch, **settings):
    seen = {}

    def fake_request(method, url, **kwargs):
        seen['url'], seen['headers'] = url, kwargs['headers']
        return 200, {}, {'data': [{'index': 0, 'embedding': [0.5]}], 'usage': {'total_tokens': 1}}

    monkeypatch.setattr(foundry, 'request', fake_request)
    foundry.embed(SimpleNamespace(model_embeddings_deployment='m', model_api_key='k', **settings), ['x'])
    return seen


def test_foundry_path_is_the_default(monkeypatch):
    seen = _url_called(monkeypatch, model_endpoint='https://res.services.ai.azure.com/', model_api_path='/openai/v1')
    assert seen['url'] == 'https://res.services.ai.azure.com/openai/v1/embeddings'
    assert seen['headers']['api-key'] == 'k'


def test_gateway_path_replaces_the_foundry_path(monkeypatch):
    seen = _url_called(monkeypatch, model_endpoint='http://host.docker.internal:8040', model_api_path='/v1')
    assert seen['url'] == 'http://host.docker.internal:8040/v1/embeddings'


def test_settings_default_to_the_foundry_path():
    from app.config import Settings
    assert Settings(database_url='x').model_api_path == '/openai/v1'
