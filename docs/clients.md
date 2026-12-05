# Connect your AI assistant

Start FreeMCP with `freemcp run`, open the desktop app with `freemcp app`, and expand **Connect**. Copy the server URL ending in `/mcp`. Keep Need Review enabled for your first test. The ChatGPT instructions follow maintainer-supplied screenshots. Provider menus may vary.

## One URL, three providers

All supported connection flows use the same ngrok HTTPS origin, `/mcp` path, and local port 8769. No extra ngrok endpoint or API key is needed. The dashboard stays private on port 8770. Choose the provider in Connect to see its setup link. Use the same locally displayed pairing code for each provider during the running bridge session. Each provider authenticates separately and receives its own automatic workspace. Connect all three without restarting. Stop pauses access; remembered OAuth connections can resume after restart. Disconnect a provider locally to revoke its saved authorization. A provider's saved registration remains assigned until disconnected or expired; the same registration can reauthorize. Activity Log tabs filter by connected provider. File grants and shares explicitly target a connected provider workspace; screen capture has one locally selected grant at a time. Full Access applies to all currently connected providers and resets to Need Review when another provider pairs.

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

The assigned ngrok hostname remains the same when the agent restarts with the same account configuration. Linux/macOS retain successfully paired client registrations for that exact origin. On POSIX devices, choose Remember this connection on the authorization page to store only owner-restricted token digests and absolute expirations. Access tokens last up to 30 minutes; refresh-capable clients can renew automatically within a 30-day authorization window. Existing connections from earlier versions need a final pairing after upgrading. The same local code can authorize each provider separately during a bridge session. Other provider connections remain active. Restart issues a fresh shared pairing code for new connections and restores remembered authorization, but never restores Full Access, file or screen grants. End-to-end reboot recovery remains unverified.

## Command results

General commands return a job ID immediately. Poll status rather than repeating the request. See [execution guide](execution.md) for output paging, request IDs and cancellation. On transport failure, reconnect and inspect retained jobs before deciding whether any action needs to be repeated.

## Other clients

Other MCP clients are not currently supported by the callback allowlist. Do not bypass authentication to obtain compatibility. Provider icon metadata is advertised but actual rendering is not verified. Public plugin directory publication is not implemented.

## Access preferences and Gemini troubleshooting

The first connection preselects Full Access using the saved duration (60 minutes on a new profile). It requires explicit local confirmation; Need Review remains available. The same saved preference drives the home controls and settings, while the active countdown reflects the server deadline. New provider pairing resets the grant. Gemini accepts up to six unique Google callback URLs for one registration; all callbacks must match the existing allowlist. HTTP HEAD discovery advertises the OAuth challenge and sanitized route status logs help identify pre-registration failures. These compatibility changes do not establish a successful live Gemini connection. See Gemini Developer Mode's Event Log for failed requests.

## Remembered provider authorization

Stop/Start, application relaunch and a stable software update do not require manual OAuth pairing while the provider's remembered token is valid or it can refresh automatically. The server keeps only hashed credentials in an origin-bound owner-only file; no raw bearer credentials, pending codes or execution grants are persisted. Refresh tokens rotate and expire after a maximum of 30 days from authorization. Providers that do not negotiate refresh must reauthorize after their access token expires. The Disconnect button revokes the saved connection and in-memory grants; changing hostname, explicit revocation or expiration requires fresh pairing. Native Windows persistence is not implemented. Actual provider behavior after restart must still be tested.

### First connection and Google discovery

The pairing page offers a preselected, clearly described Full Access option. Entering the code and authorizing that option enables automatic execution immediately for the running session, without an extra local confirmation dialog. Uncheck it to use Need Review. No separate timer is the initial preference; the bridge and OAuth deadlines still apply. Existing saved permissions are not silently elevated and restart/refresh does not restore Full Access. Settings can change the timer or revoke it. Google requests with the documented `User-Agent: Google` receive a standard HTTP 401 OAuth challenge before body validation if no valid token is present, including empty discovery probes. The user agent is not used to grant any permission. Live Gemini validation is still required.

Gemini transport compatibility: authenticated MCP JSON POSTs may arrive as HTTP/1.1 chunked bodies via ngrok. FreeMCP supports bounded chunked JSON on `/mcp` only, with a 16 KiB decoded limit, at most 128 data chunks, strict framing, and rejection of combined Content-Length/Transfer-Encoding or unsupported trailers. OAuth endpoints remain length-delimited. This addresses the observed post-token HTTP 400; live Gemini tool discovery still needs retesting.

### Gemini account linking callback

For Google OAuth relay redirect URIs, the approval POST returns a no-store HTML continuation with a no-referrer policy, immediate document navigation and a visible Continue to Gemini fallback. This avoids propagating the consent form's CSP form-action policy through Google's multi-hop callback chain without removing CSP. Exact registered callback validation, authorization code, state, issuer and PKCE remain unchanged. ChatGPT and Claude retain their original HTTP 303 behavior. Live Google account linking is still subject to Google's client/backend availability.

Transport recovery (#30): get_capabilities reports a random non-secret bridge_instance that changes on process restart. Record it and a unique request_id before submission; pass expected_bridge_instance to request_command to reject accidental replays after restart. After a lost response, list_commands can filter by request_id and workspace, then command_status retrieves the original result using character offsets. A same-instance retry with exactly the original request parameters returns the same job, even if the original working directory no longer exists. Missing history is not evidence that a command never executed. Never automatically rerun across restart. Sanitized disconnect logs identify the bridge instance, authenticated provider (or unknown), and elapsed time without tokens or request contents. Real provider-side termination remains unverified.

OAuth recovery: an unapproved dynamic registration expires after ten minutes unless a valid consent/code exchange is in progress. Approved identities are not evicted. If saving remembered authorization fails, no new provider workspace is claimed and prior refresh credentials remain unchanged. Corrupt private stores fail closed; do not delete them automatically. Disconnect the old provider explicitly before pairing a different registered client. Windows private storage and real reboot validation remain open under #14.

Durable history (#39): the optional owner-only archive stores bounded partial-output checkpoints every five seconds while a job runs. A crash leaves the last successfully saved snapshot marked interrupted, never replayed. Exact request-id and historical workspace filters allow authenticated lookup after a process restart, including retired workspaces. Output page lengths are in characters. A write error preserves the previous snapshot and blocks new command admission until the archive error is resolved; existing running jobs are not automatically repeated. UTF-8 storage avoids excessive JSON escaping for non-ASCII output. Retention remains seven days/128 records, opt-in, not encrypted; Windows native private storage and actual provider reboot validation remain outstanding.
