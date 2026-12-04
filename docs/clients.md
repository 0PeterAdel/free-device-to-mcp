# Connect your AI assistant

Start FreeMCP with `freemcp run`, open the desktop app with `freemcp app`, and expand **Connect**. Copy the server URL ending in `/mcp`. Keep Need Review enabled for your first test. The ChatGPT instructions follow maintainer-supplied screenshots. The Gemini guide remains an explanatory mockup. Provider menus may vary.

## ChatGPT normal chat — experimental verified flow

![Animated walkthrough: copy the FreeMCP Server URL and connect ChatGPT](images/chatgpt-setup.gif)

1. Open FreeMCP → Connect, select ChatGPT, and click **Copy** beside Server URL. Open [ChatGPT Plugins](https://chatgpt.com/plugins).
2. Click **Add → Add custom MCP server**. Set Name to FreeMCP and Connection to Server URL. Paste your FreeMCP server URL, including /mcp.
3. Choose **OAuth or no authentication** (third option, the maintainer's setup). FreeMCP still rejects unauthenticated tool execution. Never choose **No authentication** alone. Use dynamic client registration and scope `probe` in Advanced OAuth settings if required. Review the risk notice, confirm only if you trust the server, and select **Create as a plugin**.
4. Verify the authorization page origin and enter the one-time code shown locally. Never share it.
5. Select the connection in chat. Ask for `run_probe`, then verify its marker with `verify_probe`. Compare the result with local activity.

This flow was verified on the maintainer's account. ChatGPT Free is not verified. Plan and plugin availability vary.

## Gemini Web — experimental

![Illustrated Gemini connection](images/gemini-connect.svg)

1. Select Gemini in FreeMCP and copy the same server URL.
2. In the [Gemini web app](https://gemini.google.com/), open Settings > Connected Apps > Add a custom app. Alternatively, use [Gemini Developer Mode](https://gemini.google.com/devmode) > Create new.
3. Paste the HTTPS MCP URL, select Next, and review Google's connection consent. Use dynamic registration rather than inventing OAuth credentials.
4. When redirected to your FreeMCP authorization page, check the exact origin and enter the local one-time pairing code. Save the custom app and inspect the available actions.
5. In chat, select the app using @ and test read-only probe calls first. Check local activity; do not enable Full Access for initial testing.

**Status:** experimental implementation, not a verified end-to-end integration. FreeMCP accepts Google's documented HTTPS callback hosts and bounded /r/ and /a/ paths, while retaining exact registered URI, resource binding, PKCE, and one-time local approval. If Gemini omits required OAuth parameters or cannot discover tools, report the error privately without credentials; do not bypass authentication. Google currently restricts Gemini custom apps to eligible adult US personal accounts with History on, in English. This does not imply eligibility in Egypt or support for Gemini CLI, API or Enterprise.

Official references: [Gemini custom apps](https://support.google.com/gemini/answer/17209137), [Developer Mode](https://developers.google.com/connected-apps/mcp/dev-mode/usage), [OAuth requirements](https://developers.google.com/connected-apps/mcp/oauth).

## Reconnect

The assigned ngrok hostname remains the same when the agent restarts with the same account configuration. Linux/macOS retain successfully paired client registrations for that exact origin. Access and refresh tokens are not retained across bridge restart. Use fresh local pairing when required; old pre-persistence registrations may need to be created again once. Only one pairing code can be consumed in a bridge session: stop and start FreeMCP before switching providers, which revokes the previous session. End-to-end reboot recovery remains unverified.

## Command results

General commands return a job ID immediately. Poll status rather than repeating the request. See [execution guide](execution.md) for output paging, request IDs and cancellation. On transport failure, reconnect and inspect retained jobs before deciding whether any action needs to be repeated.

## Other clients

Claude and other MCP clients are not currently supported by the callback allowlist. Do not bypass authentication to obtain compatibility. Provider icon metadata is advertised but actual rendering is not verified. Public plugin directory publication is not implemented.
