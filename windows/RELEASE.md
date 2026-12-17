# Windows desktop release checklist

1. Review the final native shell and launcher; require green foundation, visual, and package workflows. Run the native shell on actual Windows x64 and ARM64 where applicable, including DPI changes, first launch and owned stop/restart. Do not claim those tests from CI compilation.
2. Download the three artifacts named `windows-desktop-win-x64`, `windows-desktop-win-arm64`, and `windows-desktop-win-x86` from the reviewed exact commit. Each includes the standalone executable and its size/SHA-256 JSON. Verify the actual files against those records.
3. In a reviewed source commit, populate `windows/desktop-packages.json` with the matching platform size and SHA-256 values, and set a fresh version tag (never replace an existing pinned release). Keep unsupported or unvalidated platforms absent rather than claiming full support.
4. Publish a release in the official repository with that exact tag and the matching `FreeMCP.Desktop-<rid>.exe` assets. Never substitute rebuilt bytes after pinning. Do not publish artifacts from arbitrary fork PRs. No release publishing is automatic.
5. Test `py -3 start.py` from a clean official checkout on a regular-user machine without the .NET SDK: explicit package download, cached launch, missing WebView2 (signed installer accepted/declined/failed), declined download, corrupted cache, `--browser`, `--no-app`, and origin/duration preservation. Do not merge an unverified default-native path.
6. Keep WebView2 Evergreen security updates enabled. Rebuild and publish new pins for .NET/WebView2 SDK security updates. Code signing, native installer, safe in-app update application and actual ARM64 lifecycle validation are separate release gates.

Validate the new Start at sign-in switch, removal of its exact current-user Startup folder shortcut, real sign-in/reboot, account restoration and original Full Access deadline across source updates, and native Update & Restart for both running and offline bridges. Verify refusal for active jobs, foreign startup entry, dirty checkout, and rollback/restart failure. No first-time permission is silently granted.

## Release gate after real-device report (2026-12-08)

The public `v0.3.4-preview.1` is a historical unsigned preview, not a clean-install recommendation. The reported interactive Setup failure was `Unknown constant "userprofile"`, and the old desktop displayed a blank/native fallback when startup could not establish port availability. Hosted silent smoke did not exercise all interactive dependency probes.

Before another public Windows release: build a new immutable version; test a fresh regular-user Windows 10/11 desktop without Python/ngrok and, where possible, without WebView2/WinGet; exercise the graphical ngrok token and domain flow, real dependency installation, Start/Stop/Restart, offline and connected shared dashboard, upgrade/uninstall, and provider connection. Use a dedicated consenting test account; never put credentials in issues, logs, screenshots or CI. Verify ARM64 on ARM64 hardware. Record results rather than interpreting skipped hosted tests as passes.

### Code signing

No signing certificate is configured yet. Use a publicly trusted Authenticode signing identity (and timestamp) for the desktop EXE, Setup and uninstaller. Verify signatures before release, then generate checksums from final signed bytes. Self-signed certificates and disabling Windows security are not substitutes. SignPath Foundation may support eligible open-source projects; acceptance and owner verification are not guaranteed. Review https://signpath.org/terms and https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation. Even a valid signature may initially show a reputation warning. Do not claim that SmartScreen has been solved until verified.

## 0.3.6 recovery candidate

Real-device 0.3.5 testing reported an unmanaged destination and WinGet decimal -1978335189 (0x8A15002B, no applicable update). The candidate keeps the existing application directory and AppId, hides the destination page, replaces packaged files in place, and recognizes interrupted installs with a valid marker, a matching AppId registration, identifiable legacy launcher/bridge sources, or generated-cache-only residue in the default directory. Known generated Python bytecode is cleared; unrelated files and per-user state are retained. Unknown directories, source checkouts and reparse points in package paths are refused. No parallel recovery directory is created. The installer and runtime also check Store aliases and WinGet package directories; a broken PATH executable must not hide a working portable executable. An already-installed/no-update code is not sufficient by itself: ngrok must actually run. On the no-update error, attempt the official WinGet repair once; if it still fails, offer official ngrok repair guidance. No force overwrite, forced uninstall, or security bypass. Validate the interactive recovery on a real device before claiming it resolved.

## 0.3.8 candidate

PR #123 fixed obsolete ngrok 3.3.1, inherited desktop stdin and malformed ngrok domains on a real Windows device. The follow-up tests the compiled installer itself with missing or obsolete ngrok and explicit `/ACCEPTDEPENDENCIES=yes` consent, rather than updating the agent in a test script first. Interactive setup attempts the official existing-agent self-updater before requiring WinGet. The version floor is a tested compatibility baseline, not a guarantee of future account requirements. Real-device full installer, signing and ARM64 execution remain release gates.

## 0.3.9 interface-scale candidate

Real-device feedback confirms Windows launch and connection now work, but the interface appears larger than Linux. Both hosts nominally use 900×720 logical window dimensions. Windows Auto scale accounts for the monitor work area and DPI, never changes OS scaling, and is bounded to 85–100%; explicit 80–150% options are available in Settings → General → Interface scale and saved per user. High Contrast keeps 100% in Auto. Hosted WebView2 smoke checks actual viewport changes at 100% and 80%; real-device 125/150% appearance remains unverified. Signing remains separate.
