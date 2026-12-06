using System.Diagnostics;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Security.Principal;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace FreeMCP.Desktop;

internal static class Program
{
    [STAThread]
    private static void Main(string[] args)
    {
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using var identity = WindowsIdentity.GetCurrent();
        if (new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator))
        {
            MessageBox.Show("Run FreeMCP as a regular user, not Administrator.", "FreeMCP");
            return;
        }
        if (args.Length != 2 || !Path.IsPathFullyQualified(args[0]) ||
            !Path.IsPathFullyQualified(args[1]) || !File.Exists(args[0]) ||
            !File.Exists(Path.Combine(args[1], "start.py")))
        {
            MessageBox.Show("Start the desktop from windows/run.ps1 in the FreeMCP checkout.", "FreeMCP");
            return;
        }
        using var window = new DesktopWindow(args[0], Path.GetFullPath(args[1]));
        Application.Run(window);
    }
}

internal sealed class DesktopWindow : Form
{
    private const string Dashboard = "http://127.0.0.1:8770/";
    private const int MaximumStateBytes = 2 * 1024 * 1024;
    private static readonly HashSet<string> ExternalLinks = new(StringComparer.Ordinal)
    {
        "https://chatgpt.com/plugins", "https://claude.ai/", "https://gemini.google.com/devmode"
    };
    private readonly string python, root;
    private readonly WebView2 view = new() { Dock = DockStyle.Fill, Visible = false };
    private readonly TextBox origin = new() { Dock = DockStyle.Fill, PlaceholderText = "Assigned ngrok URL (blank uses saved setup)" };
    private readonly Button start = new() { Text = "Start", AutoSize = true };
    private readonly Button stop = new() { Text = "Stop", AutoSize = true, Enabled = false };
    private readonly Button refresh = new() { Text = "Refresh", AutoSize = true, Enabled = false };
    private readonly Label status = new() { Text = "Stopped", AutoSize = true, Dock = DockStyle.Fill };
    private readonly Label offline = new() {
        Text = "FreeMCP is offline.\nEnter your assigned ngrok URL on the first launch, then select Start.",
        TextAlign = ContentAlignment.MiddleCenter, Dock = DockStyle.Fill
    };
    private readonly System.Windows.Forms.Timer poll = new() { Interval = 1000 };
    private readonly HttpClient http = new(new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false })
    { Timeout = TimeSpan.FromSeconds(2) };
    private Process? child;
    private bool ready, busy, polling, closing, allowClose, navigating;
    private string? expectedResource;
    private DateTime startedAt;

    public DesktopWindow(string python, string root)
    {
        this.python = python; this.root = root;
        Text = "Free Device to MCP";
        AutoScaleMode = AutoScaleMode.Dpi;
        Font = SystemFonts.MessageBoxFont;
        StartPosition = FormStartPosition.Manual;
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, ColumnCount = 1, RowCount = 4, Padding = new Padding(8) };
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent, 100));
        var controls = new FlowLayoutPanel { AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Dock = DockStyle.Fill, WrapContents = true };
        controls.Controls.AddRange([start, stop, refresh]);
        var surface = new Panel { Dock = DockStyle.Fill };
        surface.Controls.Add(view);
        surface.Controls.Add(offline);
        layout.Controls.Add(origin, 0, 0);
        layout.Controls.Add(controls, 0, 1);
        layout.Controls.Add(status, 0, 2);
        layout.Controls.Add(surface, 0, 3);
        Controls.Add(layout);
        start.Enabled = false;
        Shown += async (_, _) => { ClampToWorkArea(true); await InitializeBrowserAsync(); };
        DpiChanged += (_, _) => BeginInvoke(new Action(() => ClampToWorkArea(false)));
        start.Click += async (_, _) => await StartAsync();
        stop.Click += async (_, _) => await StopAsync();
        refresh.Click += async (_, _) => { await PollAsync(); if (view.Visible) view.Reload(); };
        poll.Tick += async (_, _) => await PollAsync();
        FormClosing += OnClosing;
    }

    private void ClampToWorkArea(bool initial)
    {
        Rectangle area = Screen.FromControl(this).WorkingArea;
        int Scale(int value) => (int)Math.Round(value * DeviceDpi / 96.0);
        MinimumSize = new Size(Math.Min(Scale(340), area.Width), Math.Min(Scale(360), area.Height));
        if (WindowState != FormWindowState.Normal) return;
        int width = Math.Min(initial ? Scale(620) : Width, area.Width);
        int height = Math.Min(initial ? Scale(760) : Height, area.Height);
        int x = initial ? area.Left + (area.Width - width) / 2 : Math.Clamp(Left, area.Left, area.Right - width);
        int y = initial ? area.Top + (area.Height - height) / 2 : Math.Clamp(Top, area.Top, area.Bottom - height);
        SetBounds(x, y, width, height);
    }

    private async Task InitializeBrowserAsync()
    {
        try
        {
            string data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "FreeMCP", "WebView2");
            var environment = await CoreWebView2Environment.CreateAsync(userDataFolder: data);
            await view.EnsureCoreWebView2Async(environment);
            var core = view.CoreWebView2;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.NavigationStarting += (_, e) =>
            {
                if (e.Uri != Dashboard && e.Uri != "about:blank")
                {
                    e.Cancel = true;
                    if (e.IsUserInitiated && ExternalLinks.Contains(e.Uri)) OpenExternal(e.Uri);
                }
            };
            core.NewWindowRequested += (_, e) =>
            {
                e.Handled = true;
                if (e.IsUserInitiated && ExternalLinks.Contains(e.Uri)) OpenExternal(e.Uri);
            };
            core.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
            core.NavigationCompleted += (_, e) =>
            {
                navigating = false;
                if (!e.IsSuccess) { ShowOffline("Dashboard not ready; retrying local connection."); }
            };
            core.ProcessFailed += (_, _) => { ready = false; ShowOffline("WebView2 failed. Stop and reopen the desktop."); UpdateButtons(); };
            ready = true;
            poll.Start();
            UpdateButtons();
        }
        catch
        {
            ShowOffline("Microsoft Edge WebView2 Runtime is required. Install it from Microsoft, then reopen FreeMCP.");
        }
    }

    private static void OpenExternal(string url)
    {
        // Only the exact three documented provider links; no arbitrary URLs or native bridge.
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
        catch { MessageBox.Show("Could not open the provider link in your browser.", "FreeMCP"); }
    }

    private static async Task<bool> PortIsFreeAsync(int port)
    {
        using var socket = new TcpClient(AddressFamily.InterNetwork);
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(2));
        try { await socket.ConnectAsync(IPAddress.Loopback, port, timeout.Token); return false; }
        catch (SocketException e) when (e.SocketErrorCode == SocketError.ConnectionRefused) { return true; }
        catch { return false; } // Ambiguous or occupied: do not start a competing bridge.
    }

    private async Task StartAsync()
    {
        if (!ready || busy || closing || child is not null) return;
        busy = true; UpdateButtons();
        try
        {
            if (!await PortIsFreeAsync(8769) || !await PortIsFreeAsync(8770))
            {
                ShowOffline("A local service is already listening or its state is unclear. Stop it separately; this app will not take it over.");
                return;
            }
            string supplied = origin.Text.Trim();
            expectedResource = null;
            if (supplied.Length > 0)
            {
                if (!supplied.Contains("://")) supplied = "https://" + supplied;
                if (!Uri.TryCreate(supplied, UriKind.Absolute, out var uri) || uri.Scheme != "https" ||
                    !uri.IsDefaultPort || uri.UserInfo.Length != 0 || uri.AbsolutePath != "/" ||
                    uri.Query.Length != 0 || uri.Fragment.Length != 0 ||
                    !new[] { ".ngrok-free.dev", ".ngrok-free.app", ".ngrok.app", ".ngrok.dev" }.Any(s => uri.Host.EndsWith(s, StringComparison.OrdinalIgnoreCase)))
                {
                    ShowOffline("Enter the assigned ngrok HTTPS origin, without /mcp.");
                    return;
                }
                supplied = uri.GetLeftPart(UriPartial.Authority);
                expectedResource = supplied + "/mcp";
            }
            var info = new ProcessStartInfo(python)
            {
                WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true
            };
            info.ArgumentList.Add(Path.Combine(root, "start.py"));
            info.ArgumentList.Add("--no-app");
            info.ArgumentList.Add("--desktop-child");
            if (supplied.Length > 0) { info.ArgumentList.Add("--url"); info.ArgumentList.Add(supplied); }
            child = Process.Start(info) ?? throw new InvalidOperationException();
            // Drain streams, but never collect or display pairing codes, tokens or command output.
            child.OutputDataReceived += (_, _) => { };
            child.ErrorDataReceived += (_, _) => { };
            child.BeginOutputReadLine(); child.BeginErrorReadLine();
            startedAt = DateTime.UtcNow;
            ShowOffline("Starting local bridge and verifying the tunnel…");
        }
        catch { ShowOffline("Could not launch FreeMCP. Check Python and ngrok with the portable troubleshooting guide."); }
        finally { busy = false; UpdateButtons(); }
    }

    private async Task<bool> DashboardHealthyAsync()
    {
        using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(2));
        try
        {
            using var response = await http.GetAsync(Dashboard + "state", HttpCompletionOption.ResponseHeadersRead, timeout.Token);
            if (!response.IsSuccessStatusCode) return false;
            using var stream = await response.Content.ReadAsStreamAsync(timeout.Token);
            using var data = new MemoryStream();
            byte[] buffer = new byte[8192];
            int read;
            while ((read = await stream.ReadAsync(buffer.AsMemory(), timeout.Token)) > 0)
            {
                if (data.Length + read > MaximumStateBytes) return false;
                data.Write(buffer, 0, read);
            }
            using var json = JsonDocument.Parse(data.ToArray());
            var state = json.RootElement;
            if (!state.TryGetProperty("url", out var resource) || resource.ValueKind != JsonValueKind.String ||
                !state.TryGetProperty("jobs", out var jobs) || jobs.ValueKind != JsonValueKind.Array ||
                !state.TryGetProperty("connected", out var connected) ||
                connected.ValueKind is not (JsonValueKind.True or JsonValueKind.False)) return false;
            string? url = resource.GetString();
            return url is not null && (expectedResource is null || url == expectedResource);
        }
        catch { return false; }
    }

    private async Task PollAsync()
    {
        if (polling || busy || closing || child is null) return;
        polling = true;
        try
        {
            Process owned = child;
            if (owned.HasExited)
            {
                int exit = owned.ExitCode;
                owned.Dispose(); child = null;
                ShowOffline(exit == 0 ? "Stopped" : "Launcher stopped. Check ngrok authentication, saved URL and the local ports.");
                return;
            }
            bool healthy = ready && await DashboardHealthyAsync();
            if (closing || busy || child != owned || owned.HasExited) return;
            if (healthy)
            {
                status.Text = "Running · local dashboard";
                if (!view.Visible && !navigating)
                {
                    offline.Visible = false; view.Visible = true; navigating = true;
                    view.CoreWebView2.Navigate(Dashboard);
                }
            }
            else
            {
                ShowOffline(DateTime.UtcNow - startedAt < TimeSpan.FromSeconds(35)
                    ? "Starting local bridge…" : "Local dashboard unavailable. Stop or retry; no new bridge will be started automatically.");
            }
        }
        finally { polling = false; UpdateButtons(); }
    }

    private void ShowOffline(string message)
    {
        status.Text = message;
        view.Visible = false;
        offline.Visible = true;
        offline.Text = message;
    }

    private void UpdateButtons()
    {
        start.Enabled = ready && !busy && !closing && child is null;
        stop.Enabled = !busy && !closing && child is not null;
        refresh.Enabled = ready && !busy && !closing && child is not null;
        origin.Enabled = !busy && !closing && child is null;
    }

    private async Task<bool> StopAsync()
    {
        if (busy) return false;
        if (child is null) return true;
        busy = true; UpdateButtons();
        try
        {
            Process owned = child;
            // A private inherited stdin pipe, not a web/API action or a generic process killer.
            try { if (!owned.HasExited) { await owned.StandardInput.WriteLineAsync("stop"); owned.StandardInput.Close(); } }
            catch (IOException) { }
            using var deadline = new CancellationTokenSource(TimeSpan.FromSeconds(25));
            await owned.WaitForExitAsync(deadline.Token);
            owned.Dispose(); child = null;
            if (ready) view.CoreWebView2.Navigate("about:blank");
            ShowOffline("Stopped");
            return true;
        }
        catch
        {
            ShowOffline("The owned launcher has not stopped yet. Retry Stop; unrelated processes will not be terminated.");
            return false;
        }
        finally { busy = false; UpdateButtons(); }
    }

    private async void OnClosing(object? sender, FormClosingEventArgs e)
    {
        if (allowClose) return;
        e.Cancel = true;
        if (closing || busy) return;
        closing = true; UpdateButtons();
        if (!await StopAsync()) { closing = false; UpdateButtons(); return; }
        poll.Stop(); http.Dispose(); allowClose = true;
        Close();
    }
}
