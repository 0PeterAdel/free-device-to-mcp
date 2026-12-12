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

Choose your computer. FreeMCP is currently an experimental preview; the [Windows 0.3.8 test preview](https://github.com/0PeterAdel/free-device-to-mcp/releases/tag/v0.3.8-preview.1) is available as unsigned EXE downloads. Signed stable installers are not yet published. See the [code signing policy](windows/SIGNING.md) and [Privacy Policy](https://0peteradel.github.io/free-device-to-mcp/privacy.html). Windows, macOS and Linux do not yet have identical feature coverage; real-device validation remains in progress.

| Your computer | Get started |
| --- | --- |
| **Linux** | [Easy installation](#linux) — Ubuntu 24.04+ and current Arch/Omarchy targets |
| **Windows** | [Native installer preview](docs/installation.md#native-windows-installer-preview) |
| **macOS** | [Portable instructions](docs/installation.md#macos) |

### Linux

Open the [FreeMCP download site](https://0peteradel.github.io/free-device-to-mcp/) or run this command in Terminal now (requires curl):

```sh
bash -c 'f=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/0PeterAdel/free-device-to-mcp/main/install-linux.sh -o "$f" && bash "$f"'
```

1. Setup checks your computer and offers to install missing dependencies.
2. Copy your **Authtoken** and **assigned domain** from the official ngrok pages when asked. You don't need to run ngrok yourself.
3. Search for **Free Device to MCP** in your app menu and press **Start**.

https://github.com/user-attachments/assets/be668396-35d0-4d01-945d-356a66824f8b

Use a regular desktop account, not a root terminal. The setup file downloads the official source into your home directory; it does not automatically elevate privileges or start a bridge. [Review the setup file](install-linux.sh) before running it. The one-command method downloads to a unique temporary file and starts setup without piping code into a shell. You can also use the website's download button and run the saved file.

<details>
<summary>Already have the repository?</summary>

Run `./setup` from your existing checkout. Do not create a second installation. See the [installation guide](docs/installation.md) for prerequisites, troubleshooting and uninstall.

</details>

### Windows

1. Open the [FreeMCP download website](https://0peteradel.github.io/free-device-to-mcp/#windows), choose your computer type and download the public preview EXE when available.
2. Double-click Setup. If Python, ngrok or WebView2 is missing, approve the dependency installation through Windows Package Manager (WinGet).
3. At Finish, choose **Configure your ngrok account**. FreeMCP opens the official Authtoken and Share Localhost dashboards; copy the two values as directed.
4. Open **Free Device to MCP** in Start Menu and press **Start**.

No manual Git commands or .NET SDK are needed. If WinGet is missing, Setup opens the official Microsoft App Installer and lets you retry without leaving the installer. The public preview is unsigned, not a stable release; do not bypass security warnings.

## Connect your AI

In FreeMCP, open **Connect**, select your assistant and copy your **Server URL**. Use that same URL for each assistant; you don't need a separate setup.

| Assistant | Where to connect | Guide |
| --- | --- | --- |
| **ChatGPT** | [Plugins](https://chatgpt.com/plugins) → Add custom MCP server | [Connect ChatGPT](docs/clients.md#chatgpt-normal-chat--experimental-verified-flow) |
| **Claude** | [Claude](https://claude.ai/) → Customize → Connectors → Add custom connector | [Connect Claude](docs/clients.md#claude-web--experimental) |
| **Gemini** | [Connected Apps](https://gemini.google.com/customize/connectors) → Add custom app | [Connect Gemini](docs/clients.md#gemini-web--experimental) |

Paste the URL, choose OAuth where requested, enter the pairing code shown in FreeMCP, and save the connection. **Full Access is the default command mode on first pairing.** The ordinary OAuth authorization applies the clearly disclosed mode automatically; no additional Full Access checkbox or confirmation is required. Choose Authorize in Need Review instead or switch to Need Review in the local app. Existing Need Review selections are preserved when adding providers or restarting the bridge.

Keep FreeMCP running while using your assistant. These connection flows have been exercised on the maintainer's Linux device; availability and supported actions may vary by provider, account and platform.

For Claude Code users, see the [experimental CLI connector verification guide](docs/claude-code.md). Direct CLI OAuth compatibility is not yet verified.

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
