# AI clients

## ChatGPT normal chat — experimental verified flow

1. Start FreeMCP (`freemcp run` on installed Linux, or portable launcher per the installation guide).
2. Open the desktop dashboard and select Connect.
3. Create a custom MCP connection with the assigned HTTPS origin followed by /mcp. Configure OAuth with dynamic client registration and scope probe where supported.
4. Verify the authorization page origin and enter the one-time code shown locally. Never share it.
5. Select the connection in chat. Run the probe and dependent verification and compare local activity.

This flow was verified on the maintainer's account. ChatGPT Free is not verified. Plan and plugin availability vary.

## Reconnect

The assigned ngrok hostname remains the same when the agent restarts with the same account configuration. Linux/macOS retain successfully paired client registrations for that exact origin. Access and refresh tokens are not retained across bridge restart. Use fresh local pairing when required; old pre-persistence registrations may need to be created again once. End-to-end reboot recovery remains unverified.

## Command results

General commands return a job ID immediately. Poll status rather than repeating the request. See [execution guide](execution.md) for output paging, request IDs and cancellation. On transport failure, reconnect and inspect retained jobs before deciding whether any action needs to be repeated.

## Other clients

Claude and other MCP clients are not currently supported by the ChatGPT-specific OAuth callback allowlist. Do not bypass authentication to obtain compatibility. Provider icon metadata is advertised but actual rendering is not verified. Public plugin directory publication is not implemented.
