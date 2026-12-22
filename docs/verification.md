# Verification - 2026-09-16

- Four automated tests passed, covering the review lifecycle, validation, model outages and citation integrity.
- Live Ollama run used `nomic-embed-text` and `llama3.2:3b`.
- Initial classification of an expired-password-link request was wrong (`system`). Added explicit category definitions and reran; final category was `password`, intent `reset_password`, citing the password article.
- The generated reply still needed a procedural correction. The operator-edited reply directs the user to the documented password-reset action. Approval persisted that exact text and an audit event. No customer message was sent.
- This demonstrates a reviewed-assistance workflow, not a claim of autonomous or perfect support resolution.
- Desktop 1366x900 and mobile 390x844 inspected: no page-level horizontal overflow and no console errors/warnings.
- Screenshots show the actual approved fictional ticket. The exported API fixture preserves both generated analyses and the reviewed reply.
- Docker configuration provided; local container execution unverified because Docker Engine was unavailable.

## Provider response validation — 2026-12-22

- Reproduced an uncaught `ValueError` from an irregular embedding batch. The client now validates response envelopes, rectangular numeric vectors and non-empty chat text before returning data to the analysis pipeline.
- Invalid provider JSON or payloads produce controlled 502 responses. HTTP failures and timeouts remain 503. Valid vectors are scaled before normalization to handle both large and very small finite components correctly.
- Failure checks exercise the real embedding and chat methods with synthetic provider responses. They verify preservation of the saved ticket, previous analysis, operator-reviewed reply and audit history at the knowledge-cache, query-embedding and chat stages.
- Article embeddings are an independent reusable cache: a valid cache may remain populated after a later query or generation failure. The ticket is updated only after its output and citations pass validation.
- This verification uses HTTP mock transport and isolated temporary databases, without model inference, downloads or external messages. The earlier live-model check above was not repeated.
- Full suite on Windows/Python 3.11.9: `python -m pytest -q` passed all 48 tests, with two dependency deprecation warnings. No dependency versions were changed.
