# Windows code signing policy (preparation)

Current Windows previews are **unsigned**. No signing service has approved FreeMCP and no production signing certificate is configured. A checksum establishes byte integrity, not publisher identity. Never disable SmartScreen or ask users to install a self-signed root certificate.

FreeMCP is Apache-2.0 open source. The maintainer can apply to [SignPath Foundation](https://signpath.org/) for qualifying OSS code signing. Eligibility is discretionary: review the [requirements](https://signpath.org/terms), especially project reputation, software security and privacy, reviewer/approver roles, multi-factor authentication, source provenance and manual release approval. Remote agent/device control must be disclosed accurately; do not claim approval or hide the application's capabilities.

Before applying or signing:
- The repository owner must confirm maintainers, reviewers and release approvers, and ensure MFA is enabled.
- Document user-consented remote access, ngrok traffic and provider connections accurately; see [security policy](../SECURITY.md) and [installation guide](../docs/installation.md), and publish the [Privacy Policy](https://0peteradel.github.io/free-device-to-mcp/privacy.html).
- Build only from reviewed source using trusted CI. Keep signer keys and service credentials in the approved service, never Git, logs, artifacts or chat. No signing from unreviewed fork workflows.
- Sign the desktop executable before packaging, arrange signing of the Inno uninstaller with the provider's supported build/signing workflow, then sign the final installer. Timestamp each signature. Check publisher identity, chain and timestamp on the final signed bytes; regenerate checksum manifests after signing.
- Publish signed assets only after signature verification and manual maintainer approval. Verify on a clean Windows VM. A valid signature does not guarantee immediate SmartScreen reputation.

Alternative routes: Microsoft Store MSIX (Microsoft signs after certification; packaging and policy approval are separate work) or a publicly trusted code-signing certificate from a CA. A signed MSI/EXE is required for the Store's EXE route. See [Microsoft code signing options](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options) and [SmartScreen reputation](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation).

No production signing provider or identity is selected yet. The verification script checks already signed files, not a signing implementation.
