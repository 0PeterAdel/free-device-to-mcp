<h1 align="center">FreeMCP</h1>

<p align="center"><strong>Your AI assistant. Your computer. Real execution.</strong></p>

<p align="center">
  Let ChatGPT, Claude or Gemini do real work on your computer — not just tell you how to do it.
</p>

<p align="center">
  <a href="LICENSE"><img alt="Open source · Apache-2.0" src="https://img.shields.io/badge/Open%20source-Apache--2.0-blue"></a>
  <a href="https://github.com/0PeterAdel/free-device-to-mcp/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/0PeterAdel/free-device-to-mcp/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="ROADMAP.md"><img alt="Experimental preview" src="https://img.shields.io/badge/Status-Preview-orange"></a>
</p>

<p align="center">
  <a href="#install-freemcp">Install</a> ·
  <a href="#connect-your-ai">Connect your AI</a> ·
  <a href="#try-it">Try it</a> ·
  <a href="#help--documentation">Help</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

https://github.com/user-attachments/assets/fb1dd241-5273-4ccf-bb85-92ae52699dc8

## What is FreeMCP?

Normally, an AI can explain how to organize files or check your computer. With FreeMCP, it can actually do the work on your device, using your permission.

- Organize files and folders, check available storage or inspect system performance.
- Run scripts and project tasks, follow their progress and retrieve results.
- Read ordinary files across projects with explicit Full File Access and request screenshots on supported devices.

Use the AI you already have. FreeMCP is free and open source, and requires no extra model API key. Your AI provider's plan, custom-connector availability and ngrok limits still apply. ChatGPT Free and Claude Free are not verified.

## Install FreeMCP

| Your computer | How to get started |
| --- | --- |
| **Linux** | [Desktop app — install below](#linux) (Arch/Omarchy and Debian/Ubuntu targets) |
| **Windows** | [Portable preview](docs/installation.md#windows) — no native installer yet |
| **macOS** | [Portable preview](docs/installation.md#macos) — no native installer yet |

### Linux

You need Git, Python 3.11 or newer, and a Linux desktop with systemd. Open Terminal, then copy and paste these commands:

```sh
git clone https://github.com/0PeterAdel/free-device-to-mcp.git
cd free-device-to-mcp
./setup
```

https://github.com/user-attachments/assets/be668396-35d0-4d01-945d-356a66824f8b

Follow the setup prompts. Create a free [ngrok account](https://dashboard.ngrok.com/) if needed. Setup opens the official pages where you copy two values: your **Authtoken** and your **assigned domain**. You do not need to start ngrok manually.

When setup finishes, find **Free Device to MCP** in your app menu and press **Start**.

<details>
<summary>Windows, macOS — portable preview</summary>

These systems do not yet have the native FreeMCP installer or the same feature coverage as Linux. Install Git, Python 3.11+ and ngrok, then follow the [portable setup guide](docs/installation.md#portable-development-mode).

- [Windows step-by-step instructions](docs/installation.md#windows)
- [macOS step-by-step instructions](docs/installation.md#macos)

</details>

## Connect your AI

In FreeMCP, open **Connect**, select your assistant and copy your **Server URL**. Use that same URL for each assistant; you don't need a separate setup.

| Assistant | Where to connect | Guide |
| --- | --- | --- |
| **ChatGPT** | [Plugins](https://chatgpt.com/plugins) → Add custom MCP server | [Connect ChatGPT](docs/clients.md#chatgpt-normal-chat--experimental-verified-flow) |
| **Claude** | [Claude](https://claude.ai/) → Customize → Connectors → Add custom connector | [Connect Claude](docs/clients.md#claude-web--experimental) |
| **Gemini** | [Connected Apps](https://gemini.google.com/customize/connectors) → Add custom app | [Connect Gemini](docs/clients.md#gemini-web--experimental) |

Paste the URL, choose OAuth where requested, enter the pairing code shown in FreeMCP, and save the connection. **Full Access is the default command mode on first pairing.** The ordinary OAuth authorization applies the clearly disclosed mode automatically; no additional Full Access checkbox or confirmation is required. Choose Authorize in Need Review instead or switch to Need Review in the local app. Existing Need Review selections are preserved when adding providers or restarting the bridge.

Keep FreeMCP running while using your assistant. These connection flows have been exercised on the maintainer's Linux device; availability and supported actions may vary by provider, account and platform.

## Try it

Select FreeMCP in your chat and ask something simple:

> How much free storage is on my computer? Explain it simply. Do not change anything.

> Check my GPU temperature. Is it running hot?

> Organize the files in this demo folder by category. Keep all original files.

Review the request in FreeMCP before approving it. You can watch activity and stop the connection from the app.

## You stay in control

- **Need Review:** approve commands before they run.
- **Full Access:** allow commands without individual approval. Only enable it when you trust all linked providers and the task. When every provider is remembered, the explicit local choice survives Stop/Start with its original deadline. Select Need Review to revoke the saved mode. Screen/file permissions are separate.
- **Stop / Disconnect:** stop the bridge or revoke a provider's connection.

FreeMCP is an experimental tool, not a security sandbox. Commands run with your account's permissions and can read, change or delete accessible files. Use a dedicated non-administrator test account, and never share your pairing code or ngrok token.

## Help & documentation

| I want to… | Read |
| --- | --- |
| Install, update or uninstall | [Installation](docs/installation.md) |
| Connect or reconnect an assistant | [AI connection guide](docs/clients.md) |
| Use files, screenshots or workspaces | [Device permissions](docs/device-workspaces.md) |
| Understand jobs, history and recovery | [Execution guide](docs/execution.md) |
| Learn how FreeMCP works | [Architecture](docs/architecture.md) · [Security](SECURITY.md) |
| Check what is supported | [Validation](docs/validation.md) · [Roadmap](ROADMAP.md) |

## Contributing

Contributions to documentation, platform compatibility, accessibility and tests are welcome. See the [contribution guide](CONTRIBUTING.md) and [open issues](https://github.com/0PeterAdel/free-device-to-mcp/issues) for the workflow and current work.

Found a problem or have an idea? [Open an issue](https://github.com/0PeterAdel/free-device-to-mcp/issues). If FreeMCP helps you, consider giving the project a star.

[Contributing](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Governance](GOVERNANCE.md) · [Apache-2.0 license](LICENSE)
