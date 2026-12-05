# Connect your AI assistant

Install FreeMCP using the [installation guide](installation.md), then start it. On Linux, open **Free Device to MCP** from your app menu and press **Start**. For portable mode, open the local dashboard shown by the launcher.

## One URL, three providers

Open **Connect** and select your assistant. Copy the complete **Server URL** (ending in `/mcp`). Use the same URL and the locally displayed pairing code for each provider; each has its own authorization and workspace.

When authorizing, uncheck **Full Access** to start in **Need Review**. Only authorize the connection if the origin matches your FreeMCP URL. Never share your code or credentials.

## ChatGPT normal chat — experimental verified flow

![Copy the FreeMCP Server URL and connect ChatGPT](images/chatgpt-setup.gif)

1. Open [ChatGPT Plugins](https://chatgpt.com/plugins) → **Add → Add custom MCP server**.
2. Name the connection FreeMCP and paste the Server URL.
3. Select **OAuth or no authentication** (the option used in the verified flow), not **No authentication** alone. FreeMCP requires OAuth for execution. If advanced settings are needed, use dynamic client registration and scope `probe`.
4. Review the notice and create the plugin. Enter the local pairing code and authorize.
5. Select FreeMCP in a chat and ask it to check your available storage without changing anything.

Verified on the maintainer's account. ChatGPT Free and other account eligibility are not verified.

## Claude Web — experimental

1. Open [Claude](https://claude.ai/) → **Customize → Connectors → Add → Custom → Web** (menus can vary).
2. Name it FreeMCP and paste the Server URL.
3. Choose **OAuth** and **Register automatically (DCR)**. Do not use No sign-in or the published-identity option.
4. Verify the authorization page identifies Claude, enter the local pairing code and authorize.
5. Enable FreeMCP in a new chat and test a read-only task.

Real Web pairing and local file organization were demonstrated on the maintainer's Linux device. Free-tier access and broader tool compatibility remain unverified. [Official connector guide](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp).

## Gemini Web — experimental

1. Open [Gemini Connected Apps](https://gemini.google.com/customize/connectors) → **Add a custom app**. Alternatively, use [Developer Mode](https://gemini.google.com/devmode) → Create new.
2. Paste your Server URL, select **Next** and review the Google connection consent. Use dynamic registration; do not invent OAuth credentials.
3. Enter the local pairing code on the FreeMCP authorization page. If needed, press **Continue to Gemini**.
4. Save the custom app, then type `@free` in a new chat and select **Free Device To MCP**.
5. Ask for a read-only diagnostic, such as checking your GPU temperature.

Real Web pairing, discovery of 20 tools and a GPU temperature diagnostic were demonstrated on the maintainer's Linux device. Other actions and reconnect behavior still need validation. Google account eligibility, region and settings can affect availability. See [Gemini custom apps](https://support.google.com/gemini/answer/17209137) and [Developer Mode](https://developers.google.com/connected-apps/mcp/dev-mode/usage).

## Reconnect

- **Remember this connection:** on supported POSIX systems, valid remembered authorization can resume after bridge restart; refresh-capable clients can renew within the authorization window.
- **Disconnect:** revoke a provider locally. Expired authorization, a changed hostname, or a replacement registration requires pairing again.
- **Need Review:** access grants reset when the bridge restarts. Remembering an account alone does not remember Full Access or temporary file/screen permissions. An explicit Settings → Access → Default at startup choice can enable automatic command access only for the exact remembered provider set; Need Review, new pairing, disconnect or changing the session duration clears it.

Real reboot validation remains open in [#59](https://github.com/0PeterAdel/free-device-to-mcp/issues/59); Windows private storage in [#60](https://github.com/0PeterAdel/free-device-to-mcp/issues/60).

## Troubleshooting

- Check that FreeMCP is running and that the full Server URL includes `/mcp`.
- If the provider repeatedly asks to link an account, check the local provider status. Disconnect that provider locally before registering a replacement; do not disconnect the others unnecessarily.
- If actions are missing, refresh or reconnect the provider. Availability varies by account and client version.
- If a task is interrupted, recover its original job ID; do not blindly repeat it. See [execution](execution.md).
- Other MCP clients are not yet supported by the current callback policy. Never bypass OAuth to connect.

Technical OAuth, discovery and transport details are in [architecture](architecture.md). Report bugs without credentials or private command output.
