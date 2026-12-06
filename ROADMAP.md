# Roadmap

Experimental development; public source repository. Milestones describe evidence and scope, not a stable release promise.

| Workstream | Current status | Evidence / tracker |
| --- | --- | --- |
| Connection, OAuth, diagnostics | Live Linux proof of concept | M00–M03, validation guide |
| Repository foundation | Implemented | #2 |
| Compact dashboard and themes | Implemented; real-device visual checks remain | #3, #11, #20, #22 |
| Portable diagnostics | CI verified | #8 |
| Stable ngrok connectivity | Live assigned hostname; remembered authorization implemented; live reboot pending | #13, #14, #59 |
| Linux desktop and setup | Implemented, initial real-device install and systemd fix | #9, #22, #24, #26 |
| Reliable jobs | CI and 30-second live regression passed; durable opt-in archive merged | #28, #39, #59 |
| Windows/macOS native packaging | Pending | #9 |
| Durable OAuth and restart recovery | Remembered authorization and last-mode restore implemented on POSIX and Windows private storage; real reboot pending | #14, #59, #60 |
| Transport termination investigation | Recovery guards merged; original provider error not reproduced | #30, #59 |
| Independent security review | Pending | Release gate |
| Public beta / stable release | Blocked on release gates | Source is public; no stable release yet |

## Next priorities

1. Verify Linux desktop controls, restart/reconnect, cancellation and longer jobs end-to-end with ChatGPT, Claude and Gemini (#59).
2. Investigate provider transport termination with sanitized timing evidence and controlled reconnect tests. Never blindly replay commands.
3. Validate the implemented Windows private OAuth/history storage (#60) on real devices, including bounded, revocable authorization and the explicit last-mode preference keeping its original deadline.
4. Validate Windows/macOS native installers and supported client compatibility, including actual free-tier availability.
5. Complete independent security review, process lifecycle testing, reproducible packaging and release documentation.

## Release gates

- Reproducible clean installation and uninstall.
- Negative OAuth/PKCE/approval tests and independent security review.
- Verified command cancellation and process cleanup.
- Real client compatibility and accurate plan/limit documentation.
- No credentials, private endpoints or personal command output in the repository.
- Explicit maintainer approval before publishing packages or declaring a stable release.

Use GitHub Issues as the source of truth. Implementation tickets #14, #30, #39 and #60 are closed; remaining acceptance criteria are preserved in #59. Release gates remain open.

## Device Workspace generation

- #38: logical project groups, bounded FIFO and scoped request IDs.
- #39: opt-in durable history, principal binding and interrupted-job recovery; no automatic replay.
- #40: locally approved sharing foundation, then provider attachments and interactive OS screenshot picker.
- #41: verify actual provider discovery, schema refresh, image/resource output and negotiated Tasks support.
