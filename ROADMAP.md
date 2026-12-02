# Roadmap

Experimental development; public source repository. Milestones describe evidence and scope, not a stable release promise.

| Workstream | Current status | Evidence / tracker |
| --- | --- | --- |
| Connection, OAuth, diagnostics | Live Linux proof of concept | M00–M03, validation guide |
| Repository foundation | Implemented | #2 |
| Compact dashboard and themes | Implemented; real-device visual checks remain | #3, #11, #20, #22 |
| Portable diagnostics | CI verified | #8 |
| Stable ngrok connectivity | Live assigned hostname; restart authorization remains partial | #13, #14 |
| Linux desktop and setup | Implemented, initial real-device install and systemd fix | #9, #22, #24, #26 |
| Reliable jobs | CI and 30-second live regression passed | #28 |
| Windows/macOS native packaging | Pending | #9 |
| Durable OAuth and restart recovery | Partial; client registration retained on POSIX only | #14 |
| Transport termination investigation | Open; longer execution alone does not prove resolution | [#30](https://github.com/0PeterAdel/free-device-to-mcp/issues/30) |
| Independent security review | Pending | Release gate |
| Public beta / stable release | Blocked on release gates | Source is public; no stable release yet |

## Next priorities

1. Verify Linux desktop controls, restart/reconnect, cancellation and longer jobs end-to-end with the existing provider.
2. Investigate provider transport termination with sanitized timing evidence and controlled reconnect tests. Never blindly replay commands.
3. Complete bounded and revocable authorization lifecycle and Windows credential-storage design. Do not persist Full Access.
4. Validate Windows/macOS native installers and supported client compatibility, including actual free-tier availability.
5. Complete independent security review, process lifecycle testing, reproducible packaging and release documentation.

## Release gates

- Reproducible clean installation and uninstall.
- Negative OAuth/PKCE/approval tests and independent security review.
- Verified command cancellation and process cleanup.
- Real client compatibility and accurate plan/limit documentation.
- No credentials, private endpoints or personal command output in the repository.
- Explicit maintainer approval before publishing packages or declaring a stable release.

Use GitHub Issues as the source of truth. Close items only after acceptance criteria are met.

## Device Workspace generation

- #38: logical project groups, bounded FIFO and scoped request IDs.
- #39: opt-in durable history, principal binding and interrupted-job recovery; no automatic replay.
- #40: locally approved sharing foundation, then provider attachments and interactive OS screenshot picker.
- #41: verify actual provider discovery, schema refresh, image/resource output and negotiated Tasks support.
