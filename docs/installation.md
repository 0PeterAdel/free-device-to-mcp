# Installation and platform status

No released installer yet. These are prerequisites and intended test paths.

| Platform | Prerequisites | Evidence |
|---|---|---|
| Linux | Python 3.11+, cloudflared, regular user | Omarchy prototype verified |
| Windows | Python 3.11+, cloudflared, PowerShell, regular user | Pending |
| macOS | Python 3.11+, cloudflared, Terminal, regular user | Pending |

Obtain Python from python.org or a trusted OS package manager, and cloudflared from its official installation guide. Verify python3 --version on Linux/macOS or py -3 --version on Windows, and cloudflared --version.

The prototype listens on 127.0.0.1:8769 (MCP) and 127.0.0.1:8770 (dashboard). For experimental remote access, tunnel only port 8769 using cloudflared tunnel --url http://127.0.0.1:8769. Never tunnel the dashboard. Quick Tunnel URLs are temporary and uptime is not guaranteed. The experimental source is available in prototype/free_device_to_mcp.py. Stop both processes after testing. Never run as root or administrator.

## Run the experimental prototype

Use a dedicated non-administrative test account, preferably in a disposable VM. From the repository root, start a Quick Tunnel to port 8769 in one terminal. Copy only its HTTPS origin (no /mcp suffix) into the second command.

Linux or macOS:
```sh
python3 prototype/free_device_to_mcp.py --public-url "https://YOUR-TUNNEL.trycloudflare.com" --minutes 30 --app
```
Windows PowerShell:
```powershell
py -3 prototype/free_device_to_mcp.py --public-url "https://YOUR-TUNNEL.trycloudflare.com" --minutes 30 --app
```

Replace the placeholder with your own live tunnel origin. App mode attempts to launch an installed compatible browser in an app window; it is not a native packaged app. Open http://127.0.0.1:8770/ locally if needed. Pair through the selected client. Keep Need Review enabled and review requests before execution. Stop both processes when done.

Linux menu shortcut: `python3 installers/linux/install_launcher.py`. It opens the running dashboard; it does not start the bridge.

Windows/macOS instructions are experimental and require real-device validation. No dependency beyond Python standard library for the runtime itself; remote connectivity requires cloudflared.

## Diagnostic commands (M04)

| Command | Linux | Windows | macOS |
| --- | --- | --- | --- |
| kernel, python | Python stdlib / executable | Same | Same |
| disk | Temp working-directory volume | Same | Same |
| uptime | uptime -p (if installed) | GetTickCount64, seconds | uptime (if installed) |
| memory | free -m (if installed) | GlobalMemoryStatusEx, bytes and load | sysctl hw.memsize (total bytes only, if installed) |
| gpu | NVIDIA tool if present | Not advertised | Not advertised |

Results have platform-specific formats. Unsupported optional commands are omitted from the MCP enum; do not assume GPU availability. No elevation or general command permission changes are included. Keep the prototype and platform_diagnostics.py together; the runtime is no longer a standalone one-file download at this development revision.

## Stable external hostname (experimental)

Cloudflare Quick Tunnel changes its hostname. If you already own a Cloudflare-managed domain, create a named tunnel in the Cloudflare dashboard, add a published application hostname and set the origin to http://127.0.0.1:8769. Follow the provider's local connector setup. If you don't own a domain, ngrok assigns free accounts a static development hostname (subject to provider limits). Install and authenticate the ngrok agent locally, then start `ngrok http http://127.0.0.1:8769`. Never share tunnel credentials. Verify the endpoint belongs to your account.

Launch the bridge with the exact HTTPS origin:
```sh
python3 prototype/free_device_to_mcp.py --tunnel-mode stable --public-url "https://YOUR-OWN-HOSTNAME" --minutes 60 --app
```
Replace the placeholder with your actual hostname. The default quick mode remains unchanged. Only expose port 8769; never forward the dashboard. Configure the MCP client with the same origin plus /mcp. A stable hostname does not prove stable connectivity, and the bridge still revokes all OAuth state on shutdown and expires after at most 60 minutes. You may need to reauthorize/re-register depending on client behavior. Automatic startup and OAuth persistence are not implemented. The stable provider routes have not been tested end-to-end.

Official references: https://developers.cloudflare.com/tunnel/get-started/ and https://ngrok.com/docs/gateway/domains.
