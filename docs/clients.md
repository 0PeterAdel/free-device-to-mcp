# Connect your AI assistant

Start FreeMCP with `freemcp run`, open the desktop app with `freemcp app`, and expand **Connect**. Copy the server URL ending in `/mcp`. Keep Need Review enabled for your first test. The ChatGPT instructions follow maintainer-supplied screenshots. Provider menus may vary.

## One URL, three providers

All supported connection flows use the same ngrok HTTPS origin, `/mcp` path, and local port 8769. No extra ngrok endpoint or API key is needed. The dashboard stays private on port 8770. Choose the provider in Connect to see its setup link. Use the same locally displayed pairing code for each provider during the running bridge session. Each provider authenticates separately and receives its own automatic workspace. Connect all three without restarting. Stop revokes all sessions. A provider's registration remains assigned to that provider until the bridge restarts; the same registration can reauthorize. Activity Log tabs filter by connected provider. File grants and shares explicitly target a connected provider workspace; screen capture has one locally selected grant at a time. Full Access applies to all currently connected providers and resets to Need Review when another provider pairs.

## ChatGPT normal chat — experimental verified flow

![Animated walkthrough: copy the FreeMCP Server URL and connect ChatGPT](images/chatgpt-setup.gif)

1. Open FreeMCP → Connect, select ChatGPT, and click **Copy** beside Server URL. Open [ChatGPT Plugins](https://chatgpt.com/plugins).
2. Click **Add → Add custom MCP server**. Set Name to FreeMCP and Connection to Server URL. Paste your FreeMCP server URL, including /mcp.
3. Choose **OAuth or no authentication** (third option, the maintainer's setup). FreeMCP still rejects unauthenticated tool execution. Never choose **No authentication** alone. Use dynamic client registration and scope `probe` in Advanced OAuth settings if required. Review the risk notice, confirm only if you trust the server, and select **Create as a plugin**.
4. Verify the authorization page origin and enter the shared code shown locally. Never share it.
5. Select the connection in chat. Ask for `run_probe`, then verify its marker with `verify_probe`. Compare the result with local activity.

This flow was verified on the maintainer's account. ChatGPT Free is not verified. Plan and plugin availability vary.

## Claude Web — experimental

1. Open FreeMCP → Connect, choose Claude and copy the same Server URL.
2. In [Claude](https://claude.ai/), open Customize → Connectors → Add → Custom → Web (menu names may vary).
3. Name it FreeMCP and paste the complete HTTPS MCP URL. Choose OAuth and **Register automatically (DCR)**, not No sign-in or the published-identity option (CIMD is not supported by this bridge).
4. Open the authorization page, verify the origin and that it identifies Claude, then enter your shared local pairing code.
5. Enable the connector in a chat and test a read-only diagnostic first. Keep Need Review enabled.

The exact documented callback `https://claude.ai/api/mcp/auth_callback` is accepted. OAuth registration, PKCE, exact redirect matching, resource binding and local approval remain mandatory. The maintainer reported successful real Claude Web pairing on 2026-12-05; tool execution and reconnect still require separate validation. Free-tier custom connectors are subject to Claude's eligibility and limits. [Official connector guide](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp).

## Gemini Web — experimental

1. Select Gemini in FreeMCP and copy the same server URL.
2. In the [Gemini web app](https://gemini.google.com/), open Settings > Connected Apps > Add a custom app. Alternatively, use [Gemini Developer Mode](https://gemini.google.com/devmode) > Create new.
3. Paste the HTTPS MCP URL, select Next, and review Google's connection consent. Use dynamic registration rather than inventing OAuth credentials.
4. When redirected to your FreeMCP authorization page, check the exact origin and enter the local shared pairing code. Save the custom app and inspect the available actions.
5. In chat, select the app using @ and test read-only probe calls first. Check local activity; do not enable Full Access for initial testing.

**Status:** experimental implementation, not a verified end-to-end integration. FreeMCP accepts Google's documented HTTPS callback hosts and bounded /r/ and /a/ paths, while retaining exact registered URI, resource binding, PKCE, and one-time local approval. If Gemini omits required OAuth parameters or cannot discover tools, report the error privately without credentials; do not bypass authentication. Google currently restricts Gemini custom apps to eligible adult US personal accounts with History on, in English. This does not imply eligibility in Egypt or support for Gemini CLI, API or Enterprise.

Official references: [Gemini custom apps](https://support.google.com/gemini/answer/17209137), [Developer Mode](https://developers.google.com/connected-apps/mcp/dev-mode/usage), [OAuth requirements](https://developers.google.com/connected-apps/mcp/oauth).

## Reconnect

The assigned ngrok hostname remains the same when the agent restarts with the same account configuration. Linux/macOS retain successfully paired client registrations for that exact origin. Access and refresh tokens are not retained across bridge restart. Use fresh local pairing when required; old pre-persistence registrations may need to be created again once. The same local code can authorize each provider separately during a bridge session. Other provider connections remain active. Restart revokes all access and issues a fresh shared code. End-to-end reboot recovery remains unverified.

## Command results

General commands return a job ID immediately. Poll status rather than repeating the request. See [execution guide](execution.md) for output paging, request IDs and cancellation. On transport failure, reconnect and inspect retained jobs before deciding whether any action needs to be repeated.

## Other clients

Other MCP clients are not currently supported by the callback allowlist. Do not bypass authentication to obtain compatibility. Provider icon metadata is advertised but actual rendering is not verified. Public plugin directory publication is not implemented.

## Access preferences and Gemini troubleshooting

The first connection preselects Full Access using the saved duration (60 minutes on a new profile). It requires explicit local confirmation; Need Review remains available. The same saved preference drives the home controls and settings, while the active countdown reflects the server deadline. New provider pairing resets the grant. Gemini accepts up to six unique Google callback URLs for one registration; all callbacks must match the existing allowlist. HTTP HEAD discovery advertises the OAuth challenge and sanitized route status logs help identify pre-registration failures. These compatibility changes do not establish a successful live Gemini connection. See Gemini Developer Mode's Event Log for failed requests.
