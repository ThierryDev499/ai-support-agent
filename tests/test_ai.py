import json

import httpx
import numpy as np
import pytest
from fastapi import HTTPException

from app.ai import LocalAI


@pytest.fixture(autouse=True)
def isolated_provider_configuration(monkeypatch):
    monkeypatch.setenv('OLLAMA_URL', 'http://provider.test')
    monkeypatch.setenv('CHAT_MODEL', 'fictional-chat-model')
    monkeypatch.setenv('EMBED_MODEL', 'fictional-embedding-model')


@pytest.mark.parametrize('response,texts', [
    (None, ['one']),
    ([], ['one']),
    ({}, ['one']),
    ({'embeddings': None}, ['one']),
    ({'embeddings': {'vector': [1, 0]}}, ['one']),
    ({'embeddings': []}, ['one']),
    ({'embeddings': [[1, 0]]}, ['one', 'two']),
    ({'embeddings': [1, 0]}, ['one', 'two']),
    ({'embeddings': [[1, 0], [1]]}, ['one', 'two']),
    ({'embeddings': [[]]}, ['one']),
    ({'embeddings': [[None, 1]]}, ['one']),
    ({'embeddings': [[True, 1]]}, ['one']),
    ({'embeddings': [['1', '0']]}, ['one']),
    ({'embeddings': [[float('nan'), 1]]}, ['one']),
    ({'embeddings': [[float('inf'), 1]]}, ['one']),
    ({'embeddings': [[10 ** 1000, 1]]}, ['one']),
    ({'embeddings': [[0, 0]]}, ['one']),
])
def test_invalid_embeddings_are_provider_errors(monkeypatch, response, texts):
    monkeypatch.setattr(LocalAI, 'request', lambda *args: response)
    with pytest.raises(HTTPException) as error:
        LocalAI().embed(texts)
    assert error.value.status_code == 502


def test_valid_embeddings_keep_order_and_unit_norm(monkeypatch):
    calls = []

    def response(self, path, payload):
        calls.append((path, payload))
        return {'embeddings': [[3, 4], [0, -2]]}

    monkeypatch.setattr(LocalAI, 'request', response)
    vectors = LocalAI().embed(['first', 'second'], query=True)
    np.testing.assert_allclose(vectors, [[0.6, 0.8], [0, -1]])
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), [1, 1])
    assert calls[0][0] == '/api/embed'
    assert calls[0][1]['input'] == ['search_query: first', 'search_query: second']
    assert calls[0][1]['truncate'] is False


@pytest.mark.parametrize('vector,expected', [
    ([1e308, 1e308], [2 ** -0.5, 2 ** -0.5]),
    ([2e-162, 0], [1, 0]),
    ([1e-300, -1e-300], [2 ** -0.5, -(2 ** -0.5)]),
    ([5e-324, 0], [1, 0]),
])
def test_extreme_finite_vectors_are_normalized_without_numeric_corruption(monkeypatch, vector, expected):
    monkeypatch.setattr(LocalAI, 'request', lambda *args: {'embeddings': [vector]})
    vectors = LocalAI().embed(['Fictional source.'])
    np.testing.assert_allclose(vectors[0], expected, rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), [1], rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize('response', [
    None, [], {}, {'message': None}, {'message': []},
    {'message': {}}, {'message': {'content': None}},
    {'message': {'content': 42}}, {'message': {'content': ['text']}},
    {'message': {'content': ''}}, {'message': {'content': ' \n\t '}},
])
def test_invalid_chat_payloads_are_provider_errors(monkeypatch, response):
    monkeypatch.setattr(LocalAI, 'request', lambda *args: response)
    with pytest.raises(HTTPException) as error:
        LocalAI().chat('Use the support evidence.', 'A fictional customer question.')
    assert error.value.status_code == 502


def test_chat_preserves_nonempty_text_and_passes_structured_output_schema(monkeypatch):
    schema = {'type': 'object', 'properties': {'category': {'type': 'string'}}}
    content = '{"category":"password"}'
    calls = []

    def response(self, path, payload):
        calls.append((path, payload))
        return {'message': {'content': ' ' + content + '\n'}}

    monkeypatch.setattr(LocalAI, 'request', response)
    assert LocalAI().chat('Use the source.', 'Fictional source.', schema) == content
    assert calls[0][0] == '/api/chat'
    assert calls[0][1]['format'] == schema
    assert calls[0][1]['stream'] is False


@pytest.mark.parametrize('failure,expected_status', [
    ('invalid-json', 502), ('http-error', 503), ('timeout', 503),
])
def test_request_distinguishes_bad_payloads_from_unavailable_provider(monkeypatch, failure, expected_status):
    original_client = httpx.Client

    def handler(request):
        if failure == 'timeout':
            raise httpx.ReadTimeout('Synthetic provider timeout.', request=request)
        return httpx.Response(500 if failure == 'http-error' else 200, content=b'not-json')

    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: original_client(
        transport=httpx.MockTransport(handler), **kwargs))
    with pytest.raises(HTTPException) as error:
        LocalAI().request('/api/embed', {'input': ['Fictional source.']})
    assert error.value.status_code == expected_status


def test_request_returns_valid_json_without_a_real_transport(monkeypatch):
    original_client = httpx.Client
    result = {'embeddings': [[3, 4]]}
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=result)

    monkeypatch.setattr(httpx, 'Client', lambda **kwargs: original_client(
        transport=httpx.MockTransport(handler), **kwargs))
    assert LocalAI().request('/api/embed', {'input': ['Fictional source.']}) == result
    assert len(calls) == 1
    assert calls[0].url.path == '/api/embed'
    assert json.loads(calls[0].content) == {'input': ['Fictional source.']}
