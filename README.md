<h1 align="center">FreeMCP</h1>

<p align="center"><strong>Your AI assistant. Your computer. Real execution.</strong></p>

<p align="center">
  An open-source, self-hosted Model Context Protocol (MCP) bridge that connects ChatGPT, Claude and Gemini to your own computer — run terminal commands, inspect project files, request screenshots and manage long-running jobs with local approval.
</p>

<p align="center">
  <a href="https://github.com/0PeterAdel/free-device-to-mcp/actions/workflows/ci.yml"><img alt="Foundation CI" src="https://github.com/0PeterAdel/free-device-to-mcp/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="LICENSE"><img alt="Apache-2.0 license" src="https://img.shields.io/badge/License-Apache--2.0-blue"></a>
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB">
  <img alt="Linux desktop" src="https://img.shields.io/badge/Desktop-Linux-64748b">
  <a href="ROADMAP.md"><img alt="Experimental status" src="https://img.shields.io/badge/Status-Experimental-orange"></a>
</p>

<p align="center">
  <a href="#quick-start--linux">Quick start</a> ·
  <a href="#what-you-can-do">Features</a> ·
  <a href="#try-it-in-chatgpt">Examples</a> ·
  <a href="#compatibility">Compatibility</a> ·
  <a href="https://github.com/0PeterAdel/free-device-to-mcp/issues">Contribute</a>
</p>

## FreeMCP in action

<!-- freemcp-promo-media -->

