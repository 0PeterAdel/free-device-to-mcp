# Free Device to MCP

**Your AI assistant. Your computer. Real execution.**

FreeMCP is an experimental local device bridge that connects compatible AI assistants to a computer through the Model Context Protocol (MCP). Use your existing assistant as the reasoning layer and your own machine as the execution layer, without buying a separate agent or supplying an additional model API key.

[![CI](https://github.com/0PeterAdel/free-device-to-mcp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/0PeterAdel/free-device-to-mcp/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
[![Status](https://img.shields.io/badge/status-experimental-orange)](ROADMAP.md)

> Public experimental development. No stable release, public marketplace listing, or independent security certification yet.

## What it does

- Authenticated MCP over an assigned, stable ngrok HTTPS hostname.
- Local command review by default; optional, locally confirmed Full Access with configurable duration.
- Asynchronous command jobs, bounded FIFO queue, logical workspaces, live output, cancellation, recent job recovery and optional workspace-scoped request deduplication.
- Locally granted project folder access (POSIX) and on-demand screenshots with temporary permission in the open Linux Wayland app; optional individual shares. Provider attachment import remains pending.
- Authenticated capability discovery and workflow instructions for MCP clients.
- Optional POSIX private job result archive (disabled by default); bounded restart recovery after fresh OAuth for the same paired client. No automatic replay.
- Compact Linux desktop window with Glass Light, Glass Dark and System appearance.
- Interactive Linux setup, systemd user service with optional sign-in startup, app-menu shortcut and CLI.
- Portable read-only diagnostics on Linux, Windows and macOS.

## Get started — Linux

Requires Python 3.11+, a systemd user session and an ngrok account. Setup checks native desktop dependencies and can install missing packages with local consent. Run as a regular user, preferably in a dedicated test environment.

```sh
git clone https://github.com/0PeterAdel/free-device-to-mcp.git
cd free-device-to-mcp
./setup
freemcp run
freemcp app
```

**During setup:** accept the missing dependency prompts. Your browser opens the ngrok token page; paste either the raw Authtoken or the entire `ngrok config add-authtoken ...` command. Then copy your assigned free development domain from the Domains page (hostname or HTTPS URL). Do not manually start an ngrok endpoint.

![Illustrated ngrok setup guide](docs/images/ngrok-setup.svg)

Search **Free Device to MCP** in your application menu after setup.

| Command | Purpose |
| --- | --- |
| `freemcp run` | Start local user service |
| `freemcp status` | Inspect service status |
| `freemcp stop` | Stop local bridge |
| `freemcp app` | Open desktop window |
| `freemcp logs` | Read service logs |
| `freemcp uninstall` | Remove managed installation |

Choose your provider in [the illustrated client guide](docs/clients.md): [ChatGPT](docs/clients.md#chatgpt-normal-chat--experimental-verified-flow) or [Gemini Web (experimental)](docs/clients.md#gemini-web--experimental). Connect your existing assistant to the assigned HTTPS hostname with /mcp appended. Complete OAuth with the one-time code shown locally. Never share that code or your ngrok credentials.

For portable development mode and updates, see [installation](docs/installation.md).

## How it works

```mermaid
flowchart LR
    A[AI assistant] -->|HTTPS MCP| B[ngrok]
    B --> C[OAuth and MCP runtime]
    C --> D[Local execution policy]
    D --> E[Bounded command jobs]
    E --> F[Local OS]
    G[Desktop dashboard] -->|Local review and cancellation| D
    E -->|Status and output| C
```

The dashboard is loopback-only and must not be tunneled. Full Access is not a sandbox or administrator authorization; approved processes have the OS user's permissions. Need Review is recommended.

## Compatibility and evidence

| Environment | Status |
| --- | --- |
| Omarchy Linux, normal ChatGPT chat | Live OAuth, diagnostics, reviewed commands and 30- and 60-second asynchronous execution verified |
| Linux desktop setup | Installed on maintainer device; systemd installation defect corrected; latest UI and lifecycle still need full validation |
| Windows, macOS | Portable runtime/diagnostic tests pass in CI; native installation and end-to-end provider tests pending |
| Gemini Web | Experimental OAuth callback and UI support; real-provider pairing and execution not verified; eligibility restrictions apply |
| Claude and other MCP clients | Not supported by current OAuth callback policy |
| Free AI client tiers | **ChatGPT Free and Claude Free are not verified** |

Previous runtime regression runs passed six CI jobs across Python 3.11/3.13 and three operating systems. New workspace and sharing functionality requires real provider validation. See [validation evidence](docs/validation.md).

The bridge does not require a separate paid model API. ngrok and client plans, eligibility and usage limits remain subject to their providers.

## Documentation

| Guide | Contents |
| --- | --- |
| [Installation](docs/installation.md) | Setup, CLI, updates, settings and reconnect |
| [Client setup](docs/clients.md) | OAuth and supported providers |
| [Execution guide](docs/execution.md) | Jobs, timeouts, live output and recovery |
| [Device workspaces](docs/device-workspaces.md) | Capability discovery, queues, approved sharing and planned durable recovery |
| [Desktop](docs/desktop-discovery.md) | App discovery and native shell |
| [Validation](docs/validation.md) | Real-device and CI evidence |
| [Security](SECURITY.md) | Threat boundaries and release gates |
| [Roadmap](ROADMAP.md) | Current progress and remaining work |

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md), [GOVERNANCE.md](GOVERNANCE.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Report security issues privately as described in [SECURITY.md](SECURITY.md). Do not publish private command output, pairing codes, tokens or device identifiers.

Licensed under [Apache-2.0](LICENSE).
