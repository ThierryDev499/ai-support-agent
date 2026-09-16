import json
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from app.main import app
from app.ai import LocalAI


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('DATA_DIR', str(tmp_path))
    monkeypatch.setattr(LocalAI, 'embed', lambda self,texts,query=False: [[1.,0.] for _ in texts])
    monkeypatch.setattr(LocalAI, 'chat', lambda *args: json.dumps({'category':'password','intent':'Reset password','urgency':'medium','priority':'normal','suggested_reply':'Request a new password reset link; it expires after 30 minutes.','source_ids':[1]}))
    with TestClient(app) as client:
        yield client


def test_full_review_flow(client):
    ticket=client.post('/api/samples').json(); id=ticket['id']
    assert client.post('/api/tickets/'+id+'/approve',json={'reply':'This must not be approved yet.'}).status_code==409
    analysis=client.post('/api/tickets/'+id+'/analyze')
    assert analysis.status_code==200
    assert analysis.json()['analysis']['sources'][0]['id']==1
    approved=client.post('/api/tickets/'+id+'/approve',json={'reply':'Edited by an operator: please request a new reset link.'})
    assert approved.json()['status']=='approved'
    assert approved.json()['history'][-1]['kind']=='approved'
    assert client.post('/api/tickets/'+id+'/analyze').status_code==409
    assert len(client.get('/api/tickets?status=approved&priority=normal').json())==1
    assert client.get('/api/tickets?status=new').json()==[]
    assert client.patch('/api/tickets/'+id+'/status',json={'status':'closed'}).json()['status']=='closed'


def test_validation_and_not_found(client):
    assert client.post('/api/tickets',json={'title':'x'}).status_code==422
    assert client.get('/api/tickets/missing').status_code==404
    assert client.get('/api/tickets?priority=urgent').status_code==422
    assert len(client.get('/api/articles').json())==7
    assert 'text/javascript' in client.get('/static/app.js').headers['content-type']


def test_invalid_citation_keeps_ticket_unchanged(client,monkeypatch):
    ticket=client.post('/api/samples').json()
    monkeypatch.setattr(LocalAI,'chat',lambda *args:json.dumps({'category':'password','intent':'Reset','urgency':'medium','priority':'normal','suggested_reply':'Reset instructions here.','source_ids':[999]}))
    assert client.post('/api/tickets/'+ticket['id']+'/analyze').status_code==502
    assert client.get('/api/tickets/'+ticket['id']).json()['status']=='new'


def test_model_outage_preserves_ticket(client,monkeypatch):
    ticket=client.post('/api/samples').json()
    def fail(*args,**kwargs):raise HTTPException(503,'offline')
    monkeypatch.setattr(LocalAI,'embed',fail)
    assert client.post('/api/tickets/'+ticket['id']+'/analyze').status_code==503
    assert client.get('/api/tickets/'+ticket['id']).json()['analysis'] is None
