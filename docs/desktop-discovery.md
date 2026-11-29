# Desktop discovery and identity

## Linux application menu

After the development branch is checked out, run as a regular user:

```sh
python3 installers/linux/install_launcher.py
```

Search **Free Device to MCP** in your desktop application menu. The shortcut opens the existing local dashboard at http://127.0.0.1:8770/ through the default browser. It does not start the bridge, create a tunnel, or grant permissions. Start the prototype separately; its optional app mode requests a Chromium window. Menu refresh behavior depends on your desktop environment.

Remove the shortcut with `python3 installers/linux/install_launcher.py --uninstall`. Windows Start Menu and macOS Applications registration are pending native packaging; do not claim they work yet.

## ChatGPT and other providers

A custom MCP connection is a private installation, not a public searchable listing. A public listing requires the provider's submission and review process, stable supported connectivity, and security review. See https://developers.openai.com/plugins/deploy/app-review.

The M03.3 experimental build advertises its original 128x128 PNG in serverInfo.icons for MCP 2025-11-25 and serves it from the same origin at /icon.png. Older protocol versions omit that optional field. Provider UI may ignore icons. No provider endorsement or icon rendering is claimed. See https://modelcontextprotocol.io/specification/2025-11-25/basic.

## Compact UI acceptance

- Request a 620×760 app window where supported.
- Keep System, Light and Dark themes and visible focus indicators.
- Use collapsible connection and activity sections.
- Keep approval controls and safety notices visible.
- Test narrow widths, keyboard navigation, light/dark contrast, and all access controls.
- Preserve existing authentication and execution policy.

M03.3 prototype is tracked under prototype/free_device_to_mcp.py. HTTP icon and metadata checks passed locally. Browser rendering could not be verified in the execution environment; real device and provider display validation are outstanding.

## Compact provider and terminal view

The dashboard shows a green ChatGPT authorization indicator only while a valid token and session exist. This is authorization status, not proof of an active chat heartbeat. Claude and other clients remain unsupported by the current callback allowlist. Connect opens optional setup details; it does not create a provider connection by itself. The existing command review, time-limited access and authentication controls are unchanged. Activity uses a read-only terminal-style log with plain-text arguments and output, status labels, filters, and JSON export. No terminal input is exposed. Visual OS/client validation remains pending.
