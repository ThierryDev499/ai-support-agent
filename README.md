# AI Support Agent

A local AI service desk with ticket triage, retrieval from an operational knowledge base and human review before response approval. Built by [Thierry Azevedo](https://github.com/ThierryDev499).

![Support inbox with real local analysis](docs/workspace.jpg)

## Problem

Support teams repeatedly classify similar requests and search for the same procedures. This application retrieves relevant articles, asks a local model to classify the ticket and draft a response, then leaves the final decision with the operator.

## Implemented workflow

1. Register a ticket with customer, title, description, initial category and priority.
2. Analyze on demand with local Ollama: category, intent, urgency and priority are generated as validated structured output.
3. Embed the ticket and search the seven-article fictional knowledge base using exact cosine similarity.
4. Generate a response grounded in retrieved articles; reject citations outside the retrieval set.
5. Edit and approve the response. Approval records an audit event but **does not send an email or customer message**.
6. Close or reopen the ticket; inspect history and filter the inbox by priority/status.

All dashboard counts come from SQLite. No sample metrics or model outputs are hardcoded in the application. The **Load sample** action creates a clearly fictitious ticket; it does not fabricate an analysis.

## Stack and architecture

Python 3.11, FastAPI, Pydantic, SQLite, NumPy, Ollama and a dependency-free browser UI.

```text
Ticket -> SQLite -> local query embedding
Knowledge JSON -> Ollama embeddings -> SQLite vector cache
Query + cached vectors -> top-3 cosine retrieval
Ticket + articles -> schema-constrained Ollama response
Validated analysis + citation IDs -> review -> operator approval -> audit history
```

`app/main.py` contains API routes/persistence; `app/ai.py` wraps the local model; `knowledge/articles.json` contains fictional procedures; `web/` is the responsive inbox; `tests/` contains isolated API tests.

## Run

```sh
ollama pull llama3.2:3b
ollama pull nomic-embed-text
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.lock
uvicorn app.main:app --host 127.0.0.1 --port 8103
```

Open http://127.0.0.1:8103, load the sample and select **Analyze with local AI**. Review the cited password-reset procedure, edit the response and approve it. API documentation: http://127.0.0.1:8103/docs.

`.env.example` documents `OLLAMA_URL`, `CHAT_MODEL`, `EMBED_MODEL` and `DATA_DIR`. Default inference uses loopback, no API key or paid API. Model downloads require internet. An unavailable model returns 503 and preserves the ticket for retry; there is no fake AI fallback.

Malformed provider JSON, embedding batches or chat payloads return 502 instead of an internal server error. Failed analysis preserves the ticket's saved fields, previous analysis, reviewed reply and audit history. Valid article embeddings cached before a later failure remain reusable; the cache is separate from ticket approval.

## REST API

| Method   | Route                       | Purpose                                     |
| -------- | --------------------------- | ------------------------------------------- |
| GET      | `/api/health`               | Application/model configuration             |
| GET      | `/api/articles`             | Knowledge base                              |
| GET/POST | `/api/tickets`              | Filter/list/create tickets                  |
| GET      | `/api/tickets/{id}`         | Full detail and audit history               |
| POST     | `/api/tickets/{id}/analyze` | Local classification and RAG suggestion     |
| POST     | `/api/tickets/{id}/approve` | Store an operator-reviewed response         |
| PATCH    | `/api/tickets/{id}/status`  | Reopen, return to review or close           |
| GET      | `/api/dashboard`            | Status/priority counts                      |
| POST     | `/api/samples`              | Idempotent creation of the fictional sample |

```sh
curl -X POST http://127.0.0.1:8103/api/tickets \
  -H 'Content-Type: application/json' \
  -d '{"customer":"Atlas Demo","title":"Link de senha expirado","description":"Meu link de redefinicao expirou. Como solicito outro?"}'
curl -X POST http://127.0.0.1:8103/api/tickets/TICKET_ID/analyze
curl -X POST http://127.0.0.1:8103/api/tickets/TICKET_ID/approve \
  -H 'Content-Type: application/json' \
  -d '{"reply":"Solicite um novo link em Esqueci minha senha. O link expira em 30 minutos."}'
```

`examples/ticket-response.json` contains a real local-model result for the fictional sample, including citations and audit history. Responses may vary between model versions.

## Verification and Docker

```sh
python -m pytest -q
docker compose up --build
```

Tests cover classification/review transitions, editing approval text, filters, validation, unavailable models, invalid citations, malformed provider responses, stable embedding normalization and browser assets. Provider-boundary regressions exercise the real embedding/chat methods with synthetic responses and an HTTP mock transport; live model verification is separate. GitHub Actions runs the test suite. [Verification notes](docs/verification.md) and [mobile screenshot](docs/mobile.jpg).

Docker uses a non-root account, a named data volume and localhost port binding. Ollama runs on the host. On Linux it must be reachable from the Docker bridge. Local Docker execution was not verified while Docker Engine was unavailable.

## Boundaries

- Local single-user application, without authentication, outbound email, live chat or integration with a commercial helpdesk.
- Knowledge content is fictional and must not be used as an actual service policy.
- No multi-tenant isolation, queue or retention policy. Add these plus authentication, TLS and access controls before public deployment.
- A model may misclassify urgency or draft an incorrect response. Source validation verifies article IDs, not factual accuracy. Human review is required.
- Ticket content is treated as untrusted input. The model has no tool execution or external messaging capability; prompt instructions are not a complete defense against prompt injection.
- Request logs do not include ticket text. SQLite stores ticket content, generated analyses and reviewed replies; protect the data directory.
- Exact vector search suits this small knowledge base. It is not an approximate large-scale vector database.

Local-model API follows [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs). Lucide icons: ISC license in `web/LICENSE`.
