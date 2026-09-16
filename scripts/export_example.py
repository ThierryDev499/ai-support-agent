"""Export only the explicitly created fictional support fixture."""
import json
from pathlib import Path
import httpx

with httpx.Client(base_url='http://127.0.0.1:8103', trust_env=False) as client:
    tickets = client.get('/api/tickets').json()
    ticket = next(t for t in tickets if t['customer'] == 'Atlas Demo' and t['title'] == 'Link de senha expirado')
    result = client.get('/api/tickets/' + ticket['id']).json()
    assert result['analysis'] and result['analysis']['sources']
    folder = Path('examples')
    folder.mkdir(exist_ok=True)
    (folder / 'ticket-response.json').write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Exported fictional support ticket and real model response.')
