# Validation evidence

## Historical prototype observations — 2026-11-29

Initial Omarchy Linux proof of concept used a temporary Cloudflare tunnel. That tunnel mode is historical and no longer supported by the active runtime.

- M00: fixed probe and dependent verification succeeded.
- M01.3: OAuth pairing and authenticated probe/verification succeeded.
- M02: eight authenticated calls succeeded, including kernel, uptime, memory, disk, GPU and Python diagnostics.
- M03: 29 local integration assertions reported; ten live calls succeeded, including two locally reviewed general commands.
- M03.2: six live calls succeeded, including four read-only commands under locally enabled Full Access.
- M03.3: ten additional HTTP checks and syntax checks reported. These historical assertion counts are not the current repository test count.

## Current runtime evidence — 2026-11-29

A stable ngrok connection and Linux desktop workflow were exercised on the maintainer device. Initial systemd setup exposed an invalid WorkingDirectory directive, fixed in #24. A screenshot showed the native dashboard running. Latest integrated header behavior and full fresh-install validation remain open.

### Long-command regression

| Test | Result |
| --- | --- |
| Old engine, 8-second synthetic command | Success, 8,034 ms |
| Old engine, 22-second synthetic command | Timed out after 20,003 ms, exit -9 |
| Updated engine, live probe | Exit 0, 14 ms |
| Updated engine, dependent SHA256 verification | Exit 0, 26 ms |
| Updated engine, 30-second synthetic command | Success, 30,025 ms, exit 0 |
| Live output before completion | START received during running state |
| Final result retrieved later | START and FREEMCP_30S_OK, no truncation or incomplete output |

The updated result was retrieved from the existing in-memory job without resubmitting. No private URL, pairing secret, account details or machine identifier is recorded here.

### Repository CI

[PR #28 CI run](https://github.com/0PeterAdel/free-device-to-mcp/actions/runs/46299112261) passed all six OS/Python matrix jobs. Linux ran 53 tests, including the actual >20-second regression, live output, pagination, cancellation, timeout, retention, deduplication and review-mode checks. Some platform-specific tests are skipped on other operating systems.

## Integrated implementation and live demos — 2026-12-05

- ChatGPT: actual local diagnostics and asynchronous commands on the maintainer's Linux device.
- Claude Web: actual pairing and a local file-organization workflow.
- Gemini Web: actual pairing, discovery of 20 tools and a GPU temperature diagnostic. OAuth callback and chunked transport corrections are merged (#55).
- Merged updater (#53), OAuth lifecycle (#56), transport recovery (#57) and durable history (#58) passed all six integrated OS/Python CI jobs. Tests include Git rollback fixtures, local transport loss and deduplication, credential persistence failures, separate-process archive recovery and Unicode paging. POSIX persistence tests are platform-gated; passing Windows CI does not establish Windows native storage.

## Linux uninstall validation — 2026-12-06

Performed in a disposable Arch-based CachyOS environment (systemd 262.2, Python 3.14.10) with a temporary `HOME`, temporary XDG config/data/runtime directories and an isolated systemd user manager. Synthetic managed artifacts and synthetic retained state were used; no real user data, provider account, tunnel or independent ngrok service was accessed or deleted.

| Check | Result |
| --- | --- |
| Managed `freemcp` wrapper, user unit, enable link, desktop entry and icon | Removed |
| Running synthetic `freemcp.service` | Stopped; its MainPID was no longer present |
| Independent synthetic `ngrok.service` | Remained active with the same MainPID |
| `launcher.json`, `oauth-clients/`, `oauth-sessions/`, `job-history/` | Retained byte-for-byte |
| Installer-downloaded `~/.local/bin/ngrok` and `~/.config/ngrok/ngrok.yml` | Retained byte-for-byte |
| Unrelated application-menu entry | Retained |

No manual cleanup was required for the managed artifacts. Limits: the service-stop check used a synthetic sleep unit rather than a live bridge; a full fresh `./setup`, GTK/WebKit interaction, a real ngrok download and Debian/Ubuntu were not repeated. See [#90](https://github.com/0PeterAdel/free-device-to-mcp/issues/90).

## Not yet verified

- The original provider error `McpServerError: Session terminated` was not reproduced; its cause is not established.
- Live 60/120-second jobs, cancellation and reconnect after an actual transport drop.
- Live provider restart/reboot recovery, refresh/revocation, native updater relaunch/rollback and durable archive recovery on actual devices ([#59](https://github.com/0PeterAdel/free-device-to-mcp/issues/59)).
- Native Windows/macOS installation, Windows private storage ([#60](https://github.com/0PeterAdel/free-device-to-mcp/issues/60)), broader provider tool coverage, free client tiers and provider icon rendering.
- Independent security certification and production-grade process isolation.

These are experimental observations, not a production reliability guarantee. Use sanitized, synthetic data for subsequent tests.

Windows private persistence preview (#59/#60): tests use actual Windows DPAPI, explicit current-user ACL, exclusive file leases, atomic replace and restart recovery on hosted Windows runners with synthetic credentials. This is not actual end-user reboot, third-party account or ngrok validation. Windows now also supports an encrypted explicit last-mode preference, with an original absolute deadline; no automatic permission from OAuth alone. Separate-process tests cover both Full Access restoration and Need Review revocation. See the PR's final CI evidence and #59 for the outstanding release gate.
