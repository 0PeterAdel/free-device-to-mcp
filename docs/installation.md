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
Replace the placeholder with your actual hostname. The default quick mode remains unchanged. Only expose port 8769; never forward the dashboard. Configure the MCP client with the same origin plus /mcp. A stable hostname does not prove stable connectivity, and the bridge still revokes OAuth access/refresh tokens and active authorization on shutdown and stops at the configured deadline (1–1440 minutes; default 60), unless no expiration is explicitly selected. You may need to reauthorize/re-register depending on client behavior. Automatic bridge startup and token persistence are not implemented. Approved client registrations persist on Linux/macOS in stable mode. The stable provider routes have not been tested end-to-end.

Official references: https://developers.cloudflare.com/tunnel/get-started/ and https://ngrok.com/docs/gateway/domains.

## One-command launcher (ngrok)

From the repository root, run `python3 start.py` (Windows: `py -3 start.py`). It detects an existing ngrok tunnel at the default loopback agent API, accepts only matching forwarding to 127.0.0.1:8769, and reuses it. If no agent is running it starts ngrok with a locally configured hostname and inspection disabled. Install and authenticate ngrok separately first. If detection is ambiguous, use `python3 start.py --url https://YOUR-ASSIGNED.ngrok-free.dev --minutes 120`. The launcher saves only hostname and initial duration in ~/.config/free-device-to-mcp/launcher.json. It starts the bridge and opens app mode. Ctrl+C stops owned child processes only; existing ngrok services are left running. It does not install a service, acquire credentials or persist OAuth tokens. Agent API must be on 127.0.0.1:4040. Existing agents may retain inspection settings; review these locally and disable request capture for sensitive traffic. The dashboard Settings button opens a collapsed panel with appearance, preset/custom duration (1–1440 minutes), and No expiration. Applying duration resets to Need Review and never extends existing OAuth tokens. The no-expiration option keeps only the bridge running until stopped; OAuth access tokens last at most 30 minutes and refresh grants at most 24 hours, without sliding renewal beyond the original grant. Restarting may be required to pair again. Run `python3 start.py --no-expiration` to save this startup preference; run `python3 start.py --minutes 60` to restore timed startup. Dashboard duration changes apply only to the current run. Set the initial duration before pairing for best results. Session expiry or restart can still require reauthorization. The launcher requires live OS testing beyond unit tests.

## Reconnect after restart
On Linux and macOS with a stable origin, successfully paired OAuth client registrations are stored in an owner-only directory (~/.config/free-device-to-mcp/oauth-clients). Existing registrations created before this feature cannot be reconstructed: register the plugin once again, with OAuth enabled and the same URL. On later restarts, reuse the saved plugin and enter the new local pairing code when prompted. Access/refresh tokens and Full Access are never saved. Stop the bridge and remove the registration file for that origin if you want to forget it; no tokens or pairing codes should be shared. Windows and Quick Tunnel registrations remain in memory. Live client reconnect still needs validation.
