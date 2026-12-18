# Desktop discovery and identity

## Linux application menu

Run `./setup` on supported Linux. Search Free Device to MCP. The desktop entry opens a native GTK/WebKitGTK window with local service controls. `freemcp app` opens the same window. Windows and macOS native packaging remain pending. See [installation](installation.md).

## ChatGPT and other providers

A custom MCP connection is a private installation, not a public searchable listing. A public listing requires the provider's submission and review process, stable supported connectivity, and security review. See https://developers.openai.com/plugins/deploy/app-review.

The M03.3 experimental build advertises its original 128x128 PNG in serverInfo.icons for MCP 2025-11-25 and serves it from the same origin at /icon.png. Older protocol versions omit that optional field. Provider UI may ignore icons. No provider endorsement or icon rendering is claimed. See https://modelcontextprotocol.io/specification/2025-11-25/basic.

## Compact UI acceptance

- Request a 620×760 app window where supported.
- Keep System, Glass Light and Glass Dark themes and visible focus indicators.
- Use collapsible connection and activity sections.
- Keep approval controls and safety notices visible.
- Test narrow widths, keyboard navigation, light/dark contrast, and all access controls.
- Preserve existing authentication and execution policy.

M03.3 prototype is tracked under prototype/free_device_to_mcp.py. HTTP icon and metadata checks passed locally. Browser rendering could not be verified in the execution environment; real device and provider display validation are outstanding.

## Compact provider and terminal view

The dashboard shows provider authorization indicators for ChatGPT, Claude and Gemini while valid tokens and sessions exist. This is authorization status, not proof of an active chat heartbeat. Other clients remain unsupported by the current callback allowlist. Connect opens optional setup details; it does not create a provider connection by itself. The existing command review, time-limited access and authentication controls are unchanged. Activity uses a read-only terminal-style log with plain-text arguments and output, status labels, filters, and JSON export. No terminal input is exposed. Visual OS/client validation remains pending.

## Integrated desktop controls
Start, Stop and Refresh are inserted into the glass dashboard header by an isolated WebKit script world. The same header is available in the local offline document, so the user can start the service without an already-running bridge. No HTTP or MCP lifecycle endpoint is added. Ordinary browser dashboards do not expose these native controls. Standard window-manager decorations remain available. Real GTK rendering and interactive controls need device validation.

Settings opens as a modal over the dashboard, dismissible with X, Escape or an outside click. The isolated native shell adds the sign-in startup switch even when the bridge is offline; it invokes only fixed user-service enable/disable commands. It does not modify system-wide boot or create a new access grant. Online Settings also exposes the Full Access duration, the saved last-mode preference and bridge duration. Starting the bridge can restore only a still-valid command mode explicitly saved for the exact remembered providers and origin; file/screen grants and interrupted jobs do not restore. Activity output shares one vertical scroll surface and preserves a visible event anchor during updates. Actual WebKitGTK interaction and restart testing remain required.

## Responsive desktop and Windows source preview

The shared dashboard adapts to narrow/short and wide windows, including wrapping of provider labels, command output and settings tabs. Desktop visual CI uses Chromium at synthetic 320–1280 CSS-pixel widths, multiple device pixel ratios and both themes; screenshots are uploaded as artifacts. This does not establish real Windows DPI behavior or WebKit rendering. The optional WinForms/WebView2 source preview has a native local toolbar, per-monitor DPI work-area clamping, an offline view and a read-only official update check. The native process is not reachable from web content: no host objects/messages, only exact loopback navigation and explicit provider-link handoff. The private stdin pipe stops its own launcher; unrelated processes are not stopped. No installer, actual update application or sign-in startup is implemented. Track real Windows verification in #3/#9 and provider lifecycle in #59.

### Self-contained Windows distribution gate

CI builds platform-specific single-file executables and records SHA-256/size for win-x64, win-arm64 and win-x86. The official release must contain the exact tested assets; reviewed source pins in windows/desktop-packages.json enable download. No unsigned arbitrary latest asset, no automatic publication from PRs, no unattended install of system software. The ordinary launcher verifies the cached executable on every launch, offers a one-time download with local consent, and falls back to the browser on missing or invalid packages. Windows runtime registration is checked before launch. Missing runtime can be installed only after explicit local consent, from Microsoft's HTTPS bootstrapper with a valid Microsoft Corporation Authenticode signature; otherwise browser mode remains available. ARM64 builds require ARM64 device execution testing. Maintainers must publish only exact reviewed artifacts and update the pins when the native shell or .NET security servicing changes. See [release checklist](../windows/RELEASE.md).

### Shared UI invariant

The dashboard served by `prototype/free_device_to_mcp.py` (`DASHBOARD_HTML`, `DASHBOARD_CSS`, `DASHBOARD_JS`) is the single source of truth for Linux GTK/WebKit, Windows WebView2/portable browsers, and macOS portable browsers. Do not fork or embed another copy in native packages. Both native hosts load the loopback dashboard at `http://127.0.0.1:8770/`; ordinary theme/layout/dashboard settings changes ship as Python source updates and do not require rebuilding the Windows executable. Native OS window chrome, lifecycle controls, and integrations remain platform-specific and require separate validation. All shared UI changes should run the cross-platform visual CI matrix.

The Windows native preview exposes fixed local sign-in and source update actions with no WebView host API. Sign-in is an explicit per-user opt-in using a current-user Startup folder shortcut; only an exact matching existing shortcut is removed, never an unrelated entry. The lifecycle helper checks official main, exact target, clean checkout, owned-bridge reservation, port availability, source validation and rollback; it never launches a remote command or takes over an independent process. Private storage uses native Windows APIs; the recheck action installs nothing. Home Device permissions summary is hidden while the Files and Screen settings remain available. Real-device lifecycle validation remains a release gate.


### Shared materials accessibility follow-up

The shared dashboard stylesheet (also used by the offline native shell) applies visible focus rings after the theme-specific styles. OS forced-colors mode uses system colors and removes glass blur/shadows; selected controls keep a visible border, and disabled controls retain distinct system styling. Reduced-motion preferences suppress control and dialog animation. Hosted browser fixtures check keyboard focus and dialog dismissal across all built-in materials, and Chromium emulates forced colors. This does not establish actual Windows High Contrast or GTK keyboard acceptance, nor ordinary light/dark WCAG contrast compliance (#86, #87); those device and measurement checks remain open.
