# Validation evidence

2026-11-29: experimental Python MCP server on Omarchy Linux, via temporary Cloudflare HTTPS tunnel, from normal ChatGPT chat.
- M00: fixed probe and dependent verification returned exit 0.
- M01.3: OAuth pairing and authenticated probe/verification returned exit 0.
- M02: eight successful authenticated calls: probe, verification, kernel, uptime, memory, disk, GPU and Python version. Dashboard screenshots confirmed activity.
- M03: 29 local HTTP integration assertions passed, including OAuth, approval, rejection, expiry, replay and dashboard isolation; live M03: ten successful calls including two locally reviewed general commands.

These are prototype observations, not independent security certification or repository CI results. No private endpoints, pairing codes, tokens or machine identifiers are included. Windows/macOS and free AI client tiers remain unverified.

Next: reproduce with checked-in tests, run clean installs on all three platforms, check process isolation and cancellation, verify client-plan compatibility and record limitations.

- M03.1: System/Light/Dark selection and browser app mode added; prior local HTTP assertions passed; native window rendering not independently verified.
- M03.2: two authenticated probe calls and four read-only general commands succeeded on Linux, with approval reported as full_access for the latter four. No elevation or destructive operation was tested.
- M03.3: compact UI and original MCP icon metadata; ten additional HTTP checks and syntax checks were reported by the prototype development run. Real-device UI and provider icon rendering remain unverified.

The original M03.3 Python source is now tracked under prototype/. Repository smoke tests are a distinct test suite, not a rerun of the historical assertion counts. No public release or security certification is implied.
