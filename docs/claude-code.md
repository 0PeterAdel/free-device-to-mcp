# FreeMCP in Claude Code (experimental)

FreeMCP has a demonstrated Claude Web connection on the maintainer's Linux device. Claude Code CLI connectivity has not yet been validated end to end. This guide describes a candidate workflow using the existing approved Web connector, not a claim of native CLI support.

## Use your Claude Web connector

1. Install and start FreeMCP with a dedicated non-administrator test account. Follow [installation](installation.md) and read [security](../SECURITY.md).
2. Select Need Review locally before connecting. Check the local access mode again after authorization; never grant Full Access just to make a test pass.
3. Pair FreeMCP using [Claude Web setup](clients.md#claude-web--experimental). Keep the bridge running, and do not share the pairing code, private Server URL, or tokens.
4. Install Claude Code using its [official setup guide](https://code.claude.com/docs/en/setup). Sign in with the same eligible claude.ai account using the official login flow.
5. Start a fresh Claude Code session in a disposable test project and enter `/mcp`. Check whether the claude.ai FreeMCP connector appears and is authenticated. See [Claude Code's connector documentation](https://code.claude.com/docs/en/mcp#use-mcp-servers-from-claudeai).
6. Alternatively, the official `claude mcp add --web` workflow requires Claude Code 2.1.330+ on Pro, Max or Ultra, or 2.1.332+ on Team or Enterprise (subject to organization policy). Use your own HTTPS Server URL and complete authorization yourself in the browser. Do not commit the URL into project configuration.

Connector synchronization requires an active claude.ai subscription login, not API-key or third-party-provider authentication. See the [official connector requirements](https://code.claude.com/docs/en/mcp#use-mcp-servers-from-claudeai).

## Read-only smoke test

Ask Claude Code: "Use the FreeMCP connector to check available disk space. Do not run general commands, access files, or change anything."

Verify that the fixed disk diagnostic was actually invoked in FreeMCP's local activity log, that the result matches the device, and that no command, file, or screen permission was expanded. Disconnect or stop the test bridge after the test. If the connector is absent or authentication fails, record the failure rather than bypassing OAuth.

## Direct HTTP registration is not supported yet

FreeMCP currently accepts the exact Claude Web redirect URI `https://claude.ai/api/mcp/auth_callback`. Claude Code's direct HTTP OAuth flow uses a local callback such as `http://localhost:PORT/callback`; this is not accepted by the current redirect policy. The Web connector route above uses Claude's existing connector mechanism instead. Do not relax the redirect allowlist, disable authentication, use a bearer token copied from a browser, or expose the dashboard as a workaround.

Native CLI registration requires a separately reviewed implementation, including exact callback matching, PKCE, resource binding, client isolation, expiry and negative authorization tests. Do not publish a direct-HTTP catalog template until the actual flow has passed those checks and a real-client test.

## Validation checklist

- [ ] Record Claude Code version, OS and relevant account eligibility (no identifying account information).
- [ ] Confirm connector discovery through the existing claude.ai connection.
- [ ] Confirm a fixed read-only diagnostic with matching local activity evidence.
- [ ] Verify rejected or expired authorization cannot access tools, using isolated fixtures.
- [ ] Confirm disconnect and Need Review behavior without granting additional permissions.
- [ ] Record sanitized results in [validation](validation.md); distinguish real-client evidence from synthetic tests.

This is an experimental verification plan. A successful Web pairing alone does not establish CLI compatibility or official listing in any catalog.
