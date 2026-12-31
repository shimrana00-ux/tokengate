# TokenGate

**An LLM routing and data-screening proxy with a hands-on browser demonstration.**

[![Live demo](https://img.shields.io/badge/Live-demo-2ea44f)](https://shimrana00-ux.github.io/tokengate/) [![Source](https://img.shields.io/badge/Source-GitHub-181717)](https://github.com/shimrana00-ux/tokengate)

TokenGate explores a practical gateway for model applications: screen prompts for sensitive content, apply tenant-aware usage limits, and route simpler requests toward lower-cost models while reserving stronger models for harder work.

## Try it first

**[Open the interactive TokenGate demo](https://shimrana00-ux.github.io/tokengate/)**

The hosted page is explicitly a **client-side demonstration**. It locally mints a limited-use pass, gates a simulated routing console, screens sample prompts, and displays a demo activity log. It does not call a model provider, enforce server-side authorization, or transmit prompt data. Do not enter real secrets or personal information.

## What is in this repository

The `tokengate/` directory contains the separate server-side implementation, including `tokengate.py`, `server.py`, a frontend, SQLite schema, tests, and Docker files.

The live page and the backend have different trust boundaries: the browser demo illustrates the interaction; only a separately configured server deployment can enforce server-side controls.

## Run the server locally

From the repository root:

```bash
cd tokengate
python3 server.py
```

Use the repository's Docker files when you want to explore its containerized setup. Review the source and configuration before exposing any service to a network.

## Security and limitations

- Treat the hosted browser experience as a simulation, not an authorization or security boundary.
- Do not place production API keys, credentials, or personal data in the public demo.
- A production deployment requires server-side configuration, secret management, authentication, network controls, and independent security review.
- Model routing and cost outcomes must be measured against the actual provider configuration; this repository README makes no savings or security certification claims.

## License

MIT — see [tokengate/LICENSE](tokengate/LICENSE).
