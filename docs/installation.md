# Installation and platform status

Experimental development, not a released installer. Linux setup targets systemd-based Arch/Omarchy and Debian/Ubuntu. Native Windows installer is an unsigned public test preview; macOS native installer remains pending. Use a dedicated non-administrative test account.

## Unified setup preflight (experimental)

From the cloned repository, run `python3 setup_wizard.py --check` (Linux/macOS) or `py -3 setup_wizard.py --check` (Windows). Add `--json` for a machine-readable assessment. These commands do not install packages, change settings, launch a tunnel, or request credentials. Run from a regular-user desktop session: the Linux check needs an accessible systemd user manager.

Run `python3 setup_wizard.py` (Linux/macOS) or `py -3 setup_wizard.py` (Windows) for the guided three-step setup: check the device, configure FreeMCP, and finish. Linux delegates to the existing consent-gated desktop setup. Windows and macOS require an installed ngrok agent; the wizard checks its configuration syntax with `ngrok config check` (not account or tunnel verification), accepts the assigned public domain and session duration, preserves existing values when requested, and saves settings only after confirmation. Windows additionally runs its existing prerequisite script. For portable setup use the official local ngrok instructions. The installed Windows Configure FreeMCP first-run wizard provides graphical, masked local token entry and an assigned domain field; never share a token in a chat or issue. Setup does not start a bridge or authorize a provider. macOS and Windows native installation remain separate release gates.

## Linux setup

### Easy installation for new users

Open Terminal as a regular user and paste the following command (requires curl). [Review the official setup script](../install-linux.sh) before running it:

```sh
bash -c 'f=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/0PeterAdel/free-device-to-mcp/main/install-linux.sh -o "$f" && bash "$f"'
```

