import os

import httpx
import numpy as np
from fastapi import HTTPException


class LocalAI:
    def __init__(self):
        self.url = os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
        self.chat_model = os.getenv('CHAT_MODEL', 'llama3.2:3b')
        self.embed_model = os.getenv('EMBED_MODEL', 'nomic-embed-text')

    def request(self, path, payload):
        try:
            with httpx.Client(timeout=180, trust_env=False) as client:
                response = client.post(self.url + path, json=payload)
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(503, 'Modelo local indisponivel. Verifique o Ollama e os modelos configurados.') from exc
        try:
            return response.json()
        except ValueError as exc:
            raise HTTPException(502, 'O modelo retornou uma resposta JSON invalida.') from exc

    def embed(self, texts, query=False):
        prefix = 'search_query: ' if query else 'search_document: '
        response = self.request('/api/embed', {
            'model': self.embed_model, 'input': [prefix + t for t in texts], 'truncate': False,
        })
        error = 'Embeddings invalidos retornados pelo modelo.'
        result = response.get('embeddings') if isinstance(response, dict) else None
        if not isinstance(result, list) or not result or len(result) != len(texts):
            raise HTTPException(502, error)
        if any(not isinstance(row, list) or not row for row in result):
            raise HTTPException(502, error)
        if any(len(row) != len(result[0]) or any(type(value) not in (int, float) for value in row)
               for row in result):
            raise HTTPException(502, error)
        try:
            vectors = np.asarray(result, dtype=float)
        except (TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(502, error) from exc
        if not np.isfinite(vectors).all():
            raise HTTPException(502, error)
        scales = np.max(np.abs(vectors), axis=1, keepdims=True)
        if np.any(scales == 0):
            raise HTTPException(502, 'Embedding vazio retornado pelo modelo.')
        # Keep the norm calculation away from overflow and subnormal rounding.
        with np.errstate(under='ignore'):
            vectors = vectors / scales
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        if not np.isfinite(norms).all():
            raise HTTPException(502, error)
        return (vectors / norms).tolist()

    def chat(self, system, text, schema=None):
        payload = {
            'model': self.chat_model, 'stream': False,
            'options': {'temperature': 0, 'num_ctx': 8192, 'num_predict': 650},
            'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': text}],
        }
        if schema:
            payload['format'] = schema
        response = self.request('/api/chat', payload)
        message = response.get('message') if isinstance(response, dict) else None
        if not isinstance(message, dict) or not isinstance(message.get('content'), str):
            raise HTTPException(502, 'Formato de resposta invalido retornado pelo modelo.')
        result = message['content'].strip()
        if not result:
            raise HTTPException(502, 'O modelo retornou uma resposta vazia.')
        return result
