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
    private static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--self-test") { WindowGeometry.SelfTest(); return 0; }
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using var identity = WindowsIdentity.GetCurrent();
        if (new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator))
        {
            MessageBox.Show("Run FreeMCP as a regular user, not Administrator.", "FreeMCP");
            return 2;
        }
        bool signIn=args.Length==3 && args[2]=="--sign-in";
        if ((!signIn && args.Length is not (2 or 4)) || !Path.IsPathFullyQualified(args[0]) ||
            !Path.IsPathFullyQualified(args[1]) || !File.Exists(args[0]) ||
            !File.Exists(Path.Combine(args[1], "start.py")))
        {
            MessageBox.Show("Start the desktop from windows/run.ps1 in the FreeMCP checkout.", "FreeMCP");
            return 2;
        }
        int? minutes=60;
        if (args.Length==4)
        {
            if (args[3]=="none") minutes=null;
            else if (int.TryParse(args[3],out int value) && value>=1 && value<=1440) minutes=value;
            else { MessageBox.Show("Invalid bridge duration.","FreeMCP"); return 2; }
        }
        using var singleton=new Mutex(true,@"Local\FreeMCP.Desktop",out bool first);
        if (!first) return 0;
        using var window = new DesktopWindow(args[0], Path.GetFullPath(args[1]),args.Length==4?args[2]:null,minutes,signIn);
        Application.Run(window);
        return window.UseBrowserFallback?42:0;
    }
}

internal static class WindowGeometry
{
    internal static Rectangle Fit(Rectangle work, int dpi, Rectangle previous, bool initial)
    {
        int Scale(int value) => (int)Math.Round(value * dpi / 96.0);
        int width = Math.Min(initial ? Scale(620) : Math.Max(1, previous.Width), work.Width);
        int height = Math.Min(initial ? Scale(760) : Math.Max(1, previous.Height), work.Height);
        int x = initial ? work.Left + (work.Width - width) / 2 : Math.Clamp(previous.Left, work.Left, work.Right - width);
        int y = initial ? work.Top + (work.Height - height) / 2 : Math.Clamp(previous.Top, work.Top, work.Bottom - height);
        return new Rectangle(x, y, width, height);
    }