Alternatively, the [FreeMCP download website](https://0peteradel.github.io/free-device-to-mcp/) (once GitHub Pages is enabled) has a same-origin download button for `install-linux.sh`. Save the file in Downloads and run `bash ~/Downloads/install-linux.sh` (use its actual path if different).

No manual Git commands are needed. The script checks the regular-user systemd session, offers to install Git/Python if missing (only after consent), and downloads the official main checkout into `~/.local/share/FreeMCP/source`. It then opens the unified setup wizard. It refuses to overwrite a different or modified installation. Missing GTK/WebKitGTK packages and the pinned ngrok download require separate confirmation. On Ubuntu, the apt package index is refreshed only after you agree to install the missing dependencies. On Arch, no partial upgrade or unattended system upgrade is performed. If the package manager reports outdated packages, update your system using the normal distribution workflow and rerun the installer.

Ubuntu 24.04+ and current Arch/Omarchy are the initial targets. Older distributions with system Python below 3.11 are not supported by this installer. Sign in to a graphical desktop before running it; a working user systemd manager is required. The setup file does not start a bridge or grant access. Open Free Device to MCP from the app menu when setup completes.

If you already installed from a different checkout, do not install a second copy. Open that checkout and rerun `./setup`. In-app stable updates continue to work from the new official checkout.

### Manual installation from source

Install Git and Python 3.11+ if needed. Open a regular-user terminal and run:

```sh
git clone https://github.com/0PeterAdel/free-device-to-mcp.git
cd free-device-to-mcp
./setup
```

[▶ Watch the installation walkthrough (1:20)](images/freemcp-installation.mp4).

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

Search Free Device to MCP in your application menu. The native GTK window embeds a local WebKitGTK view, not a Chromium/browser window. Start and stop the bridge from its toolbar. Closing the window leaves the user service running until stopped or expired. For lightweight native controls, use the **Background controls** action in the FreeMCP application menu (where desktop actions are supported), or run `freemcp background`. The small window reports the user service state, offers explicit Start and Stop, and can reopen the main app. Closing it leaves the service unchanged. No tray extension, WebView, new grant, or automatic startup is required. Existing installations must rerun setup to register the new desktop action; the command works from updated source. Process state alone does not prove provider connectivity. Automatic startup is off by default. In the native Settings modal, under Background & startup, enable Start FreeMCP at sign-in to enable the existing systemd user service. This does not start the service immediately, enable system-wide boot/linger, or authorize a new connection or permission. Valid remembered connections and an explicitly saved command mode can resume when the bridge starts. If an older foreground bridge is still running, stop it before starting the service. An existing independent ngrok service remains running after freemcp stop.

`freemcp logs` displays user-service journal logs.

### Uninstall

In the same working systemd user session required by setup, run `freemcp uninstall` as a regular user and confirm. It disables and stops the FreeMCP user service, then removes:

- `~/.local/bin/freemcp`
- `~/.config/systemd/user/freemcp.service` and its systemd enable link
- `~/.local/share/applications/free-device-to-mcp.desktop`
- `~/.local/share/icons/hicolor/scalable/apps/free-device-to-mcp.svg`

It intentionally retains:

- `~/.config/free-device-to-mcp/launcher.json` (assigned origin and duration)
- `~/.config/free-device-to-mcp/oauth-clients/` (remembered client registration digests)
- `~/.config/free-device-to-mcp/oauth-sessions/` (credential digests and the saved command mode)
- `~/.config/free-device-to-mcp/job-history/` (only if private job history was enabled)
- `~/.local/bin/ngrok` if setup downloaded it
- `~/.config/ngrok/ngrok.yml` (your ngrok authentication and configuration)
- the cloned repository

It does not stop or remove independent ngrok services. No manual cleanup is needed after a successful run. To remove retained FreeMCP state, delete the listed `~/.config/free-device-to-mcp` paths yourself after confirming you no longer need remembered connections; do not delete shared ngrok configuration if other tools use it. If the `freemcp` command or user unit was replaced manually, uninstall refuses to delete it and stops. A modified desktop entry or icon is left in place. Reinstalling keeps retained state, so rerun `./setup` instead if you want to keep it.

## Portable development mode

Windows and macOS support a **portable experimental runtime**; the Windows native installer preview is documented separately below. A working Python launcher is not proof of end-to-end provider support. See [validation](validation.md). Do not run as administrator or root.

### Before you start

1. Install [Git](https://git-scm.com/downloads), [Python 3.11 or newer](https://www.python.org/downloads/) and [ngrok](https://ngrok.com/download).
2. Create or sign in to a free ngrok account. Use the official [Authtoken page](https://dashboard.ngrok.com/get-started/your-authtoken) to authenticate the installed agent once. Do not publish your token.
3. Copy your assigned HTTPS domain from [Domains](https://dashboard.ngrok.com/domains). You do not need to start a tunnel manually.

### Windows

Open PowerShell as a regular user:

```powershell
git clone https://github.com/0PeterAdel/free-device-to-mcp.git
cd free-device-to-mcp
py -3 start.py
```

When prompted, paste your assigned ngrok HTTPS URL (without /mcp). If the dashboard does not open, visit [http://127.0.0.1:8770](http://127.0.0.1:8770/) on the same computer. Copy the Server URL and follow the [AI connection guide](clients.md).

#### Windows prerequisite preflight (optional)

Before the first launch, you can confirm the prerequisites from the same regular-user PowerShell window. These checks only read local state; they do not start a tunnel, the bridge or any listener.

```powershell
git --version
py -3 --version
py -3 -c "import sys; print(sys.version_info >= (3, 11))"
py -3 -c "import start; p=start.ngrok_binary(); print(p, start.ngrok_version(p))"
$ngrok = py -3 -c "import start; print(start.ngrok_binary() or '')"
if ($ngrok) { & $ngrok config check }
```

- `py -3 --version` should report Python 3.11 or newer, and the one-line check should print `True`. `start.py` is launched with the `py -3` launcher, so `python` or `python3` working is not a substitute.
- The Python probe reports the exact ngrok executable selected by FreeMCP and its version, including known Windows package folders beyond PATH. The supported installer baseline is 3.30.0 or newer; ngrok 3.3.1 cannot use `--url`. If a portable install is outdated, update the selected agent using its official `update` command. The native installer handles this automatically after consent.
- The selected agent’s `config check` reads your local ngrok configuration. On a Windows machine where ngrok had never been configured, it reported that the configuration file could not be found. Authenticate with the official [Authtoken page](https://dashboard.ngrok.com/get-started/your-authtoken) as described above, then run it again. It does not prove that your token or domain is valid.

If a command is not recognised after installing, close and reopen PowerShell so the updated `PATH` is loaded. If `py` is missing, reinstall Python from [python.org](https://www.python.org/downloads/) with the Python launcher included. This section does not change the installer or runtime; the portable preview and private-storage limitations described here still apply.

The launcher saves the origin and duration in `%APPDATA%\free-device-to-mcp\launcher.json`; an earlier `%USERPROFILE%\.config\free-device-to-mcp\launcher.json` is reused when present. If `ngrok` is not on `PATH`, the launcher also checks `ngrok.exe` under `%LOCALAPPDATA%\ngrok`, `%PROGRAMFILES%\ngrok`, `%USERPROFILE%\ngrok`, Chocolatey and the system drive. A refused local ngrok API connection, or the Windows initial-connect timeout that an unused loopback port can produce, is treated as “no running agent” instead of a launch failure; if a connection succeeds but the inspection response times out or resets, the launcher stops with a diagnostic instead of starting a second tunnel.

Windows private persistence now uses built-in Windows APIs through Python ctypes, with no pywin32 requirement. Current-user DPAPI, private NTFS ACLs and the existing `%LOCALAPPDATA%/FreeMCP-private-v1` layout are preserved. If native storage is unavailable, no plaintext fallback is used. Do not run as administrator. Real-device validation remains in #59.

#### Native Windows installer preview

For normal users, open the [FreeMCP website](https://0peteradel.github.io/free-device-to-mcp/#windows), choose your computer type and download the [0.3.8 test preview EXE](https://github.com/0PeterAdel/free-device-to-mcp/releases/tag/v0.3.8-preview.1). Older previews through 0.3.7 have known setup or launch defects; use 0.3.8 for testing instead. Windows now renders the shared Linux desktop interface in WebView2, including the offline controls. The native fallback remains available if WebView2 fails. ngrok links open only on explicit user clicks. The contributor verified a live tunnel and bridge on the reported Windows device after the #123 fixes. Hosted tests verify the compiled 0.3.8 installer prepares missing and obsolete ngrok and includes the branded icon. Full physical-device installer and provider lifecycle validation remain open. Setup repairs identifiable previous FreeMCP installations in the same folder, replacing packaged files and preserving unrelated files and user settings. The simplified native wizard uses the FreeMCP brand and follows the Windows light/dark preference. Unknown folders and source checkouts remain protected. The new preview remains unsigned, and clean Windows installation and live account setup are not yet fully validated. No GitHub sign-in or ZIP extraction is needed for the published preview. Builds for x64, x86 and ARM64 use the self-contained native desktop executable and an explicit runtime payload. Developers may install from a verified `FreeMCP-Setup-<rid>.exe` artifact produced by the official repository's Windows package workflow; compare the file size and SHA-256 against its accompanying JSON. These are unsigned development artifacts, not official stable release downloads. Do not bypass Windows security warnings.

##### Install and connect (no manual commands)

1. Open the [Windows package workflow](https://github.com/0PeterAdel/free-device-to-mcp/actions/workflows/windows-packages.yml), select a successful **main** run and download the `windows-installer-win-x64` artifact (most PCs), `windows-installer-win-arm64` (ARM PCs), or `windows-installer-win-x86` (32-bit Windows). GitHub may require sign-in. Extract the ZIP and verify the EXE against the accompanying size and SHA-256 JSON. These are unsigned development artifacts, not official stable release downloads; do not bypass Windows security warnings.
2. Double-click the installer as a regular user. If Python 3.11+, compatible ngrok (3.30.0 or newer), or Microsoft WebView2 Runtime is missing, Setup lists the required components. Choose Yes to allow Windows Package Manager (WinGet) to download and install them with exact package IDs from its official `winget` source and user scope. Setup reuses supported Python installations, including standard per-user Python folders when PATH or the launcher is unavailable. The configuration wizard uses the same interpreter. Setup attempts the official ngrok self-updater for an outdated existing agent before requiring WinGet. No hash bypass or elevation is requested. If Windows App Installer is unavailable, Setup opens the official Microsoft Store listing and offers Retry. If Store is unavailable, Setup offers the official Microsoft App Installer download. Install or update it, then click Retry; no terminal commands are needed. If Windows policy blocks installation, contact your device administrator. A failed dependency or declined installation stops Setup rather than installing an incomplete app.
3. At Finish, leave **Configure your ngrok account** selected. You can also open **Configure FreeMCP** from the Start Menu later. This opens the graphical FreeMCP account setup.
4. Select **Get Authtoken** to open the exact [Authtoken dashboard](https://dashboard.ngrok.com/get-started/your-authtoken). Sign in or create a free account, then paste the Authtoken or full setup command into the masked local field. Leave it blank to retain an existing valid configuration. Do not share tokens in chat, screenshots or issues.
5. Select **Get assigned domain** to open [Domains](https://dashboard.ngrok.com/domains). Paste your assigned HTTPS domain once, without `/mcp`, and select Save. Do not run the ngrok command yourself.
6. Search for **Free Device to MCP** in Start Menu and press **Start**. Open **Connect** and follow the [AI connection guide](clients.md).

The native installer registers the app, configuration shortcut and uninstall entry under the current user; no Git, .NET SDK or pywin32 is needed. Silent staging requires compatible dependencies unless the regular user explicitly opts into publisher terms and dependency downloads using `/ACCEPTDEPENDENCIES=yes`; the first-run wizard remains skipped. No service, tunnel, sign-in startup or provider access is enabled by installation alone.

To uninstall, stop the desktop and any bridge you started from its installed payload, then use Windows Installed Apps. The uninstaller checks a sign-in shortcut against the existing exact-identity helper before removing it; if it cannot verify the shortcut, disable sign-in in its owning app first. User OAuth, saved command mode, ngrok credentials and job-history configuration outside the installed payload remain intact. Installed packages use verified replacement installers rather than source Git updates. Do not install over a manually managed folder.

Hosted CI verifies installation, shortcut targets, installed executable self-test, read-only wizard, and uninstall/state retention for x64 and x86. Hosted CI invokes the compiled installer with explicit dependency consent on independent Windows runners; the x86 package test seeds an obsolete ngrok 3.3.1 fixture when none exists, and requires the installer itself to update it. Preinstalled Python/WebView2 remain untested as fresh downloads. Automated hidden-token and direct-dashboard tests use synthetic inputs, not a real account. ARM64 is compiled only unless a native runner is added. Regular-user real-device WebView2, clean prerequisites, signed publication and provider lifecycle remain release gates.

#### ngrok troubleshooting

Use **Configure ngrok** in the desktop setup (or the portable setup instructions above). Keep the local dashboard on loopback. Do not share an Authtoken, authorization code, full configuration, or private traffic in an issue.

| Symptom | Check / next action |
| --- | --- |
| Authtoken cannot be saved | Open [Authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) using the setup button, copy the current token into the masked local field and Save. Use the selected agent's `config check` for local syntax; this does not prove account authentication. |
| Domain is rejected or tunnel cannot start | Open [Domains](https://dashboard.ngrok.com/domains); paste the assigned HTTPS origin once, without `/mcp`, a repeated hostname, or a path. Do not paste a second URL. |
| Agent is outdated / ERR_NGROK_121 | Run the current Windows installer and accept its dependency preparation, or use the selected portable agent's official `update` command. The current installer checks its compatible baseline (3.30.0+); account minimums may change. |
| Existing agent conflicts with the selected URL | Check your own ngrok agent's local inspection API on port 4040 and its forwarding target (127.0.0.1:8769). FreeMCP reuses only a matching tunnel and will not stop or modify an unrelated one. Stop or reconfigure your own conflicting tunnel deliberately before retrying. |
| Cannot verify forwarding / bridge startup fails | Check the phase-specific launcher message and local ports 4040, 8769 and 8770. Keep the dashboard private; do not expose 8770 through ngrok or terminate unrelated processes. |

For a report, include OS/architecture, FreeMCP version, selected ngrok version and the sanitized phase/error identifier. Redact domains, credentials, private output and account information. See the [official ngrok errors reference](https://ngrok.com/docs/errors/).

#### Optional native Windows desktop source preview

The regular portable command remains supported. The default Windows launcher checks the source-pinned native package manifest. Once official release assets and their exact SHA-256 pins have been published, `py -3 start.py` offers a one-time verified self-contained executable download (cached in the current user's LocalAppData). No .NET SDK is then required. Missing package, failed verification, declined download, or missing WebView2 uses the existing browser mode; the missing WebView2 prompt offers Microsoft's current-user installer with explicit local consent and Windows Authenticode verification; no elevation is requested. `--browser` explicitly keeps browser mode, and `--no-app` / `--screen-helper` preserve the portable behavior. Until the manifest is populated and release assets are published, the native source preview remains opt-in. For a standalone Windows window with WebView2, install the [.NET 10 SDK](https://dotnet.microsoft.com/download/dotnet/10.0) and the [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/), then from the checkout run `powershell -File windows/run.ps1` as a regular user. The developer command builds the source preview (NuGet restore requires network access). Do not start it while another FreeMCP bridge owns ports 8769/8770. Enter the assigned ngrok origin on first start, choose a bridge duration, and use native Start/Stop/Refresh. By default, closing the window stops the launcher it owns. The Windows native background candidate has a notification-area FreeMCP icon with Open, Hide window, Start bridge, Stop bridge and Quit (stop bridge). Explicitly enable **Keep running when window closes** in native Settings → Background & startup or the tray menu to make the window close button hide it instead. Both Windows controls share one native preference; changes are reflected in the tray and Settings. If the notification area is unavailable, the Settings control is disabled and closing stops the owned bridge. If the preference cannot be saved, Settings reports session-only behavior. This preference is separate from the opt-in Start at sign-in setting. When both are enabled, a sign-in launch hides only after its owned bridge is healthy. Quit still stops the owned launcher, and opening FreeMCP again restores the existing window. No additional OAuth, command or screen permission is granted by either setting. These changes require a rebuilt native executable and real Windows validation; they are not available in the retained 0.3.8 preview. Existing OAuth/DPAPI files remain unchanged; no screenshot helper is automatically launched. The preview requires a Python launcher and ngrok installed first. If an executable is not found on PATH, use the normal portable troubleshooting steps.

The preview includes per-monitor DPI-aware sizing, local offline state, and guarded source Update & Restart. Sign-in startup is explicitly opt-in. Native binary servicing, stable installer publication and Windows/macOS service parity are not yet claimed. Actual Windows WebView2 rendering, native DPI transitions and real provider lifecycle need device validation. The Chrome/Edge portable fallback lets the browser/window manager choose its geometry on Windows. All variants use the same responsive HTML dashboard.

### macOS

Open Terminal as a regular user:

```sh
git clone https://github.com/0PeterAdel/free-device-to-mcp.git
cd free-device-to-mcp
python3 start.py
```

Paste your assigned ngrok HTTPS URL when prompted. Open the local dashboard at [http://127.0.0.1:8770](http://127.0.0.1:8770/) if needed, then follow the [AI connection guide](clients.md). Native macOS packaging and real-device validation remain pending.

#### Optional macOS background runtime (source candidate)

After interactive setup and a successful foreground test, stop the foreground bridge. From the same checkout, use these commands as a regular user in a graphical login session:

```sh
python3 macos_lifecycle.py status
python3 macos_lifecycle.py enable
python3 macos_lifecycle.py stop
python3 macos_lifecycle.py start
python3 macos_lifecycle.py disable
```

**Enable** asks for local terminal consent, then registers a current-user LaunchAgent and requests startup. **Stop** unloads the agent for the current login, while retaining the startup preference. **Start** requests startup again. **Disable** unloads and removes only the exact managed LaunchAgent. Status reports whether the managed file exists, the agent is loaded and running, and the last exit code when available. A running process alone does not prove provider connectivity; check the local dashboard. If macOS denies a request, inspect System Settings → General → Login Items & Extensions. Do not bypass OS consent.

This candidate uses saved setup and standard Homebrew or user-local ngrok locations. The bridge has no graphical window or automatic screen helper; open its local dashboard manually. It honors the saved session duration and does not respawn after expiration or failure. No credentials are embedded in the property list. Keep the checkout and Python executable at their registered locations until disabling the agent. No new command/file/screen permission follows from enabling startup. Native app/menu-bar integration and actual macOS sign-in, logout, reboot and provider validation remain pending.

#### Native macOS menu bar (source preview)

With Python 3.11+, ngrok already configured, and Apple's Swift compiler available (Xcode Command Line Tools), run from the same checkout and Python environment as the login agent:

```sh
sh macos/run-menu-bar.sh
```

The local menu bar offers Open local dashboard, Start bridge, Stop bridge, Refresh status and Quit menu bar. Start is available only for a verified configured LaunchAgent. Stop unloads that agent for the current login without removing its sign-in registration. Quit closes the menu only and leaves the bridge unchanged. Enabling or disabling sign-in still requires the existing local Terminal setup described above. The menu does not start the bridge merely by opening, install anything, change permissions, or expose native actions to the dashboard/MCP. Its running label reports process state only, not provider connectivity. The source preview needs a local compile and an active terminal; packaged app, actual graphical menu bar interaction, signing and real login/reboot validation remain pending.

### Portable runtime notes

Keep the terminal open while you use FreeMCP. Press Ctrl+C to stop the foreground bridge. The launcher reuses a matching tunnel or starts its own ngrok child. Use `--url https://YOUR-ASSIGNED.ngrok-free.dev` if automatic URL discovery fails. The dashboard remains loopback-only on port 8770; never expose it publicly. Quick Tunnel is not supported.

`--no-expiration` keeps the bridge running until stopped; `--minutes 60` chooses timed startup. Settings allow a live duration change, which resets access to Need Review. The pairing page offers an explicitly disclosed Full Access option (unchecked by default). Selecting it or choosing Full Access in the local dashboard saves the mode when every linked provider is remembered. The owner can choose 1–1440 minutes or no separate access timer in Settings, bounded by session lifetime and valid OAuth. The selected mode and original absolute deadline are saved privately for eligible remembered clients; no new duration is created at restart. Changing an active grant requires confirmation. It is not a sandbox. Remembered OAuth access tokens expire within 30 minutes, and refresh-capable clients can renew within the 30-day remembered authorization window. No-expiration does not make tokens permanent.

## Reconnect

On Linux/macOS and Windows with the optional private storage backend, remembered provider authorization is stored as owner-only credential digests for the exact stable origin. Windows additionally encrypts private state with current-user DPAPI; raw bearer and refresh credentials are never stored. Choose Remember this connection during pairing. A valid remembered session can resume after a bridge restart, or renew if the client supports refresh; expired or revoked authorization, a changed hostname, or an old connection without remembered authorization needs fresh pairing. Temporary file/screen grants never persist. On Linux/macOS and Windows with private persistence, Stop/Start restores the last explicitly selected command mode for the exact remembered client set and origin, without another approval. A timed mode retains its original deadline (including the former bridge deadline), and untimed access remains bounded by valid OAuth and the new bridge session. Fresh pairing without Full Access consent, disconnect, Need Review or changing session duration clears the saved choice. Existing temporary grants cannot be inferred from old browser preferences or logs; select Full Access once after updating if your prior mode was never saved. Legacy saved timed preferences lacking an absolute deadline require a new local selection. Actual device reboot and provider refresh/revocation validation remain tracked in [#59](https://github.com/0PeterAdel/free-device-to-mcp/issues/59). Screen and file grants never restore; interrupted jobs are never replayed. If private state fails permission or integrity checks, do not delete it or weaken permissions automatically; the bridge refuses to load it. Resolve locally before retrying.

The local provider rows distinguish a valid access authorization, an expired access token awaiting a client-driven refresh, a linked provider requiring reauthorization, and an expired bridge session. Connected is an authorization indicator, not proof of a live provider transport or remote service availability. A refresh is performed only by the OAuth client using its valid refresh credential; the dashboard never retries a command or silently grants access.

## Diagnostics and limitations

Linux fixed-path diagnostics, Windows native memory/uptime, and macOS memory total/uptime are covered by prior CI. Hosted Linux clean-install CI checks Ubuntu with a real user systemd manager and Arch with an explicit user-manager fixture. Both exercise real desktop dependencies, setup, registration and uninstall with a synthetic ngrok agent. Real Omarchy sessions, ngrok authentication and provider connections remain device-validation tasks. The Linux service uses the existing tunnel if its local inspection API matches; inspect configuration may capture traffic on independent agents. Disable request inspection in your own ngrok service before sensitive use. This is experimental software, not a secure remote administration product.

## Long commands and reconnecting

See [Command execution and recovery](execution.md) for task IDs, timeouts, output paging, cancellation, and optional durable history. Do not repeat a command just because its connection dropped.

## Stable software updates (Linux desktop)

FreeMCP checks the official repository's `main` branch on desktop startup, when the bridge changes between Running and Offline, and once a week while the native desktop app remains open. Settings → General → Software updates (the first section) shows **Check for Updates**, status, and the last completed check time. Manual checks run immediately when no other operation is active. Checks only read the advertised revision; they do not download or install software. No background update scheduler runs when the desktop app is closed. On a clean official `main` checkout, an available revision appears in a banner; choose **Update & Restart** and confirm to download that exact revision, apply a fast-forward, restart the running bridge, verify its local health and relaunch the desktop window. An offline bridge remains offline. Finish or cancel outstanding commands first. Before stopping a running bridge, the source updater checks the exact downloaded revision and compiles a bounded set of essential Python source files directly from verified regular Git blobs, without importing or executing them. Invalid source aborts before downtime; the existing post-merge checks and rollback still apply. The Windows source updater also preflights its lifecycle helper. This is syntax preflight, not a security audit or guarantee that the new runtime will work. Updates never run automatically without confirmation; development branches, local changes, non-official remotes and divergent history are protected. If the updated source or bridge fails verification, the updater attempts to restore only its own clean fast-forward. Remembered OAuth connections can resume while credentials remain valid; Temporary file/screen grants reset. Full Access restores only if the last explicit local choice remains valid for the same remembered providers and origin; a restart never renews the deadline. A short local maintenance reservation prevents new tool calls while the idle bridge is being stopped. If a reservation cannot be obtained, no update is applied. Updates do not install new OS dependencies or overwrite ngrok configuration. Actual native update/relaunch still requires device validation.

### Interpreting update status

Use **Check for Updates** after finishing local edits, restoring network access, or when the displayed check time is old. This is read-only; **Update & Restart** is a separate confirmed operation.

| Message / state | Meaning and safe next step |
| --- | --- |
| FreeMCP is up to date. | The local revision matches advertised official main. No action needed. |
| A new stable revision is available. | A revision differs; installation still requires a clean official main checkout and a fast-forward. Finish outstanding work before confirming. |
| Local changes detected. Save them before updating. | Tracked or untracked changes protect the checkout from automatic updates. Preserve and review them using your own Git workflow; do not discard them to force an update. |
| Test/development branch detected. Stable updates are disabled. | Stay on the development branch for your work, or use a separate clean official installation for stable-channel updates. |
| Updates are available only for the official FreeMCP repository. | A non-official remote is outside the stable updater's trust boundary. Use its own maintenance workflow. |
| Stable update is not a fast-forward. No changes were applied. | Local and advertised histories diverge; inspect with your normal Git workflow, without force resetting. |
| Bridge is busy or does not support safe updates. | Finish or cancel outstanding jobs, then check and retry. Do not repeat jobs just to prepare for an update. |
| Installer-managed | Windows installed packages are serviced by a newer verified installer, not a Git source update. Download the published package for your architecture. |

If a check times out, retry later. If rollback requires manual attention, preserve the checkout and report the error instead of repeatedly applying the update. Include the OS, installation type, non-secret revision IDs, exact status, and last check time; omit private file contents, credentials and remote URLs containing secrets.

### Optional non-disruptive screen helper (preview)

Windows/macOS/Linux X11 users can use the explicit owner-started portable screen helper described in [Device permissions](device-workspaces.md#non-disruptive-screenshots-across-platforms). It is not installed or started automatically. Linux Wayland can use either the existing native helper or the same explicitly started console helper on supported compositors. A helper lease and its grants are bound to that process; stop it to revoke access. No automatic restart or silent grant inheritance. Individual manual file sharing is OS-independent; explicit full-file reads are available across all three platforms. Unsupported display or file capabilities must be reported rather than emulated by opening apps or executing unrelated commands.

When a screen helper is running at pairing, the existing OAuth page offers optional session screen access without an additional dialog. For already connected providers, Settings → Screen has a single explicit Allow action and optional session mode. OS-mandated screen privacy permissions are not changed automatically.

For portable mode, optionally start both the bridge and its display helper with one owner-started command: `python3 start.py --screen-helper` (Windows: `py -3 start.py --screen-helper`). This uses the existing terminal, does not create a grant, and never restarts a failed helper. The helper stops with the launcher. Screen consent can be included in the existing OAuth pairing when the helper is ready. The flag is deliberately not an automatic startup permission and does not change OS privacy settings.

### Windows lifecycle preview

Remembered connections and saved Full Access require no extra Python package on Windows. `powershell -File windows/setup.ps1` checks prerequisites and offers Pillow installation for screen capture only. The existing DPAPI/ACL store remains unchanged. First-time Full Access still requires explicit local authorization; restart/update restores only the eligible original grant and deadline, never an inferred new grant. The native preview shows storage readiness, a user-controlled Start at sign-in checkbox (off until explicitly enabled), automatic update checks at launch, bridge lifecycle changes and weekly, and Update & Restart for a clean official main checkout. It reserves an idle owned bridge before stopping it, fast-forwards to the exact selected revision, verifies health and attempts a clean rollback if needed. Offline stays offline. The current-user Startup folder shortcut belongs to the exact native executable and is not overwritten if it differs; a changed native package may require removing the old registration first. The desktop host stays open; the bridge and shared dashboard are restarted. Native executable servicing and official package publication remain separate. Browser mode does not gain native lifecycle buttons. Real Windows sign-in, installation and update/restart validation remain pending (#9, #59). File and Screen controls remain in Settings; their home summary is temporarily hidden on every OS.

Windows native Start now starts the fixed optional screen helper with the bridge; install Pillow using `windows/setup.ps1` when needed, and enable Screen access locally in Settings. No screenshot permission is inferred from starting the application. Files settings offer explicitly approved broad read-only access across all supported systems rather than per-project path selection. Installed native executable names may be used for Windows commands; scripts use an explicit shell executable. Windows user permissions, session limits and local review/full access selection are unchanged.
The regular Windows browser launcher also starts the helper during an explicitly initiated app launch; headless launch does not start it unless requested. No screen grant is implied. A missing Pillow installation leaves screenshots unavailable without blocking command execution.
