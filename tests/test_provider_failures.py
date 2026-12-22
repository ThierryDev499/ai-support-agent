import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.ai import LocalAI
from app.main import app, db


def provider_response(state):
    """Stub only transport responses; leave LocalAI.embed and LocalAI.chat real."""
    def response(self, path, payload):
        if path == '/api/embed':
            inputs = payload['input']
            assert inputs
            if all(text.startswith('search_document: ') for text in inputs):
                stage = 'knowledge'
            else:
                assert all(text.startswith('search_query: ') for text in inputs)
                stage = 'query'
            state['calls'].append(stage)
            if state['failure'] == stage:
                if stage == 'knowledge':
                    assert len(inputs) > 1, 'The KB fixture must exercise a genuinely irregular batch.'
                    return {'embeddings': [[1, 0]] + [[1] for _ in inputs[1:]]}
                return {'embeddings': [[False, 1] for _ in inputs]}
            return {'embeddings': [[3, 4] for _ in inputs]}

        assert path == '/api/chat'
        state['calls'].append('chat')
        if state['failure'] == 'chat':
            return {'message': {'content': 42}}
        return {'message': {'content': json.dumps({
            'category': 'password', 'intent': 'Reset password', 'urgency': 'medium',
            'priority': 'normal',
            'suggested_reply': 'Request a new password reset link; it expires after 30 minutes.',
            'source_ids': [1],
        })}}
    return response


@pytest.mark.parametrize('baseline_kind', ['fresh', 'approved-then-reopened'])
@pytest.mark.parametrize('failure_stage', ['knowledge', 'query', 'chat'])
def test_provider_failure_preserves_the_entire_ticket_and_history(tmp_path, monkeypatch, baseline_kind, failure_stage):
    monkeypatch.setenv('DATA_DIR', str(tmp_path))
    monkeypatch.setenv('OLLAMA_URL', 'http://provider.test')
    monkeypatch.setenv('CHAT_MODEL', 'fictional-chat-model')
    monkeypatch.setenv('EMBED_MODEL', 'fictional-embedding-model')
    provider = {'failure': None, 'calls': []}
    monkeypatch.setattr(LocalAI, 'request', provider_response(provider))

    # Do not use test_api.py's client fixture: it replaces embed/chat and bypasses these guards.
    with TestClient(app) as client:
        created = client.post('/api/samples')
        assert created.status_code == 201
        path = '/api/tickets/' + created.json()['id']
        reviewed_reply = 'Reviewed by the fictional operator: request a new link through the reset page.'
        if baseline_kind == 'approved-then-reopened':
            analyzed = client.post(path + '/analyze')
            assert analyzed.status_code == 200
            assert analyzed.json()['status'] == 'review'
            assert analyzed.json()['analysis']['sources'][0]['id'] == 1
            approved = client.post(path + '/approve', json={'reply': reviewed_reply})
            assert approved.status_code == 200
            assert approved.json()['status'] == 'approved'
            assert approved.json()['reply'] == reviewed_reply
            reopened = client.patch(path + '/status', json={'status': 'new'})
            assert reopened.status_code == 200

        baseline = client.get(path).json()
        assert baseline['status'] == 'new'
        if baseline_kind == 'fresh':
            assert baseline['analysis'] is None
            assert baseline['reply'] == ''
        else:
            assert baseline['analysis']['suggested_reply'] != reviewed_reply
            assert baseline['reply'] == reviewed_reply
            assert any(event['kind'] == 'approved' for event in baseline['history'])

        if failure_stage == 'knowledge':
            # Force a cache rebuild only in this isolated test DB, even after a prior successful review.
            with db() as connection:
                connection.execute('UPDATE articles SET vector=NULL,model=NULL')
        provider['calls'].clear()
        provider['failure'] = failure_stage
        failed = client.post(path + '/analyze')
        assert failed.status_code == 502
        assert provider['calls'][-1] == failure_stage
        if failure_stage != 'chat':
            assert 'chat' not in provider['calls'], 'Invalid vectors must stop before response generation.'
        assert client.get(path).json() == baseline

        # Ticket preservation does not imply total DB rollback: valid KB cache writes may
        # precede a query/chat failure, whereas a malformed KB batch must not be cached.
        with db() as connection:
            cache = list(connection.execute('SELECT vector,model FROM articles'))
        if failure_stage == 'knowledge':
            assert all(row['vector'] is None and row['model'] is None for row in cache)
        else:
            assert cache and all(row['model'] == 'fictional-embedding-model' for row in cache)
            for row in cache:
                np.testing.assert_allclose(json.loads(row['vector']), [0.6, 0.8])

        provider['failure'] = None
        retry = client.post(path + '/analyze')
        assert retry.status_code == 200
        assert retry.json()['status'] == 'review'
        assert retry.json()['analysis']['sources'][0]['id'] == 1
        approved = client.post(path + '/approve', json={'reply': reviewed_reply})
        assert approved.status_code == 200
        assert approved.json()['status'] == 'approved'
        assert approved.json()['reply'] == reviewed_reply
        assert approved.json()['history'][-1]['kind'] == 'approved'
