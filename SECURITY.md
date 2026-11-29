# Security policy

Experimental software. No supported stable release yet. Report vulnerabilities privately through GitHub private vulnerability reporting if enabled, or contact the maintainer privately. Never disclose exploit details or credentials in public issues.

The MCP endpoint is remotely reachable during a session. OAuth authenticates clients, not the safety of model-generated commands. Treat tool arguments, files and outputs as untrusted. Fixed diagnostics may run automatically; other commands default to single-use, expiring local approval of exact executable, arguments and working directory. The experimental prototype also includes a locally enabled time-limited Full Access mode; do not enable it on an ordinary workstation or exposed deployment. Prefer Need Review. Approved commands have the OS user's permissions; approval is not a sandbox. Use a dedicated non-privileged account. Do not run as root or administrator or tunnel the dashboard.

Release gates include negative authentication, callback, PKCE and replay tests; approval bypass tests; secret handling; process isolation and descendant cleanup; timeouts and cancellation; real OS and client tests. Revoke the session and stop the server and tunnel if credentials are disclosed.

Known limitations: executable-name filtering is not an elevation or sandbox boundary; an approved process can invoke other programs. Local processes may access the loopback dashboard; a separate OS-level trust boundary is needed. Returning to Review does not stop already running processes. Process-tree cleanup and token/session isolation need independent review. Do not treat this prototype as production-ready or publish it before these release gates are addressed.

No-expiration mode removes only the bridge runtime deadline, not authorization deadlines. Access tokens expire within 30 minutes; refresh grants within 24 hours of original issuance and rotation does not extend that limit. Duration changes return to Need Review. Stop the bridge when not needed; no-expiration does not provide durable authorization across restarts.

Stable mode on POSIX retains only approved client registration metadata, including hashed client secrets, after successful PKCE code exchange. Storage is owner-only, origin-bound, and atomically replaced; malformed or insecure storage fails startup. Bearer tokens, refresh credentials, pairing secrets and automatic access permissions are never persisted. This is not an OS keychain or a sandbox. Windows registry storage is not implemented.

Full Access is locally confirmed and capped at one hour, never restored after restart; Need Review remains the default. Linux service installation is opt-in and not enabled at boot. The native shell is local-only, not a new execution boundary.

Long-running approved jobs have a bounded 1–900 second timeout, independent of transport requests and subject to the bridge deadline. Cancellation is best effort (POSIX process group / Windows direct child); detached descendants remain a known limitation. Outputs and job IDs remain in memory only. Optional request IDs prevent duplicate execution within the same process; no exactly-once guarantee across restart. No authorization or elevation changes.
