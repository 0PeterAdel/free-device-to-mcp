# Architecture and protocol notes

FreeMCP bridges compatible remote MCP clients to a local computer. It does not run an AI model itself and does not require a separate model API key. Provider eligibility and ngrok limits still apply.

```mermaid
flowchart LR
    A[ChatGPT / Claude / Gemini] -->|HTTPS| B[ngrok tunnel]
    B --> C[FreeMCP OAuth + tools]
    C --> D[Local permission checks]
    D --> E[Commands / jobs]
    D --> F[Scoped files / screenshots]
    G[Native dashboard] -->|Review / revoke| D
    E -->|Results| C
    F -->|Approved content| C
```

The local dashboard is not the public MCP endpoint. General terminal execution is not an OS sandbox: approved commands run with the account's permissions; file scopes restrict dedicated file tools only. Read [SECURITY.md](../SECURITY.md).

## Provider identity and access

The providers share one HTTPS origin, /mcp path, bridge port 8769, and locally displayed pairing code. The dashboard remains loopback-only on port 8770. Each provider has a distinct OAuth principal and automatic workspace. Activity tabs filter by provider; file and screenshot grants are locally authorized and client/workspace-bound. Full-file grants are broad read-only permissions, not project containment. Full Access is session-wide across connected providers, not an OS security boundary. A new pairing clears any saved command mode and defaults to Need Review; new automatic access requires explicitly selecting Full Access during that pairing or later in the local dashboard.

For remembered sessions on POSIX and on Windows with native private storage, the origin-bound store retains credential digests and absolute expirations, never raw bearer tokens. Windows uses current-user DPAPI with an owner-only ACL. The explicit last-mode preference stores only the exact remembered client IDs, selected duration and original absolute deadline, not a bearer credential or queued grant. On bridge restart it restores a still-valid Full Access choice without a new prompt only when every recorded client is the current remembered set for the same origin, bounded by the new bridge deadline and valid OAuth. It never creates a new deadline or adds identities. Fresh pairing without Full Access consent, disconnect, Need Review, revocation or a changed session duration clears it, and an expired deadline is not renewed. Access tokens last up to 30 minutes; refresh rotation is bounded by the 30-day authorization lifetime. A provider without refresh must reauthorize after access expiry. Disconnect revokes its saved authorization and volatile grants. Unapproved DCR registrations expire after ten minutes unless a valid pending consent/code exchange exists. Failed persistence does not claim a provider workspace or replace prior valid refresh credentials. Corruption fails closed. Windows native end-to-end validation remains in [#59](https://github.com/0PeterAdel/free-device-to-mcp/issues/59).

## Client discovery and OAuth compatibility

ChatGPT uses its supported exact callback routes. Claude Web accepts the documented `https://claude.ai/api/mcp/auth_callback`; Google registrations accept up to six allowed HTTPS callback URLs, with bounded /r/ and /a/ paths. Exact registered redirect matching, resource binding, PKCE and local consent remain mandatory.

Google requests with the documented `User-Agent: Google` receive a 401 OAuth challenge before JSON validation if there is no valid token. User-agent identification never grants permissions. Authenticated MCP JSON POSTs support bounded chunked HTTP framing only on /mcp (16 KiB decoded, 128 data chunks, strict CRLF and chunk sizes, no combined Content-Length/Transfer-Encoding or unsupported trailers). OAuth endpoints remain length-delimited.

The Google approval callback uses a no-store, no-referrer HTML continuation with automatic document navigation and a Continue to Gemini link, avoiding propagation of restrictive consent-form CSP through Google's multi-hop redirect. ChatGPT and Claude retain HTTP 303 behavior. These changes resolved observed Gemini linking and discovery problems in the maintainer's live demo; host-side compatibility is still experimental.

See [client setup](clients.md), [official Gemini OAuth requirements](https://developers.google.com/connected-apps/mcp/oauth) and [validation](validation.md). Provider icon rendering, public listings and unsupported clients are not guaranteed.

## Jobs and recovery

See [execution](execution.md) for bridge-instance guards, request identity, output limits, cancellation, durable archive and retry behavior. Real provider-side termination remains unreproduced and tracked in #59.

## Desktop implementation

See [native desktop](desktop-discovery.md) for GTK/WebKitGTK shell, local service controls and visual acceptance criteria; [installation](installation.md) for software updates and ngrok setup.