See real local workflows across ChatGPT, Claude and Gemini. Copy the Server URL from FreeMCP, add the custom MCP server in your compatible assistant, and complete local OAuth pairing. [Follow the quick start](#quick-start--linux) or [read the connection guide](docs/clients.md).

<p align="center">
  <img src="docs/screenshots/dashboard.png" width="47%" alt="FreeMCP Glass Dark dashboard showing local command access, device permissions, connected provider and terminal activity">
  <img src="docs/screenshots/settings.png" width="47%" alt="FreeMCP tabbed Settings with configurable file access limits and project folder scope">
</p>
<p align="center"><sub>Actual dashboard and Settings rendered from the application code with synthetic demo data. No private device information.</sub></p>

## Why FreeMCP?

Your AI can write commands. FreeMCP lets a compatible AI client execute them on **your own machine**, with your permission.

Use your existing assistant as the reasoning layer and your own computer as the execution layer. No separate model API key is required. The bridge source is open and the runtime lives on your device; remote MCP connectivity uses your assigned ngrok HTTPS endpoint. Client eligibility, subscriptions and tunnel limits still apply.

> **Experimental preview:** Start with a dedicated, non-administrative test account and Need Review. Not a production sandbox, a verified security product or a marketplace-listed app.

## What you can do

| Capability | What it means |
| --- | --- |
| **Terminal execution** | Request commands, approve or reject locally, inspect output and cancel jobs. |
| **Long-running jobs** | Asynchronous job IDs, bounded queues, paged output and recovery after transport interruption. |
| **Project workspaces** | Organize tasks and request IDs by logical workspace. |
| **Scoped file access** | Grant a project folder once; the assistant can list and read permitted files. Up to 100 MiB through chunked transfer; host-side attachment assembly is not yet verified. |
| **Screen access** | Request on-demand screenshots with separate, temporary permission on supported Linux Wayland desktops. Up to 10 MiB; native capture and host rendering require live validation. |
| **Local history** | Optional private POSIX result archive with bounded restart recovery after fresh OAuth; no automatic replay. |
| **Desktop control** | Compact native Linux window, glass themes, tabbed settings, provider status and live activity log. |
| **Permission settings** | Separate durations, file/screen size ceilings, explicit folder/display scope and revocation. |

## Quick start — Linux

**Easy to set up. Easy to use.** Install once, open the app, and connect your assistant.

Requires Python 3.11+, a systemd user session and a free ngrok account. Run as a regular user.

### 1. Install

```sh
git clone https://github.com/0PeterAdel/free-device-to-mcp.git
cd free-device-to-mcp
./setup
```

<!-- freemcp-installation-media -->

Accept the missing dependency prompts. For a new installation, FreeMCP guides you through two steps. If you have not started typing after 5 seconds, the official ngrok page opens automatically. Type `o` and press Enter to open it immediately or reopen it.

- **Authtoken:** sign in or create a free ngrok account on the [Authtoken page](https://dashboard.ngrok.com/get-started/your-authtoken). Copy the token or the entire setup command and paste it into the hidden terminal prompt.
- **Domain:** on [Share Localhost](https://dashboard.ngrok.com/get-started/share-localhost), copy your assigned HTTPS URL (or the complete `ngrok http` command containing `--url`). If needed, find your domain on the [Domains page](https://dashboard.ngrok.com/domains). Do not run the ngrok command or start an endpoint manually.

Invalid input can be retried without restarting setup. Existing saved domains can be reused.

Headless? Use the links printed by setup. See [setup help](docs/installation.md).

### 2. Open FreeMCP

Search **Free Device to MCP** in your application menu, then click **Start**. Alternatively:

```sh
freemcp run
freemcp app
```

### 3. Connect to ChatGPT

Open **Connect** in FreeMCP and copy its **Server URL** (ending in `/mcp`). Open [ChatGPT Plugins](https://chatgpt.com/plugins), select **Add → Add custom MCP server**, paste the URL, select **OAuth or no authentication**, and complete local OAuth pairing. Keep **Need Review** enabled for the first test. The mixed authentication selection does not remove FreeMCP's server-side OAuth requirement for tool execution.

[Follow the step-by-step connection guide](docs/clients.md#chatgpt-normal-chat--experimental-verified-flow). [Claude Web](docs/clients.md#claude-web--experimental) and [Gemini Web](docs/clients.md#gemini-web--experimental) are experimental. All use the same hostname, /mcp path, port and local pairing code. On Linux/macOS, optional remembered OAuth authorization survives bridge restart; execution grants do not. Connect multiple providers in one session with automatic separate workspaces and Activity Log tabs.


Keep the bridge running while you use it. Never publish your pairing code, access tokens or tunnel credentials. Do not expose the loopback-only dashboard (port 8770).

## Try it in ChatGPT

After connecting, try:

> Check the FreeMCP connection and tell me my Python version.

> Run the tests for my project, return the job ID and retrieve the result when it finishes.

> List the workspaces and tell me which project folders I have authorized. Read the README in an approved folder.

> If screen access is enabled, request a screenshot of the display I authorized.

The first diagnostic and command workflow has been verified with ChatGPT. The newer workspace, file and image tools depend on the client's tool discovery and rendering capabilities. If a tool is absent, refresh the connection and consult the [client guide](docs/clients.md). Do not work around denied permissions by using terminal commands.

## Daily controls

| Command | Purpose |
| --- | --- |
| `freemcp run` | Start the bridge |
| `freemcp app` | Open the native desktop window |
| `freemcp status` | Check service status |
| `freemcp stop` | Stop the bridge |
| `freemcp logs` | Inspect service logs |
| `freemcp uninstall` | Remove the managed installation |

Open **Settings** to manage appearance, startup, access duration, files, screen permissions and workspaces. Startup is opt-in; Full Access resets on restart.

<details>
<summary>Update an existing installation</summary>

Stop the bridge from a local terminal, update the checkout, then start it again:

```bash
cd free-device-to-mcp
freemcp stop
git pull --ff-only origin main
freemcp run
freemcp app
```

You may need to reconnect or refresh your MCP tools. See [installation and reconnect](docs/installation.md).

</details>

## How it works

```mermaid
flowchart LR
    A[ChatGPT / MCP client] -->|HTTPS| B[ngrok tunnel]
    B --> C[FreeMCP OAuth + tools]
    C --> D[Local permission checks]
    D --> E[Commands / jobs]
    D --> F[Scoped files / screenshots]
    G[Native dashboard] -->|Review / revoke| D
    E -->|Results| C
    F -->|Approved content| C
```

The local dashboard is not the public MCP endpoint. General terminal execution is **not an OS sandbox**: approved commands run with your account's permissions, and file scopes restrict the dedicated file tools only. Read the [security model](SECURITY.md) before granting access.

## Compatibility

| Platform / provider | Status |
| --- | --- |
| Linux (Arch / Omarchy) | Native desktop and setup installed on the maintainer's device; latest UI and device permissions need live validation. |
| Linux (Debian / Ubuntu) | Setup target; automated runtime tests pass. Real clean-install validation pending. |
| Windows, macOS | Portable runtime tests in CI; native desktop installers and end-to-end support pending. |
| ChatGPT | Custom OAuth connection, diagnostics and asynchronous command workflow verified on maintainer's account. Newer file/image tools require live validation. |
| Gemini Web | Experimental; real Web pairing, discovery of 20 tools and a GPU temperature diagnostic verified on the maintainer's Linux device. Broader compatibility remains unverified; eligibility restrictions apply. |
| Claude Web | Experimental; real Web pairing and a local file-organization workflow verified on the maintainer's Linux device. Broader tool coverage and reconnect validation pending. |
| Other MCP clients | Not yet supported by the current OAuth callback policy. |
| Free client tiers | ChatGPT Free and Claude Free are not verified. Eligibility and usage limits vary by provider. |

Automated CI covers Python 3.11 and 3.13 across Linux, Windows and macOS. Passing tests does not establish full native platform or provider compatibility. See [validation](docs/validation.md) and [roadmap](ROADMAP.md).

## Documentation

| Guide | Learn about |
| --- | --- |
| [Installation](docs/installation.md) | Setup, CLI, updates and reconnect |
| [AI client setup](docs/clients.md) | OAuth and provider compatibility |
| [Execution](docs/execution.md) | Jobs, timeouts, output and recovery |
| [Device workspaces](docs/device-workspaces.md) | Files, screenshots, grants and tool discovery |
| [Native desktop](docs/desktop-discovery.md) | App discovery and shell |
| [Security](SECURITY.md) | Permission boundaries and private reporting |
| [Validation](docs/validation.md) · [Roadmap](ROADMAP.md) | Evidence, limitations and next milestones |

## Help shape FreeMCP

Try it, share reproducible compatibility reports, or contribute to the open issues. If it helps your workflow, a GitHub star makes it easier for others to find the project.

- [Report a bug or suggest a feature](https://github.com/0PeterAdel/free-device-to-mcp/issues)
- [Contributing guide](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Governance](GOVERNANCE.md)
- Report vulnerabilities **privately** following [SECURITY.md](SECURITY.md), without posting credentials, device identifiers or personal output.

Licensed under [Apache-2.0](LICENSE).

### Software updates (Linux desktop)

On a clean official `main` checkout, FreeMCP checks for updates on startup. Use **Settings → Software updates → Check for Updates**, then **Update & Restart** to install a confirmed update. Development branches and unsaved local changes are protected. Remembered provider connections can resume while credentials remain valid; automatic execution grants reset.
