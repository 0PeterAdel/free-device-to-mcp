# Command execution and recovery

FreeMCP runs locally approved jobs asynchronously. The tools require OAuth. Need Review is the default; Full Access requires a local confirmation, defaults to one hour, permits a locally confirmed custom duration or no access timer within the bridge lifetime and valid OAuth, and resets on restart. Neither mode is a sandbox. Use a regular dedicated test account.

## Submit once, then poll

Use an absolute executable path and a valid absolute working directory. For a harmless test, use your installed Python executable with arguments that print a marker. Supply an optional unique request_id (8–64 letters, digits, underscores or hyphens) for each intended operation. Retry with the same ID and identical arguments only if necessary. An unkeyed request is not deduplicated.

| Tool | Purpose |
| --- | --- |
| request_command | Submit a job, receive its ID immediately |
| command_status | Poll status and bounded stdout/stderr by job ID |
| list_commands | Recover up to 64 recent IDs and statuses |
| cancel_command | Request cancellation of a specific job |

New tools and fields may require client refresh/reconnect. Do not execute the same operation again simply because a transport request failed.

## Bounds

| Setting | Current value |
| --- | --- |
| Default job timeout | 120 seconds |
| Per-job timeout_seconds | 1–900 seconds |
| Output retained per stream | 65,536 bytes |
| Output page | 8,192 characters |
| Job history | 128 entries, completed entries evicted first |
| Pending approvals | 32 |
| Approved queue | 32 |
| Logical workspaces (including default) | 16 |
| Keyed request identity limit | 4,096 per bridge process |

The bridge deadline can shorten a job. Only one general command executes at a time. Additional approved jobs enter a bounded FIFO queue; a queued Full Access request must be reviewed again if its grant changes before execution. Output can be buffered by the subprocess itself. Pass stdout_offset and stderr_offset using their returned next offsets, not byte counts. The local dashboard shows previews rather than the complete retained stream.

Use explicit workspace IDs from `create_workspace`; request IDs are deduplicated within each workspace. `list_commands` accepts a workspace filter and an offset. A workspace is not a security or filesystem boundary.

## Troubleshooting

- A running job can continue when the client transport drops. Reconnect to the same running bridge and use list_commands or the known job ID. The command result is not necessarily lost.
- An expired OAuth credential requires authorization recovery; it is independent of a subprocess timeout.
- If status is timed_out, the engine stopped the process at the configured bound. If cancelled, cancellation was requested and processed; detached descendants may survive.
- Job data and request identities are retained only in memory. A bridge restart loses them. Do not assume a missing job never ran.
- On Linux, inspect service logs with `freemcp logs`. Sanitize URLs, authorization codes, command arguments and private output before reporting.

The 30-second live test passed on Linux; the provider's reported Session terminated error has not been reproduced. See [validation](validation.md).
