# Changelog

## Unreleased
- Contributor foundation, governance, security policy and compatibility documentation.
- Documented experimental Linux evidence; no stable release.

- Imported M03.3 experimental runtime: authenticated diagnostics, local command review, timed access mode, adaptive themes, app-window mode, compact UI and original MCP icon metadata.
- Added cross-platform loopback smoke tests and prototype run instructions.

- Extracted fixed diagnostics into a portable adapter with Windows memory/uptime, macOS memory/uptime discovery and cross-platform disk reporting.

- Refined dashboard with compact provider status, on-demand setup, and read-only terminal-style activity with semantic success/error colors.

- Added responsive, theme-aware OAuth pairing page with same-origin assets and explicit stable HTTPS origin configuration. OAuth session persistence remains pending.

- Added local session duration selection (1–1440 minutes) and one-command ngrok launcher with saved non-secret settings and owned-process cleanup.

- Added compact collapsed Settings, preset/custom duration, and opt-in no-expiration bridge runtime with saved launcher preference; OAuth grants remain bounded.

- Preserve approved client registrations for stable HTTPS origins on Linux/macOS, show actionable unknown-client errors, and replace dark styling with compact Glass Dark in dashboard and OAuth pages.

- Added Glass Light and neutral obsidian/ice terminal styling, one-hour locally confirmed Full Access, ngrok-only runtime, and experimental Linux setup, CLI, user service and native GTK shell.

- Fixed invalid quoted systemd WorkingDirectory on real Linux installs; validate the generated service with systemd-analyze before writing it, with a real parser regression test.

- Integrated native service controls into the glass header; removed duplicate GTK toolbar and added matching offline document. Native operations remain restricted to the local desktop shell.

- Improved async jobs with 120-second default / 900-second maximum timeout, live bounded output pages, cancellation, bounded retention, optional submission deduplication, job recovery and transport response logging.

- Added a glass Settings modal with close/backdrop/Escape, opt-in native sign-in startup, separately configurable Full Access timer with local confirmation, and a single scroll region for activity output.

- Unified dashboard select fields and their expanded menus with Glass Dark and Glass Light; retains native select state, keyboard navigation and change events. Menus expand within the settings scroll surface to avoid clipping.

- Device workspace foundation: logical workspaces, bounded serial queue, scoped idempotency, paged history and authenticated capability discovery. Local explicit file/screenshot selection with expiring OAuth-client-bound image/resource output. No durable restart recovery, automatic screenshot capture or provider attachment import yet.

- Optional POSIX private job history: local opt-in/purge, bounded seven-day retention, principal/resource binding, saved result retrieval and interrupted markers without replay. Disabled by default; Windows and actual provider restart validation pending.

- Added temporary local project-folder grants with direct scoped listing and file/image retrieval; added on-demand screen requests and native Wayland JPEG helper under separate, revocable screen consent. Individual local shares remain optional. No provider attachment import or continuous capture.

- Device access settings: owner-selected duration (including no separate timer), 100 MiB file ceiling with chunked transfer, 5–10 MiB screenshot ceiling and per-display scope. Existing permissions never silently extend.

- Simplified Home: live connection, quick command controls, conditional command approvals, compact file/screen permission status and Activity Log. Settings now uses five glass tabs (General, Access, Files, Screen, Workspaces), independent file/screen preference saves and workspace-to-grant shortcuts. No changes to permission enforcement or tool limits.
