# AI clients

## ChatGPT normal chat — experimental verified flow
1. Launch the prototype and temporary HTTPS tunnel to the MCP port.
2. In ChatGPT Plugins add a custom MCP server.
3. Paste the HTTPS origin with /mcp appended. Configure OAuth with dynamic client registration (DCR) and scope probe where supported. Tool execution requires an authenticated token; do not bypass authentication.
4. Verify the authorization page origin and enter the one-time pairing code displayed locally. Never share the code.
5. Select the plugin in chat; run probe and dependent verification, compare the local history.

This was verified on the maintainer's account, not on ChatGPT Free. Plan availability varies.

## Claude and other clients
Target support is remote MCP Streamable HTTP with OAuth. Current experimental callbacks are ChatGPT-specific; other providers need verified callback and protocol support. Do not bypass authentication to obtain compatibility. Record actual client and plan results.

Stable tunnel mode accepts an explicitly configured HTTPS DNS hostname. OAuth issuer and resource metadata use that exact origin. On Linux/macOS in stable mode, successful client registrations are restored after restart. Tokens are not restored, so fresh pairing is required. Registrations from older builds must be recreated once; real-client reconnect remains unverified. Only ChatGPT callback shapes are currently accepted.
