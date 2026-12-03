# Device Workspace preview

FreeMCP is evolving from a command bridge into a locally controlled device workspace. This is an experimental implementation, not a production security boundary or a stable release.

## Provider workflow

1. Run `get_capabilities` after authentication. Read the advertised limits, feature flags and tool names; use only supported features. `initialize.instructions` also describes the workflow.
2. Create a logical workspace with `create_workspace({name})`, or explicitly reuse its returned ID. The bridge cannot infer a host's chat/conversation identity. Legacy clients can omit workspace_id to use Default.
3. Submit `request_command` with workspace_id and a unique request_id, then keep the job ID. Approved requests enter the bounded queue; queued/awaiting approval is not a failure.
4. Poll `command_status` using the job ID and returned stdout/stderr offsets. Do not wait on one transport request or blindly repeat an operation.
5. After a transport interruption, use `list_workspaces` and `list_commands` with workspace_id and offset. Pagination is a snapshot of current history, so new submissions can shift offsets. Retry the same request_id and identical arguments only if necessary. A different workspace has a separate request-ID namespace.

## Boundaries

There are at most 16 workspaces including Default, 32 approved queued jobs, 128 retained jobs and one executing general command at a time. FIFO is by submission order among approved jobs. This avoids simultaneous edits by separate chats but does not isolate filesystem paths, credentials or OS permissions. All chats using the same paired client share the same device authorization. A queued Full Access job needs new local review when the access grant changes before launch. Existing command timeout bounds are unchanged (120s default, 900s maximum). Live workspaces and job state remain in memory. Completed jobs can be evicted. Optional private job history is separate; it does not restore workspaces or execute old jobs.

## Local file and screenshot sharing

In the local dashboard, select an individual file or a PNG/JPEG screenshot you already captured, then confirm disclosure to the paired OAuth client. This permission is independent of Full Access. Up to four files of 256 KiB each can be shared for up to ten minutes, bounded by bridge lifetime. No arbitrary paths or public links are accepted. The client calls `list_shared_files` and `read_shared_file` with an exact ID. PNG/JPEG return standard MCP image blocks; UTF-8 text and generic binary files return embedded resource blocks. Unsupported MIME types are treated as generic binary. Files are untrusted data. Revoke a share locally to stop further retrieval; this cannot recall already disclosed bytes. Restart clears shares. Actual rendering and downloadable attachment behavior depend on the provider and must be verified. A screenshot picker is not yet implemented.

## Next milestones

- #39: opt-in private durable job result store. Bind records to authenticated principals and the resource origin, restrict local storage, set retention and purge controls, mark interrupted work without replay, and never persist Full Access. Include restart/rotation/revocation and corruption tests.
- #40: interactive OS screenshot picker with visible local consent; no unattended capture. Provider-to-device imports require verified file metadata, a bounded safe download/staging path and separate approval. No arbitrary URL fetch or auto-execution.
- #41: live provider verification. Scan/refresh the plugin tools, call capability discovery, run the workspace workflow, exercise long jobs and inspect actual image/resource handling. OpenAI documents file input metadata at https://developers.openai.com/plugins/reference (openai/fileParams); this is host-specific and not yet advertised. Modern negotiated MCP Tasks extension is a separate compatibility milestone, see https://tasks.extensions.modelcontextprotocol.io/specification/draft/tasks.

Never claim ChatGPT or another host supports a feature solely because the MCP descriptor can express it.

## Optional private job history (Linux/macOS preview)

Enable it locally in Settings → Private job history only if you want potentially sensitive command output retained. Default is off. A local owner-only archive stores whitelisted result metadata and output for jobs submitted after opt-in; it does not store executable arguments, cwd, reason, OAuth credentials, or Full Access grants as fields. Output itself may contain sensitive content. Retention is at most 128 records with a seven-day policy (cleanup on access/startup and periodically while running, not while powered off). It is not encrypted at rest. The archive is bound to the exact MCP resource and a hash of the verified OAuth client registration. Re-pair the same client after restart and call `list_saved_jobs` / `read_saved_job` (paged output). Jobs left active become `interrupted`, never replayed. A retained keyed request in the same workspace is rejected rather than resubmitted. Live workspaces themselves reset on restart; read the old results by archived ID. This is bounded deduplication, not an exactly-once guarantee. Disable & purge from local Settings to delete the archive records; revocation cannot retract data already sent to a provider. A storage failure blocks untracked new archived commands or surfaces a local error; final output may remain only in live memory if its archive write fails. Windows storage and real provider restart verification remain pending. Do not use this preview as a production backup.


## Direct project files and screenshots

The device owner grants a specific project directory once in **Device files & screenshots** with a known workspace ID and duration (1–120 minutes). The provider calls `list_file_scopes`, `list_workspace_files` (relative directory path or "."), then `read_workspace_file` (exact relative path). It receives MCP resource/image content without manual selection of every file. Maximum 1 MiB per file, 100 visible entries per listing, eight concurrent grants. POSIX only; canonical absolute folder path, owner-owned regular files and directories, no hidden entries, traversal, symlinks, hard-linked files or crossing devices. Grants are in memory, bound to the paired OAuth client and logical workspace, and can be revoked locally. Revocation does not recall disclosed content. This is a boundary for the file tools, not an OS sandbox for terminal commands. Do not use command execution to bypass a denied grant.

For an actual screenshot, open the installed native Linux Wayland desktop app with /usr/bin/grim available. Under Screen access, choose a workspace and allow a 1–15 minute grant. The provider calls `request_screenshot` with the workspace ID and reason, then `screenshot_status` with the returned ID. The native helper requests a desktop notification and captures one downscaled JPEG of all outputs via a fixed grim command; no remote-supplied shell command or path. At most six requests per grant, ten seconds minimum between requests, 1 MiB maximum; one pending capture at a time. No periodic capture or background daemon. The helper must stay open; stale heartbeat, grant expiration, restart or revocation stops new requests and discards retained images. A desktop notification is requested before capture, but actual notification display depends on the desktop. Screen contents may contain private data; only grant access when appropriate. Incoming provider attachments, Windows file scopes, macOS/Windows screen capture and real host image rendering remain pending. Existing individual file sharing remains optional.

Native backend reference: https://man.archlinux.org/man/grim.1.en
