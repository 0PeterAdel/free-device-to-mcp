# Validation evidence

2026-11-29: experimental Python MCP server on Omarchy Linux, via temporary Cloudflare HTTPS tunnel, from normal ChatGPT chat.
- M00: fixed probe and dependent verification returned exit 0.
- M01.3: OAuth pairing and authenticated probe/verification returned exit 0.
- M02: eight successful authenticated calls: probe, verification, kernel, uptime, memory, disk, GPU and Python version. Dashboard screenshots confirmed activity.
- M03: 29 local HTTP integration assertions passed, including OAuth, approval, rejection, expiry, replay and dashboard isolation; live M03 client verification is pending.

These are prototype observations, not independent security certification or repository CI results. No private endpoints, pairing codes, tokens or machine identifiers are included. Windows/macOS and free AI client tiers remain unverified.

Next: reproduce with checked-in tests, run clean installs on all three platforms, check process isolation and cancellation, verify client-plan compatibility and record limitations.