    internal static void SelfTest()
    {
        foreach (int dpi in new[] {96, 120, 144, 168, 192})
        foreach (var work in new[] {new Rectangle(0,0,1920,1040),new Rectangle(-1366,0,1366,728),new Rectangle(20,30,800,420)})
        foreach (bool initial in new[] {true,false})
        {
            var result=Fit(work,dpi,new Rectangle(-3000,3000,5000,5000),initial);
            if (!work.Contains(result) || result.Width<1 || result.Height<1) throw new InvalidOperationException("Window escaped work area");
        }
        if (Fit(new Rectangle(0,0,1920,1040),96,Rectangle.Empty,true).Size != new Size(620,760))
            throw new InvalidOperationException("Default size changed");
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
    private readonly int? initialDuration;
    private readonly WebView2 view = new() { Dock = DockStyle.Fill, Visible = false };
    private readonly TextBox origin = new() { Dock = DockStyle.Fill, PlaceholderText = "Assigned ngrok URL (blank uses saved setup)" };
    private readonly Button start = new() { Text = "Start", AutoSize = true };
    private readonly Button stop = new() { Text = "Stop", AutoSize = true, Enabled = false };
    private readonly Button refresh = new() { Text = "Refresh", AutoSize = true, Enabled = false };
    private readonly Button updates = new() { Text = "Check for Updates", AutoSize = true };
    private readonly Button installUpdate = new() { Text = "Update & Restart", AutoSize = true, Enabled = false };
    private readonly CheckBox startup = new() { Text = "Start at sign-in", AutoSize = true, Enabled = false };
    private readonly Label updateStatus = new() { Text = "Updates: not checked", AutoSize = true };
    private readonly Label storageStatus = new() { Text = "Checking private storage…", AutoSize = true };
    private readonly Button setupStorage = new() { Text = "Install private storage (pywin32)", AutoSize = true, Enabled = false };
    private bool storageKnown,storageAvailable,storageBusy;
    private string? updateCurrent,updateTarget;
    private DateTime lastUpdateCheck=DateTime.MinValue;
    private bool updating, startupBusy, startupKnown, startupEnabled;
    private bool updateRequested=true;
    private bool? previousOnline;
    private readonly ComboBox duration = new() { DropDownStyle = ComboBoxStyle.DropDownList, Width = 132 };
    private readonly Label status = new() { Text = "Stopped", AutoSize = true, Dock = DockStyle.Fill };
    private readonly Label offline = new() {
        Text = "FreeMCP is offline.\nEnter your assigned ngrok URL on the first launch, then select Start.",
        TextAlign = ContentAlignment.MiddleCenter, Dock = DockStyle.Fill
    };
    private readonly System.Windows.Forms.Timer poll = new() { Interval = 1000 };
    private readonly HttpClient http = new(new HttpClientHandler { UseProxy = false, AllowAutoRedirect = false })
    { Timeout = TimeSpan.FromSeconds(2) };
    private Process? child;
    internal bool UseBrowserFallback { get; private set; }
    private bool ready, busy, polling, closing, allowClose, navigating, stopSent, checkingUpdates;
    private string? expectedResource;
    private DateTime startedAt;

    public DesktopWindow(string python, string root,string? initialOrigin=null,int? initialMinutes=60,bool signIn=false)
    {
        this.python = python; this.root = root; initialDuration=initialMinutes;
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
        duration.Items.AddRange(["Saved duration", "1 hour", "No expiration"]);
        duration.SelectedIndex=0;
        if (initialOrigin is not null)
        {
            origin.Text=initialOrigin;
            if (initialMinutes is null) duration.SelectedIndex=2;
            else if (initialMinutes==60) duration.SelectedIndex=1;
            else { duration.Items.Add(initialMinutes.Value+" minutes"); duration.SelectedIndex=3; }
        }
        controls.Controls.AddRange([start, stop, refresh, updates, installUpdate, startup, duration, updateStatus, storageStatus, setupStorage]);
        layout.SizeChanged += (_, _) => status.MaximumSize=new Size(Math.Max(100,layout.ClientSize.Width-24),0);
        var surface = new Panel { Dock = DockStyle.Fill };
        surface.Controls.Add(view);
        surface.Controls.Add(offline);
        layout.Controls.Add(origin, 0, 0);
        layout.Controls.Add(controls, 0, 1);
        layout.Controls.Add(status, 0, 2);
        layout.Controls.Add(surface, 0, 3);
        Controls.Add(layout);
        start.Enabled = false;
        Shown += async (_, _) => { ClampToWorkArea(true); await InitializeBrowserAsync();
            if (ready && (signIn || !string.IsNullOrWhiteSpace(initialOrigin))) await StartAsync();
            await RefreshStartupAsync(); await RefreshStorageAsync(); await CheckUpdatesAsync(); };
        DpiChanged += (_, _) => BeginInvoke(new Action(() => ClampToWorkArea(false)));
        start.Click += async (_, _) => await StartAsync();
        stop.Click += async (_, _) => await StopAsync();
        refresh.Click += async (_, _) => { await PollAsync(); if (view.Visible) view.Reload(); };
        updates.Click += async (_, _) => { updateRequested=true; await CheckUpdatesAsync(); };
        installUpdate.Click += async (_, _) => await ApplyUpdateAsync();
        startup.Click += async (_, _) => await ToggleStartupAsync();
        setupStorage.Click += async (_, _) => await SetupStorageAsync();
        poll.Tick += async (_, _) => { await PollAsync(); bool online=child is not null && !child.HasExited;
            if (previousOnline!=online) { previousOnline=online; updateRequested=true; }
            if (updateRequested || DateTime.UtcNow-lastUpdateCheck>=TimeSpan.FromDays(7)) await CheckUpdatesAsync(); };
        FormClosing += OnClosing;
    }

    private void ClampToWorkArea(bool initial)
    {
        Rectangle area = Screen.FromControl(this).WorkingArea;
        int Scale(int value) => (int)Math.Round(value * DeviceDpi / 96.0);
        MinimumSize = new Size(Math.Min(Scale(340), area.Width), Math.Min(Scale(360), area.Height));
        if (WindowState != FormWindowState.Normal) return;
        Bounds = WindowGeometry.Fit(area,DeviceDpi,Bounds,initial);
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
            // Keep dashboard's explicit local approval dialogs visible.
            core.Settings.AreDefaultScriptDialogsEnabled = true;
            core.Settings.IsZoomControlEnabled = true;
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
            if (IsDisposed || closing) return;
            ShowOffline("Could not initialize Microsoft Edge WebView2.");
            if (MessageBox.Show(this,"WebView2 initialization failed before the bridge started. Switch to browser mode?","FreeMCP",MessageBoxButtons.YesNo,MessageBoxIcon.Warning)==DialogResult.Yes)
            { UseBrowserFallback=true; BeginInvoke(new Action(Close)); }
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
            // Local native Start also starts the fixed screen helper; no capture grant is implied.
            info.ArgumentList.Add("--screen-helper");
            if (supplied.Length > 0) { info.ArgumentList.Add("--url"); info.ArgumentList.Add(supplied); }
            if (duration.SelectedIndex==1) { info.ArgumentList.Add("--minutes"); info.ArgumentList.Add("60"); }
            else if (duration.SelectedIndex==2) info.ArgumentList.Add("--no-expiration");
            else if (duration.SelectedIndex==3 && initialDuration is int custom) { info.ArgumentList.Add("--minutes"); info.ArgumentList.Add(custom.ToString(System.Globalization.CultureInfo.InvariantCulture)); }
            child = Process.Start(info) ?? throw new InvalidOperationException();
            stopSent=false;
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
        if (polling || busy || closing || updating || child is null) return;
        polling = true;
        try
        {
            Process owned = child;
            if (owned.HasExited)
            {
                int exit = owned.ExitCode;
                owned.Dispose(); child = null;
                if (ready) view.CoreWebView2.Navigate("about:blank");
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
        start.Enabled = ready && !busy && !closing && !updating && !storageBusy && child is null;
        stop.Enabled = !busy && !closing && !updating && child is not null;
        refresh.Enabled = ready && !busy && !closing && !updating && child is not null;
        origin.Enabled = !busy && !closing && !updating && child is null;
        duration.Enabled = origin.Enabled;
        updates.Enabled = !checkingUpdates && !closing && !updating;
        installUpdate.Enabled = updates.Enabled && !busy && !storageBusy && updateCurrent is not null && updateTarget is not null;
        startup.Enabled = startupKnown && !startupBusy && !closing && !updating && !storageBusy;
        setupStorage.Enabled=storageKnown && !storageAvailable && !storageBusy && !busy && !updating && !closing && child is null;
        setupStorage.Visible=!storageAvailable;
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
            if (!stopSent && !owned.HasExited)
            {
                stopSent=true;
                try { await owned.StandardInput.WriteLineAsync("stop"); }
                catch (IOException) { }
                catch (InvalidOperationException) { }
                finally { owned.StandardInput.Close(); }
            }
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

    // Fixed helper entrypoint, no WebView messaging or remote execution.
    private async Task<JsonElement> LifecycleAsync(params string[] args)
    {
        var info=new ProcessStartInfo(python) { WorkingDirectory=root, UseShellExecute=false,
            CreateNoWindow=true, RedirectStandardOutput=true, RedirectStandardError=true };
        info.ArgumentList.Add(Path.Combine(root,"windows_lifecycle.py"));
        foreach (string arg in args) info.ArgumentList.Add(arg);
        using var proc=Process.Start(info) ?? throw new InvalidOperationException("Local lifecycle helper unavailable.");
        var output=proc.StandardOutput.ReadToEndAsync();
        var errors=proc.StandardError.ReadToEndAsync();
        // The helper bounds network subprocesses internally. Do not kill it
        // midway through a Git transaction or assume a timed-out update failed.
        await proc.WaitForExitAsync();
        string result=await output; await errors;
        using var doc=JsonDocument.Parse(result);
        if (proc.ExitCode!=0) throw new InvalidOperationException(
            doc.RootElement.TryGetProperty("error",out var error)?error.GetString():"Local lifecycle action failed.");
        return doc.RootElement.Clone();
    }

    private async Task RefreshStorageAsync()
    {
        try { var state=await LifecycleAsync("storage");
            storageAvailable=state.GetProperty("available").GetBoolean();storageKnown=true;
            storageStatus.Text=storageAvailable?"Private account storage ready":"Install pywin32 once to remember accounts and Full Access (stop bridge first).";
        } catch { storageKnown=false; storageStatus.Text="Private storage status unavailable"; }
        finally { UpdateButtons(); }
    }

    private async Task SetupStorageAsync()
    {
        if (storageBusy || child is not null || busy || updating || closing) return;
        storageBusy=true;UpdateButtons();storageStatus.Text="Installing private storage from PyPI…";
        try { await LifecycleAsync("install-storage"); }
        catch (Exception ex) { MessageBox.Show(this,ex.Message,"FreeMCP private storage"); }
        finally { storageBusy=false; await RefreshStorageAsync(); await RefreshStartupAsync(); }
    }

    private async Task RefreshStartupAsync()
    {
        startupBusy=true; UpdateButtons();
        try { var state=await LifecycleAsync("startup-status",Environment.ProcessPath!);
            startupEnabled=state.GetProperty("enabled").GetBoolean(); startup.Checked=startupEnabled; startupKnown=true; startup.Text="Start at sign-in";
        } catch { startupKnown=false; startup.Checked=false; startup.Text="Startup unavailable"; }
        finally { startupBusy=false; UpdateButtons(); }
    }

    private async Task ToggleStartupAsync()
    {
        if (!startupKnown || startupBusy || updating || closing) return;
        bool desired=startup.Checked;
        startupBusy=true; UpdateButtons();
        try { var state=await LifecycleAsync(desired?"startup-enable":"startup-disable",Environment.ProcessPath!);
            startupEnabled=state.GetProperty("enabled").GetBoolean();
        } catch (Exception ex) { MessageBox.Show(this,ex.Message,"FreeMCP startup"); }
        finally { startup.Checked=startupEnabled; startupBusy=false; UpdateButtons(); }
    }

    private async Task CheckUpdatesAsync()
    {
        if (checkingUpdates || updating || busy || closing) return;
        checkingUpdates=true; updateRequested=false; lastUpdateCheck=DateTime.UtcNow;
        updateCurrent=updateTarget=null; updateStatus.Text="Checking updates…"; UpdateButtons();
        try
        {
            var result=await LifecycleAsync("check");
            bool available=result.GetProperty("status").GetString()=="available";
            if (available) { updateCurrent=result.GetProperty("current").GetString(); updateTarget=result.GetProperty("target").GetString(); }
            updateStatus.Text=available?"Update available · "+updateTarget![..7]:"Up to date";
        }
        catch (Exception ex) { updateStatus.Text="Update check unavailable · "+ex.Message; }
        finally { checkingUpdates=false; if (!IsDisposed) UpdateButtons(); }
    }

    private async Task<bool> RestartAndVerifyAsync()
    {
        await StartAsync();
        var deadline=DateTime.UtcNow.AddSeconds(40);
        while (DateTime.UtcNow<deadline && child is not null && !child.HasExited)
        {
            if (await DashboardHealthyAsync()) return true;
            await Task.Delay(350);
        }
        return false;
    }

    private async Task ApplyUpdateAsync()
    {
        if (updating || checkingUpdates || busy || closing || storageBusy || updateCurrent is null || updateTarget is null) return;
        string current=updateCurrent,target=updateTarget;
        bool online=child is not null && !child.HasExited;
        string owner=Guid.NewGuid().ToString("N");
        bool reserved=false, stopped=false, moved=false;
        updating=true; UpdateButtons(); updateStatus.Text="Preparing verified update…";
        try
        {
            await LifecycleAsync("prepare",current,target);
            if (online)
            {
                if (!await DashboardHealthyAsync()) throw new InvalidOperationException("Owned bridge is not healthy.");
                await LifecycleAsync("reserve",owner); reserved=true;
                if (!await StopAsync()) throw new InvalidOperationException("Owned bridge did not stop; update aborted.");
                stopped=true;
            }
            await LifecycleAsync("apply",current,target); moved=true;
            if (online && !await RestartAndVerifyAsync()) throw new InvalidOperationException("Updated bridge failed its health check.");
            updateStatus.Text="Updated · "+target[..7]+" · dashboard restarted";
            updateCurrent=updateTarget=null;
        }
        catch (Exception ex)
        {
            string message=ex.Message;
            try
            {
                if (moved)
                {
                    if (!await StopAsync()) throw new InvalidOperationException("Updated launcher is still running; rollback refused.");
                    await LifecycleAsync("rollback",current,target);
                }
                if (online && stopped)
                {
                    var state=await LifecycleAsync("verify",current);
                    if (!state.GetProperty("matches").GetBoolean()) throw new InvalidOperationException("Previous checkout not verified.");
                    if (!await RestartAndVerifyAsync()) throw new InvalidOperationException("Previous bridge did not restart.");
                }
                else if (reserved && !stopSent) await LifecycleAsync("release",owner);
                updateStatus.Text="Update not applied · "+message;
            }
            catch { updateStatus.Text="Update recovery requires local attention; no forced reset or unrelated process termination."; }
        }
        finally { updating=false; updateRequested=true; UpdateButtons(); }
    }

    private async void OnClosing(object? sender, FormClosingEventArgs e)
    {
        if (allowClose) return;
        e.Cancel = true;
        if (closing || busy || checkingUpdates || updating || startupBusy || storageBusy) return;
        closing = true; UpdateButtons();
        if (!await StopAsync()) { closing = false; UpdateButtons(); return; }
        poll.Stop(); http.Dispose(); allowClose = true;
        Close();
    }
}
