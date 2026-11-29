# Validation evidence

## Historical prototype observations — 2026-11-29

Initial Omarchy Linux proof of concept used a temporary Cloudflare tunnel. That tunnel mode is historical and no longer supported by the active runtime.

- M00: fixed probe and dependent verification succeeded.
- M01.3: OAuth pairing and authenticated probe/verification succeeded.
- M02: eight authenticated calls succeeded, including kernel, uptime, memory, disk, GPU and Python diagnostics.
- M03: 29 local integration assertions reported; ten live calls succeeded, including two locally reviewed general commands.
- M03.2: six live calls succeeded, including four read-only commands under locally enabled Full Access.
- M03.3: ten additional HTTP checks and syntax checks reported. These historical assertion counts are not the current repository test count.

## Current runtime evidence — 2026-11-29

A stable ngrok connection and Linux desktop workflow were exercised on the maintainer device. Initial systemd setup exposed an invalid WorkingDirectory directive, fixed in #24. A screenshot showed the native dashboard running. Latest integrated header behavior and full install/uninstall validation remain open.

### Long-command regression

| Test | Result |
| --- | --- |
| Old engine, 8-second synthetic command | Success, 8,034 ms |
| Old engine, 22-second synthetic command | Timed out after 20,003 ms, exit -9 |
| Updated engine, live probe | Exit 0, 14 ms |
| Updated engine, dependent SHA256 verification | Exit 0, 26 ms |
| Updated engine, 30-second synthetic command | Success, 30,025 ms, exit 0 |
| Live output before completion | START received during running state |
| Final result retrieved later | START and FREEMCP_30S_OK, no truncation or incomplete output |

The updated result was retrieved from the existing in-memory job without resubmitting. No private URL, pairing secret, account details or machine identifier is recorded here.

### Repository CI

[PR #28 CI run](https://github.com/0PeterAdel/free-device-to-mcp/actions/runs/46299112261) passed all six OS/Python matrix jobs. Linux ran 53 tests, including the actual >20-second regression, live output, pagination, cancellation, timeout, retention, deduplication and review-mode checks. Some platform-specific tests are skipped on other operating systems.

## Not yet verified

- The original provider error `McpServerError: Session terminated` was not reproduced; its cause is not established.
- Live 60/120-second jobs, cancellation and reconnect after an actual transport drop.
- Durable jobs or authorization after bridge restart; current results are memory-only.
- Native Windows/macOS installation, other providers, free client tiers and provider icon rendering.
- Independent security certification and production-grade process isolation.

These are experimental observations, not a production reliability guarantee. Use sanitized, synthetic data for subsequent tests.
