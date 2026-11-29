# Free Device to MCP

**Turn your computer into an MCP server — without buying another AI agent.**

A local-first bridge that lets compatible AI assistants request operations on your computer and receive real results through the Model Context Protocol (MCP).

> Experimental development. No stable release or public installer yet.

## Why?
Use your existing chat assistant as the reasoning layer and your own computer as the execution layer. No additional model API key, paid agent or hosted LLM is required by this bridge. The experimental connection uses an assigned ngrok HTTPS hostname. Client plans, availability and usage limits are controlled by their providers; **ChatGPT Free and Claude Free are not verified**.

## Compatibility
| Environment | Evidence |
|---|---|
| Linux (Omarchy), normal ChatGPT chat | Live M00–M03.2 proof of concept passed |
| OAuth pairing and fixed diagnostics | Live verified |
| General commands with local approval | M03 and M03.2 live verified on Linux |
| Windows, macOS | Prior runtime smoke tests passed in CI; portable diagnostics and full client/app validation tracked separately |
| Claude web, other MCP clients | Targeted, not verified |

## How it works
AI assistant → HTTPS MCP endpoint → OAuth → local execution policy → OS process → bounded results.
The local dashboard shows pairing information, approvals and execution history. General commands default to explicit local review. M03.3 also contains an experimental, locally selected, time-limited Full Access mode; this is not a sandbox or a privilege boundary. Prefer Need Review. No automatic administrative elevation is implemented.

## Getting started
The experimental runtime is [available here](prototype/free_device_to_mcp.py). See [installation](docs/installation.md), [client setup](docs/clients.md), [validation](docs/validation.md), and [security](SECURITY.md). Do not expose the dashboard through a tunnel.

## Contribute
Code, tests, accessibility, translations, docs, and platform reports are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and [ROADMAP.md](ROADMAP.md). Do not post pairing codes, tokens, personal paths or private output.

Licensed under Apache-2.0.

### Quick start (configured ngrok account)

Run `python3 start.py` from the repository root. The launcher reuses a matching local tunnel or starts one and opens the dashboard. See installation documentation for prerequisites and session expiry limitations.

### Linux desktop setup (experimental)

Run `./setup` as a regular user, then `freemcp run`, `freemcp status`, `freemcp stop` or search Free Device to MCP in your application menu. Native GTK/WebKitGTK shell and systemd user service are Linux-only. No automatic startup or automatic elevation. See installation guide.
