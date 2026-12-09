# Command execution and recovery

FreeMCP runs locally approved jobs asynchronously. The tools require OAuth. The pairing page offers a disclosed Full Access option, unchecked by default; select it only if you trust the linked providers. Full Access requires explicit local consent, allows a configured duration or no separate access timer within the bridge lifetime and valid OAuth, and remembers the last explicit local selection on supported private stores for the exact remembered provider identities. Stop/Start restores only a still-valid choice with its original deadline; Need Review clears it. No separate startup approval is needed. An unremembered provider or changed identity cannot inherit the grant. Neither mode is a sandbox. Use a regular dedicated test account.

## Submit once, then poll

Use an absolute executable path and a valid absolute working directory. For a harmless test, use your installed Python executable with arguments that print a marker. Record the non-secret bridge_instance from get_capabilities and pass expected_bridge_instance when submitting to guard against process restarts. Supply an optional unique request_id (8–64 letters, digits, underscores or hyphens) for each intended operation. Retry with the same ID and identical arguments only if necessary. An unkeyed request is not deduplicated.

| Tool | Purpose |
| --- | --- |
| request_command | Submit a job, receive its ID immediately |
| command_status | Poll status and bounded stdout/stderr by job ID |
| list_commands | Recover retained IDs and statuses by workspace/request ID, with pagination |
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

Use explicit workspace IDs from `create_workspace`; request IDs are deduplicated within each workspace. `list_commands` accepts workspace_id, request_id and an offset. A workspace is not a security or filesystem boundary.

## Troubleshooting

| Symptom | Check | Safe next action |
| --- | --- | --- |
| Transport disconnected or submission response lost | Reconnect to the same bridge; compare `bridge_instance` from `get_capabilities`, and use `list_commands` with the same workspace and request ID. | Poll the retained ID using `command_status`. A running job can continue without the client. If a retry is necessary on the same instance, use the same request ID and identical arguments. Never blindly repeat an unkeyed command. |
| OAuth expired | Recover authorization separately from job status. | Reconnect the authorized client and inspect the known job; expiry alone does not establish a command outcome. |
| Job is `timed_out` | Inspect `command_status` and retained output. | The engine stopped the process at its configured bound; inspect side effects before deciding whether any new operation is necessary. |
| Cancellation requested | Poll `command_status` after `cancel_command`. | Wait for a terminal status; detached descendants may survive. Verify the actual outcome locally before any new request. |
| Bridge restarted or job missing | Compare bridge instance, retained job list and optional archive. | Use `list_saved_jobs` and `read_saved_job` if enabled for the same client. An interrupted/evicted or missing record is not proof that a command failed or never ran. Inspect local effects; never auto-replay. |

On Linux, inspect service logs with `freemcp logs`. Sanitize URLs, authorization codes, command arguments and private output before reporting. See [installation diagnostics](installation.md#diagnostics-and-limitations) and [validation](validation.md).

The 30-second live test passed on Linux; the provider's reported Session terminated error has not been reproduced. See [validation](validation.md).

## Optional private job history

On supported POSIX systems and Windows with native private storage, the owner can opt in to an owner-only local archive. It stores up to 128 results for seven days. POSIX output is not encrypted; Windows output is encrypted using current-user DPAPI. Output may contain sensitive information. Disable and purge from the local dashboard if you no longer need it.

| Tool | Purpose |
| --- | --- |
| list_saved_jobs | Find retained results for the authenticated client by request ID, historical workspace or offset |
| read_saved_job | Read retained output by exact job ID with character-based pagination |

The archive keeps partial-output checkpoints every five seconds while a job runs. After abrupt process exit, the last saved active record becomes interrupted, with incomplete output; no job is automatically replayed. Failed archive writes block new submissions until the storage problem is resolved. Only the same authorized OAuth client can retrieve its records. Windows native persistence is an experimental implementation; live Windows reboot and provider validation remain tracked in [#59](https://github.com/0PeterAdel/free-device-to-mcp/issues/59).

The integrated CI suite includes real local lost-response recovery, keyed deduplication, separate-process archive recovery, and bounded storage tests. Actual provider reconnect, OS reboot, long-running tasks and cancellation remain release gates (#59).
