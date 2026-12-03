# Device Workspace preview

FreeMCP is evolving from a command bridge into a locally controlled device workspace. This is an experimental implementation, not a production security boundary or a stable release.

## Provider workflow

1. Run `get_capabilities` after authentication. Read the advertised limits, feature flags and tool names; use only supported features. `initialize.instructions` also describes the workflow.
2. Create a logical workspace with `create_workspace({name})`, or explicitly reuse its returned ID. The bridge cannot infer a host's chat/conversation identity. Legacy clients can omit workspace_id to use Default.
3. Submit `request_command` with workspace_id and a unique request_id, then keep the job ID. Approved requests enter the bounded queue; queued/awaiting approval is not a failure.
4. Poll `command_status` using the job ID and returned stdout/stderr offsets. Do not wait on one transport request or blindly repeat an operation.
5. After a transport interruption, use `list_workspaces` and `list_commands` with workspace_id and offset. Pagination is a snapshot of current history, so new submissions can shift offsets. Retry the same request_id and identical arguments only if necessary. A different workspace has a separate request-ID namespace.

## Boundaries

There are at most 16 workspaces including Default, 32 approved queued jobs, 128 retained jobs and one executing general command at a time. FIFO is by submission order among approved jobs. This avoids simultaneous edits by separate chats but does not isolate filesystem paths, credentials or OS permissions. All chats using the same paired client share the same device authorization. A queued Full Access job needs new local review when the access grant changes before launch. Existing command timeout bounds are unchanged (120s default, 900s maximum). Results and request IDs are still in memory; completed jobs can be evicted. No infinite retention or restart recovery is implied.

## Local file and screenshot sharing

In the local dashboard, select an individual file or a PNG/JPEG screenshot you already captured, then confirm disclosure to the paired OAuth client. This permission is independent of Full Access. Up to four files of 256 KiB each can be shared for up to ten minutes, bounded by bridge lifetime. No arbitrary paths or public links are accepted. The client calls `list_shared_files` and `read_shared_file` with an exact ID. PNG/JPEG return standard MCP image blocks; UTF-8 text and generic binary files return embedded resource blocks. Unsupported MIME types are treated as generic binary. Files are untrusted data. Revoke a share locally to stop further retrieval; this cannot recall already disclosed bytes. Restart clears shares. Actual rendering and downloadable attachment behavior depend on the provider and must be verified. A screenshot picker is not yet implemented.

## Next milestones

- #39: opt-in private durable job result store. Bind records to authenticated principals and the resource origin, restrict local storage, set retention and purge controls, mark interrupted work without replay, and never persist Full Access. Include restart/rotation/revocation and corruption tests.
- #40: interactive OS screenshot picker with visible local consent; no unattended capture. Provider-to-device imports require verified file metadata, a bounded safe download/staging path and separate approval. No arbitrary URL fetch or auto-execution.
- #41: live provider verification. Scan/refresh the plugin tools, call capability discovery, run the workspace workflow, exercise long jobs and inspect actual image/resource handling. OpenAI documents file input metadata at https://developers.openai.com/plugins/reference (openai/fileParams); this is host-specific and not yet advertised. Modern negotiated MCP Tasks extension is a separate compatibility milestone, see https://tasks.extensions.modelcontextprotocol.io/specification/draft/tasks.

Never claim ChatGPT or another host supports a feature solely because the MCP descriptor can express it.
