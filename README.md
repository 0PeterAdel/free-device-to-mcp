# Free Device to MCP

**Turn your computer into an MCP server — without buying another AI agent.**

A local-first bridge that lets compatible AI assistants request operations on your computer and receive real results through the Model Context Protocol (MCP).

> Experimental development. No stable release or public installer yet.

## Why?
Use your existing chat assistant as the reasoning layer and your own computer as the execution layer. No additional model API key, paid agent or hosted LLM is required by this bridge. The experimental connection uses a free temporary HTTPS tunnel. Client plans, availability and usage limits are controlled by their providers; **ChatGPT Free and Claude Free are not verified**.

## Compatibility
| Environment | Evidence |
|---|---|
| Linux (Omarchy), normal ChatGPT chat | Live M00–M02 proof of concept passed |
| OAuth pairing and fixed diagnostics | Live verified |
| General commands with local approval | M03 local integration assertions passed; live validation pending |
| Windows, macOS | Targeted, not verified |
| Claude web, other MCP clients | Targeted, not verified |

## How it works
AI assistant → HTTPS MCP endpoint → OAuth → local execution policy → OS process → bounded results.
The local dashboard shows pairing information, approvals and execution history. General commands require explicit local approval; there is no automatic administrator access or production-grade sandbox.

## Getting started
Source migration is pending. See [installation](docs/installation.md), [client setup](docs/clients.md), [validation](docs/validation.md), and [security](SECURITY.md). Do not expose the dashboard through a tunnel.

## Contribute
Code, tests, accessibility, translations, docs, and platform reports are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and [ROADMAP.md](ROADMAP.md). Do not post pairing codes, tokens, personal paths or private output.

Licensed under Apache-2.0.
