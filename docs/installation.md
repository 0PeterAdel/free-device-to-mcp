# Installation and platform status

Experimental development, not a released installer. Linux setup targets systemd-based Arch/Omarchy and Debian/Ubuntu. Native Windows/macOS installers remain pending. Use a dedicated non-administrative test account.

## Linux setup

From the repository root, run:

```sh
./setup
```

Setup checks Python 3.11+, systemd user manager, GTK3/WebKitGTK 4.1 bindings, and ngrok. Missing native packages are installed only after your explicit confirmation. Missing ngrok on x86_64/arm64 is downloaded from an official version-pinned archive with SHA-256 verification.

For a fresh setup:

1. Accept the dependency prompts if needed.
2. At the Authtoken prompt, wait 5 seconds without typing to open the official [Authtoken page](https://dashboard.ngrok.com/get-started/your-authtoken), or type `o` and press Enter to open it immediately. Sign in or create a free ngrok account. Copy the raw Authtoken or full `ngrok config add-authtoken YOUR_TOKEN` command, return to your terminal, paste and press Enter. Input is hidden. FreeMCP extracts only the token; it never executes the pasted command. If ngrok is already configured, type `skip` to keep its credentials.
3. At the domain prompt, the same 5-second timer and `o` shortcut open [Share Localhost](https://dashboard.ngrok.com/get-started/share-localhost). Copy the assigned development domain (with or without HTTPS) or paste the full `ngrok http --url=YOUR_URL 80` example. If the page does not show your domain, use [Domains](https://dashboard.ngrok.com/domains). Do not start an endpoint or run the ngrok command manually. FreeMCP handles the tunnel.
4. Invalid input is retried in the same step. The timer stops as soon as you begin typing, and a page opens automatically only once per prompt. Headless terminals print the official URLs for manual access. Saved domains may be retained with Enter; existing credentials are not replaced unless requested. A matching running tunnel is reused.

No credentials are sent to this project. Tokens are stored locally by ngrok.

**What you need to copy:** just your ngrok Authtoken and assigned development domain. The app provides the complete MCP URL later — do not type it by hand or add an endpoint on ngrok.

The installer creates a user-local freemcp command, app-menu shortcut/icon, and systemd user unit. It does not start or enable the service automatically. It references the checked-out repository; do not move/delete it. Rerun setup after moving it. Ensure ~/.local/bin is in PATH.

```sh
freemcp run
freemcp status
freemcp stop
freemcp app
```

Search Free Device to MCP in your application menu. The native GTK window embeds a local WebKitGTK view, not a Chromium/browser window. Start and stop the bridge from its toolbar. Closing the window leaves the user service running until stopped or expired. Automatic startup is off by default. In the native Settings modal, enable Start FreeMCP at sign-in to enable the existing systemd user service. This does not start the service immediately, enable system-wide boot/linger, or restore OAuth or Full Access. If an older foreground bridge is still running, stop it before starting the service. An existing independent ngrok service remains running after freemcp stop.

`freemcp logs` displays user-service journal logs. To remove the installation, use `freemcp uninstall`; saved OAuth registration and ngrok configuration are intentionally retained. Existing ngrok services are not removed.

## Portable development mode

Python 3.11+ and an authenticated ngrok agent are required. On Linux/macOS use `python3 start.py`; Windows use `py -3 start.py`. Use `--url https://YOUR-ASSIGNED.ngrok-free.dev` if discovery fails. The launcher reuses matching forwarding to 127.0.0.1:8769 or starts its own ngrok child. The dashboard remains loopback-only on port 8770. Do not tunnel it. Quick Tunnel is no longer supported.

`--no-expiration` keeps the bridge running until stopped; `--minutes 60` chooses timed startup. Settings allow a live duration change, which resets access to Need Review. Full Access requires explicit local confirmation and defaults to one hour; the local owner can choose 1–1440 minutes or no access timer in Settings, bounded by session lifetime and valid OAuth. The duration preference may be saved locally; the grant itself is not retained. Changing an active grant requires confirmation. It is not a sandbox. OAuth access tokens expire within 30 minutes and refresh grants within 24 hours. No-expiration does not make tokens permanent.

## Reconnect

On Linux/macOS, successful OAuth registrations are saved under ~/.config/free-device-to-mcp/oauth-clients for the exact stable origin. After restart enter the new pairing code in the existing provider connection. Old pre-persistence registrations need one fresh registration. Access/refresh tokens and Full Access are not retained. Windows registration persistence and full client restart validation remain pending.

## Diagnostics and limitations

Linux fixed-path diagnostics, Windows native memory/uptime, and macOS memory total/uptime are covered by prior CI. Native desktop installation, real ngrok download and WebKit rendering require real-device tests. The Linux service uses the existing tunnel if its local inspection API matches; inspect configuration may capture traffic on independent agents. Disable request inspection in your own ngrok service before sensitive use. This is experimental software, not a secure remote administration product.

## Long commands and reconnecting
General commands return a job ID immediately. Default timeout 120 seconds; optional timeout_seconds 1–900 is included in local approval. Poll command_status (no long-held request) and use stdout_offset/stderr_offset with the returned next offsets for live output; up to 64 KiB retained per stream and 8192 characters per response. list_commands recovers up to 64 recent IDs; 128 total jobs retained, completed jobs evicted first. Use a unique request_id per intended operation and retry with identical arguments only if needed. A repeated ID is not executed twice within the same process, even if its result was evicted; after 4096 distinct request IDs, new keyed requests are refused until restart. Unkeyed requests are not deduplicated. Cancel in the local dashboard or via authenticated cancel_command. Windows cancellation stops the direct child only; POSIX kills the child's process group, not detached descendants. No automatic retry of commands or persistence across restart. MCP ping remains stateless. A transport failure is not proof of command failure; reconnect then poll or list, never blindly resubmit. OAuth expiration and service restarts are separate. Diagnostic calls still have a five-second bound.

## Stable software updates (Linux desktop)

FreeMCP checks the official repository's `main` branch on desktop startup. Settings → Software updates → Check for Updates checks again. On a clean official `main` checkout, an available revision appears in a banner; choose **Update & Restart** and confirm to download that exact revision, apply a fast-forward, restart the running bridge, verify its local health and relaunch the desktop window. An offline bridge remains offline. Finish or cancel outstanding commands first. Updates never run automatically without confirmation; development branches, local changes, non-official remotes and divergent history are protected. If the updated source or bridge fails verification, the updater attempts to restore only its own clean fast-forward. Remembered OAuth connections can resume while credentials remain valid; Full Access and temporary file/screen grants reset. A short local maintenance reservation prevents new tool calls while the idle bridge is being stopped. If a reservation cannot be obtained, no update is applied. Updates do not install new OS dependencies or overwrite ngrok configuration. Actual native update/relaunch still requires device validation.
