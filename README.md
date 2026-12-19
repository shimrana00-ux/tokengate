# TokenGate — LLM Cost Router & Guardrail Simulator

TokenGate contains two separate pieces:

- **Browser simulator:** root `index.html`, a standalone dashboard for exploring routing choices, illustrative costs, and PII guardrail behavior. It runs in any modern browser and stores demo state locally.
- **Local Python API prototype:** `tokengate/server.py`, a development backend with SQLite telemetry. It is not production-ready or safe to expose publicly yet.

## Browser demo

Open `index.html` directly or host it with GitHub Pages. The demo does not call model providers, issue real API keys, enforce production budgets, or protect live prompts. Its cost figures are illustrative. Do not enter real secrets or personal data.

## Run the local API prototype

From the `tokengate` directory:

```bash
python3 server.py
python3 -m unittest discover -s tests -v
```

The local API listens on port 8080 by default. Treat it as a development prototype only. Before any public deployment, it needs tenant authentication, server-side API-key hashing and revocation, enforced per-tenant budgets, policy enforcement, request-size and JSON validation, and access-controlled telemetry. The current demo UI is not connected to this API.

## Free browser hosting

A GitHub Pages workflow is included for the static simulator. After merging this branch to `main`, select **GitHub Actions** under Settings → Pages. The simulator will then be available at `https://shimrana00-ux.github.io/tokengate/` after deployment.

MIT License.
