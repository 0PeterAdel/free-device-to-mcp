# Installation and platform status

No released installer yet. These are prerequisites and intended test paths.

| Platform | Prerequisites | Evidence |
|---|---|---|
| Linux | Python 3.11+, cloudflared, regular user | Omarchy prototype verified |
| Windows | Python 3.11+, cloudflared, PowerShell, regular user | Pending |
| macOS | Python 3.11+, cloudflared, Terminal, regular user | Pending |

Obtain Python from python.org or a trusted OS package manager, and cloudflared from its official installation guide. Verify python3 --version on Linux/macOS or py -3 --version on Windows, and cloudflared --version.

The prototype listens on 127.0.0.1:8769 (MCP) and 127.0.0.1:8770 (dashboard). For experimental remote access, tunnel only port 8769 using cloudflared tunnel --url http://127.0.0.1:8769. Never tunnel the dashboard. Quick Tunnel URLs are temporary and uptime is not guaranteed. Exact source launch instructions will follow source migration. Stop both processes after testing. Never run as root or administrator.
