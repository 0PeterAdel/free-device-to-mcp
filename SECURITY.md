# Security policy

Experimental software. No supported stable release yet. Report vulnerabilities privately through GitHub private vulnerability reporting if enabled, or contact the maintainer privately. Never disclose exploit details or credentials in public issues.

The MCP endpoint is remotely reachable during a session. OAuth authenticates clients, not the safety of model-generated commands. Treat tool arguments, files and outputs as untrusted. Fixed diagnostics may run automatically; other commands require single-use, expiring local approval of exact executable, arguments and working directory. Approved commands have the OS user's permissions; approval is not a sandbox. Use a dedicated non-privileged account. Do not run as root or administrator or tunnel the dashboard.

Release gates include negative authentication, callback, PKCE and replay tests; approval bypass tests; secret handling; process isolation and descendant cleanup; timeouts and cancellation; real OS and client tests. Revoke the session and stop the server and tunnel if credentials are disclosed.
