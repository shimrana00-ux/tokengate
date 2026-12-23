# TokenGate — LLM Cost Router & PII Guardrail Proxy

TokenGate is a lightweight API gateway that routes prompts, blocks selected sensitive patterns, records tenant-scoped usage, and enforces daily spend limits.

## Security model

- All routes except `/health` require a tenant API key in `Authorization: Bearer <key>`.
- API keys are stored as SHA-256 hashes in `api_keys`; plaintext keys are never written to SQLite.
- Bootstrap the first key with environment variables before starting the server:
  ```bash
  export TOKENGATE_DEFAULT_TENANT="acme_prod"
  export TOKENGATE_API_KEY="replace-with-a-long-random-secret"
  python3 server.py
  ```
- The bootstrap key is inserted for the configured tenant on startup. Rotate it by revoking the old row in `api_keys` and bootstrapping a new key.
- The tenant is derived from the API key. A caller-supplied `tenant` field is ignored, preventing tenant impersonation.
- `/v1/logs` returns only the authenticated tenant's logs.
- Request bodies are limited to 64 KiB; prompts are limited to 20,000 characters.
- Daily budget enforcement uses the tenant's configured `daily_budget_usd` and the current UTC date.

## Quick start

```bash
cd tokengate
export TOKENGATE_API_KEY="replace-with-a-long-random-secret"
python3 server.py
```

```bash
curl -X POST http://localhost:8080/v1/route \
  -H "Authorization: Bearer $TOKENGATE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Summarize this support ticket"}'
```

## Run tests

```bash
python3 -m unittest discover -s tests -v
```

## Docker

Set `TOKENGATE_API_KEY` in the environment before running the container. Do not commit real keys to the repository.

## License

MIT © 2026
