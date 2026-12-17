using System.Diagnostics;
using System.Net;
using System.Net.Http;
using System.Net.Sockets;
using System.Security.Principal;
using System.Text.Json;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace FreeMCP.Desktop;

internal static class AppBrand
{
    internal static readonly Icon? Icon = System.Drawing.Icon.ExtractAssociatedIcon(Environment.ProcessPath!);
}

internal static class Program
{
    [STAThread]
    private static int Main(string[] args)
    {
        if (args.Length == 1 && args[0] == "--self-test") { WindowGeometry.SelfTest(); LocalPorts.SelfTest(); DesktopWindow.BackgroundPolicySelfTest(); return 0; }
        Application.SetHighDpiMode(HighDpiMode.PerMonitorV2);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if (args.Length == 1 && args[0] == "--setup-ui-self-test") { SetupDialog.SelfTest(); return 0; }
        if (args.Length == 4 && args[0]=="--shared-ui-self-test")
        {
            // No real launcher, credentials, update or provider actions in this test.
            using var fixture=new DesktopWindow(args[1],args[2],selfTestOutput:args[3]);
            Application.Run(fixture);
            return fixture.SelfTestPassed?0:1;
        }
        using var identity = WindowsIdentity.GetCurrent();
        if (new WindowsPrincipal(identity).IsInRole(WindowsBuiltInRole.Administrator))
        {
            GlassNotice.Show(null,"Regular account required","Run FreeMCP as a regular user, not Administrator.");
            return 2;
        }
        bool signIn=args.Length==3 && args[2]=="--sign-in";
        bool configure=args.Length==3 && args[2]=="--configure";
        if ((!signIn && !configure && args.Length is not (2 or 4)) || !Path.IsPathFullyQualified(args[0]) ||
            !Path.IsPathFullyQualified(args[1]) || !File.Exists(args[0]) ||
            !File.Exists(Path.Combine(args[1], "start.py")))
        {
            GlassNotice.Show(null,"Setup required","Start the desktop from windows/run.ps1 in the FreeMCP checkout.");
            return 2;
        }
        int? minutes=60;
        if (args.Length==4)
        {
            if (args[3]=="none") minutes=null;
            else if (int.TryParse(args[3],out int value) && value>=1 && value<=1440) minutes=value;
            else { GlassNotice.Show(null,"Invalid bridge duration","Choose a valid duration."); return 2; }
        }
        using var singleton=new Mutex(true,@"Local\FreeMCP.Desktop",out bool first);
        // A second local launch can only ask the existing window to become visible.
        // It cannot start, stop, approve or configure the bridge.
        const string showEventName=@"Local\FreeMCP.Desktop.Show";
        if (!first)
        {
            if(!signIn)
            {
                try { using var signal=EventWaitHandle.OpenExisting(showEventName); signal.Set(); }
                catch(WaitHandleCannotBeOpenedException) { }
                catch(UnauthorizedAccessException) { }
            }
            return 0;
        }
        using var showRequest=new EventWaitHandle(false,EventResetMode.AutoReset,showEventName);
        using var window = new DesktopWindow(args[0], Path.GetFullPath(args[1]),args.Length==4?args[2]:null,minutes,signIn,configure);
        using var activationTimer=new System.Windows.Forms.Timer {Interval=400};
        activationTimer.Tick+=(_,_)=>{if(showRequest.WaitOne(0))window.ShowFromTray();};
        activationTimer.Start();
        Application.Run(window);
        return window.UseBrowserFallback?42:0;
    }
}

internal static class WindowGeometry
{
    internal static Rectangle Fit(Rectangle work, int dpi, Rectangle previous, bool initial)
    {
        int Scale(int value) => (int)Math.Round(value * dpi / 96.0);
        int width = Math.Min(initial ? Scale(900) : Math.Max(1, previous.Width), work.Width);
        int height = Math.Min(initial ? Scale(720) : Math.Max(1, previous.Height), work.Height);
        int x = initial ? work.Left + (work.Width - width) / 2 : Math.Clamp(previous.Left, work.Left, work.Right - width);
        int y = initial ? work.Top + (work.Height - height) / 2 : Math.Clamp(previous.Top, work.Top, work.Bottom - height);
        return new Rectangle(x, y, width, height);
    }

    // Windows working areas are physical pixels; compare them in logical pixels.
    // Keep system DPI/text accessibility active and offer explicit full-size zoom.
    internal static double AutoZoom(Rectangle work,int dpi)
    {
        if(dpi<=0)return 1.0;
        double available=Math.Min(work.Width*96.0/dpi/900,work.Height*96.0/dpi/720);
        return Math.Clamp(Math.Floor((available+1e-9)*20)/20,0.85,1.0);
    }

    internal static void SelfTest()
    {
        if(AutoZoom(new Rectangle(0,0,1920,1040),96)!=1.0 ||
           AutoZoom(new Rectangle(0,0,1366,728),120)!=0.85 ||
           AutoZoom(new Rectangle(0,0,1920,1040),144)!=0.95 ||
           AutoZoom(new Rectangle(0,0,800,420),192)!=0.85)
            throw new InvalidOperationException("Automatic interface scale regression");
        foreach (int dpi in new[] {96, 120, 144, 168, 192})
        foreach (var work in new[] {new Rectangle(0,0,1920,1040),new Rectangle(-1366,0,1366,728),new Rectangle(20,30,800,420)})
        foreach (bool initial in new[] {true,false})
        {
            var result=Fit(work,dpi,new Rectangle(-3000,3000,5000,5000),initial);
            if (!work.Contains(result) || result.Width<1 || result.Height<1) throw new InvalidOperationException("Window escaped work area");
        }
        if (Fit(new Rectangle(0,0,1920,1040),96,Rectangle.Empty,true).Size != new Size(900,720))
            throw new InvalidOperationException("Default size changed");
    }
}

internal static class GlassNotice
{
    internal static bool Show(IWin32Window? owner, string title, string message, string accept="OK",
        bool confirm=false, bool danger=false, string? theme=null)
    {
        bool dark=theme=="dark";
        if (theme!="dark" && theme!="light")
        {
            try { dark=(int?)Microsoft.Win32.Registry.GetValue(
                @"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                "AppsUseLightTheme",1)==0; } catch { }
        }
        bool hc=SystemInformation.HighContrast;
        Color canvas=hc?SystemColors.Window:dark?Color.FromArgb(26,28,35):Color.FromArgb(244,248,252);
        Color surface=hc?SystemColors.Control:dark?Color.FromArgb(37,41,51):Color.FromArgb(229,237,248);
        Color ink=hc?SystemColors.WindowText:dark?Color.FromArgb(242,243,248):Color.FromArgb(32,51,78);
        Color muted=hc?SystemColors.WindowText:dark?Color.FromArgb(185,189,203):Color.FromArgb(80,98,126);
        Color accent=hc?SystemColors.Highlight:dark?Color.FromArgb(193,218,255):Color.FromArgb(49,91,198);
        Color edge=hc?SystemColors.WindowText:dark?Color.FromArgb(85,89,101):Color.FromArgb(187,203,220);
        Color warning=hc?SystemColors.WindowText:dark?Color.FromArgb(255,176,190):Color.FromArgb(155,38,60);
        using var dialog=new Form {
            Text="FreeMCP", Icon=AppBrand.Icon, BackColor=canvas, ForeColor=ink, Font=SystemFonts.MessageBoxFont,
            AutoScaleMode=AutoScaleMode.Dpi, FormBorderStyle=FormBorderStyle.SizableToolWindow,
            StartPosition=owner is null?FormStartPosition.CenterScreen:FormStartPosition.CenterParent,
            ShowInTaskbar=false, MinimizeBox=false, MaximizeBox=false
        };
        var layout=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=1,RowCount=4,Padding=new Padding(16)};
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        var eyebrow=new Label {Text=confirm?"FREE MCP · LOCAL CONFIRMATION":"FREE MCP · NOTICE",AutoSize=true,ForeColor=muted,Margin=new Padding(3,3,3,6)};
        using var headingFont=new Font(dialog.Font.FontFamily,dialog.Font.Size+4,FontStyle.Bold);
        var heading=new Label {Text=title,AutoSize=true,Font=headingFont,ForeColor=ink,Margin=new Padding(3,3,3,10)};
        var body=new TextBox {Text=message,Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical,
            BorderStyle=BorderStyle.None,WordWrap=true,Dock=DockStyle.Fill,BackColor=canvas,ForeColor=muted,TabStop=true,Margin=new Padding(3,0,3,12)};
        Button MakeButton(string text,DialogResult result,Color color,Color border) {
            var b=new Button {Text=text,DialogResult=result,AutoSize=true,MinimumSize=new Size(112,36),
                Padding=new Padding(10,4,10,4),FlatStyle=FlatStyle.Flat,BackColor=surface,ForeColor=color,
                UseVisualStyleBackColor=false,Margin=new Padding(4)};
            b.FlatAppearance.BorderColor=border;return b;
        }
        var buttons=new FlowLayoutPanel {Dock=DockStyle.Fill,AutoSize=true,AutoSizeMode=AutoSizeMode.GrowAndShrink,
            WrapContents=true,FlowDirection=FlowDirection.RightToLeft};
        var yes=MakeButton(accept,DialogResult.OK,danger?warning:ink,danger?warning:accent);
        var no=MakeButton("Cancel",DialogResult.Cancel,ink,edge);
        buttons.Controls.Add(yes);
        if (confirm) buttons.Controls.Add(no);
        dialog.CancelButton=confirm?no:yes;
        // Enter starts on the safe action; approving requires deliberately selecting the affirmative button.
        dialog.AcceptButton=confirm?no:yes;
        layout.Controls.Add(eyebrow,0,0);layout.Controls.Add(heading,0,1);
        layout.Controls.Add(body,0,2);layout.Controls.Add(buttons,0,3);dialog.Controls.Add(layout);
        layout.SizeChanged+=(_,_)=>heading.MaximumSize=new Size(Math.Max(80,layout.ClientSize.Width-layout.Padding.Horizontal-8),0);
        dialog.Load+=(_,_)=>{
            var work=owner is Control c?Screen.FromControl(c).WorkingArea:Screen.FromPoint(Cursor.Position).WorkingArea;
            int Scale(int n)=>(int)Math.Round(n*dialog.DeviceDpi/96.0);
            dialog.MinimumSize=new Size(Math.Min(Scale(300),work.Width),Math.Min(Scale(260),work.Height));
            dialog.Size=new Size(Math.Min(Scale(540),work.Width),Math.Min(Scale(360),work.Height));
        };
        dialog.Shown+=(_,_)=>{body.SelectionStart=0;body.SelectionLength=0;(confirm?no:yes).Focus();};
        return (owner is null?dialog.ShowDialog():dialog.ShowDialog(owner))==DialogResult.OK;
    }
}

internal sealed class DesktopWindow : Form
{
    private const string Dashboard = "http://127.0.0.1:8770/";
    private const string OfflinePage = "https://freemcp-offline.invalid/";
    private const string ControlWorld = "freemcp-desktop-controls";
    private string? sharedControlScript;
    private static readonly int[] ScaleChoices = [0,80,90,100,110,125,150];
    private int interfaceScale;
    private const string ScaleRegistryKey=@"Software\FreeMCP\Desktop";
    private NotifyIcon? tray;
    private ContextMenuStrip? trayMenu;
    private ToolStripMenuItem? trayStatus, trayStart, trayStop, trayHide, trayPreference;
    private bool keepRunningOnClose, hideWhenReady, quitRequested, backgroundSessionOnly;
    private readonly string? selfTestOutput;
    private string selfTestFailure="";
    private int selfTestActions;
    internal bool SelfTestPassed {get; private set;}
    private int controlContext, navigationEpoch;
    private bool syncingControls, syncRequested;
    private string launchPhase="initializing", ngrokError="";
    private TableLayoutPanel? hostLayout;
    private FlowLayoutPanel? nativeControls;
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
    private readonly Button configureNgrok = new() { Text = "Configure ngrok", AutoSize = true };
    private string? offlineDocument;
    private bool showingDashboard;
    private bool offlineNavigated;
    private readonly Button stop = new() { Text = "Stop", AutoSize = true, Enabled = false };
    private readonly Button refresh = new() { Text = "Refresh", AutoSize = true, Enabled = false };
    private readonly Button updates = new() { Text = "Check for Updates", AutoSize = true };
    private readonly Button installUpdate = new() { Text = "Update & Restart", AutoSize = true, Enabled = false };
    private readonly CheckBox startup = new() { Text = "Start at sign-in", AutoSize = true, Enabled = false };
    private readonly Label updateStatus = new() { Text = "Updates: not checked", AutoSize = true };
    private readonly Label storageStatus = new() { Text = "Checking private storage…", AutoSize = true };
    private readonly Button setupStorage = new() { Text = "Recheck private storage", AutoSize = true, Enabled = false };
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
    private bool ready, busy, polling, closing, allowClose, navigating, stopSent, checkingUpdates, updateConfirming;
    private string? expectedResource;
    private DateTime startedAt;

    public DesktopWindow(string python, string root,string? initialOrigin=null,int? initialMinutes=60,bool signIn=false,bool configure=false,string? selfTestOutput=null)
    {
        this.selfTestOutput=selfTestOutput;
        if(selfTestOutput is null)
        {
            try { using var key=Microsoft.Win32.Registry.CurrentUser.OpenSubKey(ScaleRegistryKey);
                if(key?.GetValue("InterfaceScale") is int value && ScaleChoices.Contains(value))interfaceScale=value;
                keepRunningOnClose=key?.GetValue("KeepRunningOnClose") is int background && background==1;
            } catch { /* Use Auto if preferences cannot be read. */ }
        }
        this.python = python; this.root = root; initialDuration=initialMinutes;
        hideWhenReady=signIn && keepRunningOnClose;
        Text = "Free Device to MCP";
        Icon=AppBrand.Icon;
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
        controls.Controls.AddRange([start, stop, configureNgrok, refresh, updates, installUpdate, startup, duration, updateStatus, storageStatus, setupStorage]);
        SetupDialog.ApplyPalette(this, layout, controls, origin, duration, status, offline);
        layout.SizeChanged += (_, _) => status.MaximumSize=new Size(Math.Max(100,layout.ClientSize.Width-24),0);
        var surface = new Panel { Dock = DockStyle.Fill };
        surface.Controls.Add(view);
        surface.Controls.Add(offline);
        layout.Controls.Add(origin, 0, 0);
        layout.Controls.Add(controls, 0, 1);
        layout.Controls.Add(status, 0, 2);
        layout.Controls.Add(surface, 0, 3);
        Controls.Add(layout);
        hostLayout=layout;nativeControls=controls;
        SetupDialog.ApplyPalette(this);
        start.Enabled = false;
        Shown += async (_, _) => { ClampToWorkArea(true); await InitializeBrowserAsync();
            if(selfTestOutput is not null){await RunSharedUiSelfTestAsync();return;}
            if (ready) await ConfigureIfNeededAsync(configure, signIn);
            if (!string.IsNullOrWhiteSpace(initialOrigin)) origin.Text=initialOrigin;
            if (ready && (signIn || !string.IsNullOrWhiteSpace(initialOrigin)) && !string.IsNullOrWhiteSpace(origin.Text)) await StartAsync();
            await RefreshStartupAsync(); await RefreshStorageAsync(); await CheckUpdatesAsync(); };
        DpiChanged += (_, _) => BeginInvoke(new Action(() => {ClampToWorkArea(false);ApplyInterfaceScale();}));
        ResizeEnd += (_, _) => ApplyInterfaceScale();
        start.Click += async (_, _) => await StartAsync();
        configureNgrok.Click += async (_, _) => await ConfigureIfNeededAsync(true, false);
        stop.Click += async (_, _) => await StopAsync();
        refresh.Click += async (_, _) => { await PollAsync(); if (view.Visible) view.Reload(); };
        updates.Click += async (_, _) => { updateRequested=true; await CheckUpdatesAsync(); };
        installUpdate.Click += async (_, _) => await ApplyUpdateAsync();
        startup.Click += async (_, _) => await ToggleStartupAsync();
        setupStorage.Click += async (_, _) => await SetupStorageAsync();
        poll.Tick += async (_, _) => { await PollAsync(); bool online=child is not null && !child.HasExited;
            if (previousOnline!=online) { previousOnline=online; updateRequested=true; }
            if (updateRequested || DateTime.UtcNow-lastUpdateCheck>=TimeSpan.FromDays(7)) await CheckUpdatesAsync(); };
        InitializeTray();
        FormClosing += OnClosing;
        FormClosed += (_,_)=>DisposeTray();
    }

    private void InitializeTray()
    {
        try
        {
            trayMenu=new ContextMenuStrip();
            trayStatus=new ToolStripMenuItem("Bridge: Stopped"){Enabled=false};
            var open=new ToolStripMenuItem("Open FreeMCP",null,(_,_)=>ShowFromTray());
            trayHide=new ToolStripMenuItem("Hide window (keep bridge running)",null,(_,_)=>HideToTray());
            trayStart=new ToolStripMenuItem("Start bridge",null,async (_,_)=>await StartAsync());
            trayStop=new ToolStripMenuItem("Stop bridge",null,async (_,_)=>await StopAsync());
            trayPreference=new ToolStripMenuItem("Keep running when window closes"){Checked=keepRunningOnClose};
            trayPreference.Click+=(_,_)=>{if(CanChangeBackground)SetBackgroundPreference(!keepRunningOnClose);};
            var quit=new ToolStripMenuItem("Quit FreeMCP (stop bridge)",null,(_,_)=>RequestQuit());
            trayMenu.Items.AddRange([trayStatus,open,trayHide,new ToolStripSeparator(),trayStart,trayStop,trayPreference,new ToolStripSeparator(),quit]);
            tray=new NotifyIcon{Icon=AppBrand.Icon??SystemIcons.Application,Text="FreeMCP · Stopped",ContextMenuStrip=trayMenu,Visible=true};
            tray.DoubleClick+=(_,_)=>ShowFromTray();
            UpdateTray();
        }
        catch
        {
            // If a tray is unavailable, preserve the ordinary visible desktop and Quit behavior.
            DisposeTray();
        }
    }

    private void DisposeTray()
    {
        if(tray is not null){tray.Visible=false;tray.Dispose();tray=null;}
        trayMenu?.Dispose();trayMenu=null;
    }

    private bool BackgroundAvailable=>tray?.Visible==true && !UseBrowserFallback;
    private bool CanChangeBackground=>BackgroundAvailable && !closing && !busy && !updating && !updateConfirming && !startupBusy && !storageBusy;

    private bool TrySetBackgroundPreference(string? action)
    {
        if(action is not ("background-enable" or "background-disable"))return false;
        if(CanChangeBackground)SetBackgroundPreference(action=="background-enable");
        return true;
    }

    private void SetBackgroundPreference(bool enabled)
    {
        keepRunningOnClose=enabled;
        if(!enabled)hideWhenReady=false;
        backgroundSessionOnly=false;
        if(selfTestOutput is null)
        {
            try
            {
                using var key=Microsoft.Win32.Registry.CurrentUser.CreateSubKey(ScaleRegistryKey);
                key.SetValue("KeepRunningOnClose",enabled?1:0,Microsoft.Win32.RegistryValueKind.DWord);
            }
            catch { backgroundSessionOnly=true; /* Retain the explicit choice for this session only. */ }
        }
        UpdateTray();
        _=SyncSharedControlsAsync();
    }

    private bool HideToTray()
    {
        if(tray?.Visible!=true || closing || IsDisposed)return false;
        hideWhenReady=false;
        ShowInTaskbar=false;
        Hide();
        UpdateTray();
        return true;
    }

    internal void ShowFromTray()
    {
        if(closing || IsDisposed)return;
        hideWhenReady=false;
        ShowInTaskbar=true;
        Show();
        if(WindowState==FormWindowState.Minimized)WindowState=FormWindowState.Normal;
        Activate();
        UpdateTray();
    }

    private void RequestQuit()
    {
        quitRequested=true;
        Close();
    }

    private void UpdateTray()
    {
        if(tray is null)return;
        string state=child is null?"Stopped":showingDashboard?"Running":"Starting / unavailable";
        tray.Text="FreeMCP · "+state;
        trayStatus!.Text="Bridge: "+state;
        trayStart!.Enabled=start.Enabled && !string.IsNullOrWhiteSpace(origin.Text);
        trayStop!.Enabled=stop.Enabled;
        trayHide!.Enabled=Visible && !busy && !closing && !updating && !updateConfirming;
        trayPreference!.Checked=keepRunningOnClose;
        trayPreference.Enabled=CanChangeBackground;
    }

    internal static bool ShouldHideOnClose(CloseReason reason,bool preference,bool explicitQuit,bool trayAvailable,bool fallback)
        =>reason==CloseReason.UserClosing && preference && !explicitQuit && trayAvailable && !fallback;

    internal static void BackgroundPolicySelfTest()
    {
        if(ShouldHideOnClose(CloseReason.UserClosing,false,false,true,false) ||
           !ShouldHideOnClose(CloseReason.UserClosing,true,false,true,false) ||
           ShouldHideOnClose(CloseReason.UserClosing,true,true,true,false) ||
           ShouldHideOnClose(CloseReason.UserClosing,true,false,false,false) ||
           ShouldHideOnClose(CloseReason.UserClosing,true,false,true,true) ||
           ShouldHideOnClose(CloseReason.WindowsShutDown,true,false,true,false) ||
           ShouldHideOnClose(CloseReason.ApplicationExitCall,true,false,true,false))
            throw new InvalidOperationException("Background close policy regression");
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
            if(selfTestOutput is not null)data=Path.Combine(Path.GetTempPath(),"freemcp-ui-fixture-"+Guid.NewGuid().ToString("N"));
            var environment = await CoreWebView2Environment.CreateAsync(userDataFolder: data);
            await view.EnsureCoreWebView2Async(environment);
            var core = view.CoreWebView2;
            offlineDocument = await SetupDialog.HelperAsync(python,root,"--offline-html");
            sharedControlScript = await SetupDialog.HelperAsync(python,root,"--control-js");
            if (string.IsNullOrWhiteSpace(offlineDocument) || string.IsNullOrWhiteSpace(sharedControlScript)) throw new InvalidOperationException("Shared interface unavailable.");
            core.AddWebResourceRequestedFilter(OfflinePage,CoreWebView2WebResourceContext.Document);
            core.WebResourceRequested += (_, e) => {
                if(e.Request.Uri==OfflinePage && e.Request.Method=="GET")
                    e.Response=environment.CreateWebResourceResponse(new MemoryStream(System.Text.Encoding.UTF8.GetBytes(offlineDocument)),200,"OK","Content-Type: text/html; charset=utf-8\r\nCache-Control: no-store");
            };
            await core.CallDevToolsProtocolMethodAsync("Runtime.enable","{}");
            await core.CallDevToolsProtocolMethodAsync("Runtime.addBinding",JsonSerializer.Serialize(new {name="freemcpNativeAction",executionContextName=ControlWorld}));
            core.GetDevToolsProtocolEventReceiver("Runtime.bindingCalled").DevToolsProtocolEventReceived += async (_,e) => await HandleSharedActionAsync(e.ParameterObjectAsJson);
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            // Dashboard approvals are in-page glass dialogs; unexpected script dialogs fail closed.
            core.Settings.AreDefaultScriptDialogsEnabled = false;
            core.ScriptDialogOpening += (_, e) => { /* No Accept(): reject unexpected script dialogs. */ };
            core.Settings.IsZoomControlEnabled = true;
            // Explicit host default, separate from the monitor rasterization scale.
            ApplyInterfaceScale();
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.NavigationStarting += (_, e) =>
            {
                if (e.Uri != Dashboard && e.Uri != OfflinePage && e.Uri != "about:blank" &&
                    !(showingDashboard && System.Text.RegularExpressions.Regex.IsMatch(e.Uri,@"^http://127\.0\.0\.1:8770/theme-preview\?theme=[a-z0-9-]{1,40}$")))
                {
                    e.Cancel = true;
                    if (e.IsUserInitiated && ExternalLinks.Contains(e.Uri)) OpenExternal(e.Uri);
                }
                else { controlContext=0; navigationEpoch++; }
            };
            core.NewWindowRequested += (_, e) =>
            {
                e.Handled = true;
                if (e.IsUserInitiated && ExternalLinks.Contains(e.Uri)) OpenExternal(e.Uri);
            };
            core.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
            core.NavigationCompleted += async (_, e) =>
            {
                navigating = false;
                if (!e.IsSuccess) { offlineNavigated=false; ShowNativeFallback("Shared interface could not load. Use the local controls to retry."); return; }
                if(core.Source==Dashboard || core.Source==OfflinePage) {
                    try { await AttachSharedControlsAsync(); }
                    catch(Exception ex) { if(selfTestOutput is not null)selfTestFailure=ex.Message; ShowNativeFallback("Shared controls could not initialize. Use the local controls to retry."); }
                }
            };
            core.ProcessFailed += (_, _) => { ready = false; ShowNativeFallback("WebView2 failed. Stop and reopen the desktop."); UpdateButtons(); };
            ready = true;
            ShowOffline("Stopped · Configure ngrok, then select Start.");
            if(selfTestOutput is null)poll.Start();
            UpdateButtons();
        }
        catch(Exception ex)
        {
            if (IsDisposed || closing) return;
            ShowNativeFallback("Could not initialize Microsoft Edge WebView2.");
            if(selfTestOutput is not null){selfTestFailure=ex.Message;return;}
            if (GlassNotice.Show(this,"Browser mode","WebView2 initialization failed before the bridge started. Switch to browser mode?","Use browser",confirm:true))
            { UseBrowserFallback=true; BeginInvoke(new Action(Close)); }
        }
    }

    private void SetNativeControlsVisible(bool visible)
    {
        if(hostLayout is null || nativeControls is null)return;
        origin.Visible=visible;nativeControls.Visible=visible;status.Visible=visible;
        for(int i=0;i<3;i++){
            hostLayout.RowStyles[i].SizeType=visible?SizeType.AutoSize:SizeType.Absolute;
            hostLayout.RowStyles[i].Height=0;
        }
        hostLayout.Padding=visible?new Padding(8):Padding.Empty;
    }

    private void ShowNativeFallback(string message)
    {
        controlContext=0;status.Text=offline.Text=message;
        SetNativeControlsVisible(true);view.Visible=false;offline.Visible=true;
    }

    private bool SharedSourceAllowed() => ready && view.CoreWebView2 is not null &&
        (view.CoreWebView2.Source==OfflinePage || (showingDashboard && view.CoreWebView2.Source==Dashboard));

    private async Task<JsonElement> CdpAsync(string method,object parameters)
    {
        using var result=JsonDocument.Parse(await view.CoreWebView2.CallDevToolsProtocolMethodAsync(method,JsonSerializer.Serialize(parameters)));
        return result.RootElement.Clone();
    }

    private async Task<JsonElement> EvaluateSharedAsync(string script,int context)
    {
        var result=await CdpAsync("Runtime.evaluate",new {expression=script,contextId=context,returnByValue=true});
        if(result.TryGetProperty("exceptionDetails",out _))throw new InvalidOperationException("Shared control script failed.");
        return result;
    }

    private async Task AttachSharedControlsAsync()
    {
        if (!SharedSourceAllowed() || sharedControlScript is null)return;
        int epoch=navigationEpoch;
        var tree=await CdpAsync("Page.getFrameTree",new {});
        string frame=tree.GetProperty("frameTree").GetProperty("frame").GetProperty("id").GetString()!;
        var world=await CdpAsync("Page.createIsolatedWorld",new {frameId=frame,worldName=ControlWorld});
        int context=world.GetProperty("executionContextId").GetInt32();
        if(epoch!=navigationEpoch || !SharedSourceAllowed())return;
        await EvaluateSharedAsync(sharedControlScript,context);
        var check=await EvaluateSharedAsync("Boolean(document.getElementById('desktop-service-controls') && typeof freemcpDesktopState==='function')",context);
        if(!check.GetProperty("result").GetProperty("value").GetBoolean())throw new InvalidOperationException("Shared control mount failed.");
        if(epoch!=navigationEpoch || !SharedSourceAllowed())return;
        controlContext=context;SetNativeControlsVisible(false);
        ApplyInterfaceScale();
        offline.Visible=false;view.Visible=true;view.BringToFront();
        await SyncSharedControlsAsync();
    }

    private void ApplyInterfaceScale()
    {
        if(view.CoreWebView2 is null || IsDisposed || closing)return;
        double zoom=interfaceScale==0
            ? (SystemInformation.HighContrast?1.0:WindowGeometry.AutoZoom(Screen.FromControl(this).WorkingArea,DeviceDpi))
            : interfaceScale/100.0;
        if(Math.Abs(view.ZoomFactor-zoom)>.001)view.ZoomFactor=zoom;
    }

    private bool TrySetInterfaceScale(string? action)
    {
        const string prefix="ui-scale:";
        if(action is null || !action.StartsWith(prefix,StringComparison.Ordinal) ||
           !int.TryParse(action[prefix.Length..],out int value) ||
           !ScaleChoices.Contains(value) || action!=prefix+value.ToString(System.Globalization.CultureInfo.InvariantCulture))return false;
        interfaceScale=value;ApplyInterfaceScale();
        if(selfTestOutput is null)
        {
            try { using var key=Microsoft.Win32.Registry.CurrentUser.CreateSubKey(ScaleRegistryKey); key.SetValue("InterfaceScale",value,Microsoft.Win32.RegistryValueKind.DWord); }
            catch { /* The selected scale remains effective for this session. */ }
        }
        return true;
    }

    private async Task HandleSharedActionAsync(string json)
    {
        try
        {
            using var doc=JsonDocument.Parse(json);
            var e=doc.RootElement;
            if(controlContext==0 || !SharedSourceAllowed() ||
                e.GetProperty("executionContextId").GetInt32()!=controlContext ||
                e.GetProperty("name").GetString()!="freemcpNativeAction")return;
            string? action=e.GetProperty("payload").GetString();
            if(TrySetInterfaceScale(action)){await SyncSharedControlsAsync();return;}
            if(TrySetBackgroundPreference(action)){await SyncSharedControlsAsync();return;}
            if(selfTestOutput is not null){if(action=="start")selfTestActions++;return;}
            switch(action)
            {
                case "start": if(start.Enabled)await StartAsync();break;
                case "stop": if(stop.Enabled)await StopAsync();break;
                case "refresh": if(!busy){await PollAsync();if(view.Visible)view.Reload();}break;
                case "configure-ngrok": if(configureNgrok.Enabled)await ConfigureIfNeededAsync(true,false);break;
                case "enable-startup": case "disable-startup":
                    if(startup.Enabled){startup.Checked=action=="enable-startup";await ToggleStartupAsync();}break;
                case "check-updates": if(updates.Enabled){updateRequested=true;await CheckUpdatesAsync();}break;
                case "setup-storage": if(setupStorage.Enabled)await SetupStorageAsync();break;
                default:
                    if(updateCurrent is not null && updateTarget is not null &&
                        action=="apply-update:"+updateCurrent+":"+updateTarget && installUpdate.Enabled)await ApplyUpdateAsync();
                    break;
            }
        }
        catch { /* Reject malformed or stale isolated-world messages. Never execute arbitrary commands. */ }
    }

    private async Task SyncSharedControlsAsync()
    {
        if(syncingControls){syncRequested=true;return;}
        syncingControls=true;
        try
        {
            do{
                syncRequested=false;
                int context=controlContext;
                if(context==0 || !SharedSourceAllowed())return;
                bool online=child is not null && !child.HasExited && showingDashboard;
                var args=JsonSerializer.Serialize(new object?[]{online,busy||closing||updating,status.Text,!string.IsNullOrEmpty(ngrokError)||status.Text.StartsWith("Launch failed"),startupKnown?(bool?)startupEnabled:null});
                var update=JsonSerializer.Serialize(new {message=updateStatus.Text,status=checkingUpdates?"checking":updateTarget is null?"idle":"available",current=updateCurrent,target=updateTarget,last_checked=lastUpdateCheck==DateTime.MinValue?null:lastUpdateCheck.ToLocalTime().ToString("g")});
                await EvaluateSharedAsync("freemcpDesktopState(..."+args+");freemcpDesktopUpdateState("+update+","+(checkingUpdates||updating?"true":"false")+");freemcpWindowsState("+JsonSerializer.Serialize(new {canStart=start.Enabled,canStop=stop.Enabled,canConfigure=configureNgrok.Enabled,canStorage=setupStorage.Enabled,storage=storageStatus.Text,scale=interfaceScale,keepBackground=keepRunningOnClose,backgroundAvailable=BackgroundAvailable,canBackground=CanChangeBackground,backgroundSessionOnly})+");",context);
            }while(syncRequested);
        }
        catch { /* Navigation may invalidate a context. The next document gets a fresh isolated world. */ }
        finally {syncingControls=false;}
    }

    private async Task RunSharedUiSelfTestAsync()
    {
        try
        {
            if(!ready)throw new InvalidOperationException("WebView2 initialization failed: "+selfTestFailure);
            var deadline=DateTime.UtcNow.AddSeconds(25);
            while(controlContext==0 && selfTestFailure.Length==0 && DateTime.UtcNow<deadline)await Task.Delay(100);
            if(controlContext==0 || !view.Visible || nativeControls?.Visible!=false || origin.Visible)
                throw new InvalidOperationException("Shared offline UI did not mount: "+selfTestFailure);
            string mainWorld=await view.CoreWebView2.ExecuteScriptAsync("typeof globalThis.freemcpNativeAction");
            if(JsonSerializer.Deserialize<string>(mainWorld)!="undefined")throw new InvalidOperationException("Native binding leaked into page script world.");
            var rect=await EvaluateSharedAsync("(()=>{const b=document.querySelector('.desktop-start');const r=b.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,w:r.width,h:r.height,enabled:!b.disabled,settings:!!document.getElementById('session-editor'),configure:[...document.querySelectorAll('#desktop-service-controls button')].some(x=>x.textContent==='Configure ngrok')};})()",controlContext);
            var v=rect.GetProperty("result").GetProperty("value");
            if(v.GetProperty("w").GetDouble()<=0 || v.GetProperty("h").GetDouble()<=0 || !v.GetProperty("enabled").GetBoolean() ||
                !v.GetProperty("settings").GetBoolean() || !v.GetProperty("configure").GetBoolean())
                throw new InvalidOperationException("Shared controls are missing or disabled.");
            await view.CoreWebView2.ExecuteScriptAsync("document.querySelector('.desktop-start').click()");
            await Task.Delay(150);
            if(selfTestActions!=0)throw new InvalidOperationException("Untrusted DOM click triggered native action.");
            double x=v.GetProperty("x").GetDouble(),y=v.GetProperty("y").GetDouble();
            await CdpAsync("Input.dispatchMouseEvent",new {type="mousePressed",x,y,button="left",clickCount=1});
            await CdpAsync("Input.dispatchMouseEvent",new {type="mouseReleased",x,y,button="left",clickCount=1});
            for(int i=0;i<20&&selfTestActions==0;i++)await Task.Delay(100);
            if(selfTestActions!=1)throw new InvalidOperationException("Trusted Start click did not reach isolated adapter.");
            // Exercise actual WebView2 zoom, not CSS scaling or OS DPI changes.
            if(!TrySetInterfaceScale("ui-scale:100") || Math.Abs(view.ZoomFactor-1.0)>.001)
                throw new InvalidOperationException("Full-size zoom failed.");
            double fullWidth=0;
            for(int i=0;i<10;i++){await Task.Delay(75);fullWidth=(await EvaluateSharedAsync("innerWidth",controlContext)).GetProperty("result").GetProperty("value").GetDouble();}
            if(!TrySetInterfaceScale("ui-scale:80") || Math.Abs(view.ZoomFactor-.8)>.001 || TrySetInterfaceScale("ui-scale:999"))
                throw new InvalidOperationException("Compact zoom validation failed.");
            double compactWidth=0;
            for(int i=0;i<15;i++){
                await Task.Delay(75);
                compactWidth=(await EvaluateSharedAsync("innerWidth",controlContext)).GetProperty("result").GetProperty("value").GetDouble();
                if(compactWidth>fullWidth*1.15)break;
            }
            if(fullWidth<=0 || compactWidth<=fullWidth*1.15)throw new InvalidOperationException("WebView2 viewport did not respond to compact zoom.");
            if(!TrySetInterfaceScale("ui-scale:0"))throw new InvalidOperationException("Auto zoom restore failed.");
            await SyncSharedControlsAsync();
            var scaleControls=await EvaluateSharedAsync("document.querySelectorAll('#desktop-interface-scale button').length",controlContext);
            if(scaleControls.GetProperty("result").GetProperty("value").GetInt32()!=7)
                throw new InvalidOperationException("Interface scale settings are missing.");
            // Open the existing settings dialog and test the isolated adapter's preference.
            await EvaluateSharedAsync("document.getElementById('session-editor').showModal();document.getElementById('desktop-background').scrollIntoView({block:'center'});",controlContext);
            var bg=await EvaluateSharedAsync("(()=>{const b=document.getElementById('desktop-background');const r=b.getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2,enabled:!b.disabled,checked:b.checked};})()",controlContext);
            var bgValue=bg.GetProperty("result").GetProperty("value");
            if(!bgValue.GetProperty("enabled").GetBoolean() || bgValue.GetProperty("checked").GetBoolean() || keepRunningOnClose)
                throw new InvalidOperationException("Background setting missing or default enabled.");
            await view.CoreWebView2.ExecuteScriptAsync("document.getElementById('desktop-background').click()");
            await Task.Delay(150);
            if(keepRunningOnClose)throw new InvalidOperationException("Untrusted background click changed native preference.");
            await SyncSharedControlsAsync();
            double bx=bgValue.GetProperty("x").GetDouble(),by=bgValue.GetProperty("y").GetDouble();
            await CdpAsync("Input.dispatchMouseEvent",new {type="mousePressed",x=bx,y=by,button="left",clickCount=1});
            await CdpAsync("Input.dispatchMouseEvent",new {type="mouseReleased",x=bx,y=by,button="left",clickCount=1});
            for(int i=0;i<20&&!keepRunningOnClose;i++)await Task.Delay(100);
            if(!keepRunningOnClose || trayPreference?.Checked!=true)throw new InvalidOperationException("Trusted background click did not update tray preference.");
            if(!TrySetBackgroundPreference("background-disable") || keepRunningOnClose || trayPreference?.Checked!=false || TrySetBackgroundPreference("background-other"))
                throw new InvalidOperationException("Background preference validation failed.");
            await SyncSharedControlsAsync();
            await EvaluateSharedAsync("document.getElementById('session-editor').close();",controlContext);
            using(var output=File.Create(selfTestOutput!))
                await view.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,output);
            // Exercise actual hide/show on the same WinForms host; no live bridge,
            // registry writes, provider action or OS sign-in change in the fixture.
            if(tray?.Visible!=true || !HideToTray() || Visible || ShowInTaskbar)
                throw new InvalidOperationException("Background tray hide failed.");
            ShowFromTray();
            if(!Visible || !ShowInTaskbar)throw new InvalidOperationException("Background tray restore failed.");
            SelfTestPassed=true;
        }
        catch(Exception ex)
        {
            // Fixture-only diagnostic; no user data or real account exists in this test.
            File.WriteAllText(selfTestOutput!+".failure.txt",ex.Message);
        }
        finally { allowClose=true;Close(); }
    }

    private static void OpenExternal(string url)
    {
        // Only the exact three documented provider links; no arbitrary URLs or native bridge.
        try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
        catch { GlassNotice.Show(null,"Provider link unavailable","Could not open the provider link in your browser."); }
    }

    private async Task ConfigureIfNeededAsync(bool force, bool signIn)
    {
        if (busy || closing || child is not null) return;
        busy=true; UpdateButtons();
        try
        {
            var config=await SetupDialog.ReadStateAsync(python,root);
            if (force || (!signIn && !config.Ready))
            {
                using var dialog=new SetupDialog(python,root,config);
                if (dialog.ShowDialog(this)==DialogResult.OK)
                    config=await SetupDialog.ReadStateAsync(python,root);
            }
            if (config.Ready) origin.Text=config.Origin;
            else ShowOffline("Configure ngrok before starting. Existing connections are unchanged.");
        }
        catch { ShowOffline("Could not read local setup. Open Configure ngrok or retry the installer."); }
        finally { busy=false; UpdateButtons(); }
    }

    private async Task StartAsync()
    {
        if (!ready || busy || closing || child is not null) return;
        busy = true; UpdateButtons();
        try
        {
            int blockedPort = !LocalPorts.CanBind(8769) ? 8769 : !LocalPorts.CanBind(8770) ? 8770 : 0;
            if (blockedPort != 0)
            {
                ShowOffline($"Local port {blockedPort} is occupied or reserved. Close the application using it and retry. FreeMCP will not stop another service.");
                return;
            }
            string supplied = origin.Text.Trim();
            if (supplied.Length == 0) { ShowOffline("Configure ngrok first, then select Start."); return; }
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
            info.ArgumentList.Add("-X");info.ArgumentList.Add("utf8");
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
            launchPhase="initializing";ngrokError="";
            // Read only fixed diagnostic markers and public error identifiers, never raw output.
            child.OutputDataReceived += (_, e) => ObserveLauncherLine(e.Data);
            child.ErrorDataReceived += (_, e) => ObserveLauncherLine(e.Data);
            child.BeginOutputReadLine(); child.BeginErrorReadLine();
            startedAt = DateTime.UtcNow;
            ShowOffline("Starting local bridge and verifying the tunnel…");
        }
        catch { ShowOffline("Could not launch FreeMCP. Check Python and ngrok with the portable troubleshooting guide."); }
        finally { busy = false; UpdateButtons(); }
    }

    private void ObserveLauncherLine(string? line)
    {
        if(line is null)return;
        const string prefix="FREEMCP_STARTUP:";
        if(line.StartsWith(prefix,StringComparison.Ordinal)){
            string phase=line[prefix.Length..];
            if(new[]{"configuration","existing-agent","ngrok-executable","ngrok-outdated","ngrok-start","ngrok-forwarding","bridge-start","bridge-exited","tunnel-exited","unexpected"}.Contains(phase) && !(phase=="bridge-exited" && launchPhase is "private-storage" or "runtime"))launchPhase=phase;
        }
        var match=System.Text.RegularExpressions.Regex.Match(line,@"\bERR_NGROK_[0-9]{1,8}\b");
        if(match.Success)ngrokError=match.Value;
        if(line=="Cannot load private OAuth registration store; resolve local storage error before starting." || line=="Cannot load private OAuth session store; resolve local storage error before starting.")launchPhase="private-storage";
        if(line.Contains("ModuleNotFoundError:",StringComparison.Ordinal))launchPhase="runtime";
    }

    private string LauncherFailure()
    {
        string detail=(launchPhase == "ngrok-outdated" || ngrokError == "ERR_NGROK_121")
            ?"Your ngrok agent is too old. Run 'ngrok update' or rerun FreeMCP Setup, then retry."
            :launchPhase switch {
            "configuration"=>"Check the saved ngrok domain and session settings.",
            "existing-agent"=>"Another ngrok agent is running with a different tunnel or cannot be inspected. Close it or configure the matching domain.",
            "ngrok-executable"=>"No working ngrok executable was found. Run FreeMCP Setup to repair it.",
            "ngrok-start"=>"ngrok could not start. Check account authentication and assigned domain.",
            "ngrok-forwarding"=>"ngrok did not confirm forwarding to this device. Check its account, network and local inspection port 4040.",
            "bridge-start" or "bridge-exited"=>"The local Python bridge failed. Check the installed runtime and local ports 8769/8770.",
            "tunnel-exited"=>"The ngrok tunnel stopped unexpectedly.",
            "private-storage"=>"Saved private account storage could not be opened. Use Settings to recheck private storage; do not delete saved accounts.",
            "runtime"=>"A required Python module could not be loaded. Repair FreeMCP using Setup.",
            _=>"The local launcher could not initialize. Run Setup to repair the installed Python runtime."
        };
        return "Launch failed: "+detail+(ngrokError.Length>0?" ("+ngrokError+")":"");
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
                owned.WaitForExit(); // finish draining fixed diagnostic markers
                owned.Dispose(); child = null;
                offlineNavigated = false;
                ShowOffline(exit == 0 ? "Stopped" : LauncherFailure());
                return;
            }
            bool healthy = ready && await DashboardHealthyAsync();
            if (closing || busy || child != owned || owned.HasExited) return;
            if (healthy)
            {
                status.Text = "Running · local dashboard";
                // Sign-in stays visible until the owned bridge is healthy.
                // A setup failure is never hidden behind a tray-only window.
                if(hideWhenReady)HideToTray();
                if (!showingDashboard && !navigating)
                {
                    showingDashboard = true; offlineNavigated = false;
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
        showingDashboard = false;
        offline.Text = message;
        if (ready && offlineDocument is not null && view.CoreWebView2 is not null)
        {
            offline.Visible = false; view.Visible = true; view.BringToFront();
            if (!offlineNavigated) { offlineNavigated = true; navigating=true; view.CoreWebView2.Navigate(OfflinePage); }
            _=SyncSharedControlsAsync();
        }
        else ShowNativeFallback(message);
    }

    private void UpdateButtons()
    {
        start.Enabled = ready && !busy && !closing && !updating && !storageBusy && child is null;
        stop.Enabled = !busy && !closing && !updating && child is not null;
        refresh.Enabled = ready && !busy && !closing && !updating && child is not null;
        origin.Enabled = !busy && !closing && !updating && child is null;
        configureNgrok.Enabled = ready && !busy && !closing && !updating && child is null;
        duration.Enabled = origin.Enabled;
        updates.Enabled = !checkingUpdates && !closing && !updating && !updateConfirming;
        installUpdate.Enabled = updates.Enabled && !busy && !storageBusy && updateCurrent is not null && updateTarget is not null;
        startup.Enabled = startupKnown && !startupBusy && !closing && !updating && !storageBusy;
        setupStorage.Enabled=storageKnown && !storageAvailable && !storageBusy && !busy && !updating && !closing && child is null;
        setupStorage.Visible=!storageAvailable;
        UpdateTray();
        _=SyncSharedControlsAsync();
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
            offlineNavigated=false;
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
            storageStatus.Text=storageAvailable?"Private account storage ready":"Native private storage unavailable. Check Windows account and local NTFS storage.";
        } catch { storageKnown=false; storageStatus.Text="Private storage status unavailable"; }
        finally { UpdateButtons(); }
    }

    private async Task SetupStorageAsync()
    {
        if (storageBusy || child is not null || busy || updating || closing) return;
        storageBusy=true;UpdateButtons();storageStatus.Text="Checking native private storage…";
        try { await LifecycleAsync("install-storage"); }
        catch (Exception ex) { GlassNotice.Show(this,"Private storage",ex.Message); }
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
        } catch (Exception ex) { GlassNotice.Show(this,"Startup preference",ex.Message); }
        finally { startup.Checked=startupEnabled; startupBusy=false; UpdateButtons(); }
    }

    private async Task CheckUpdatesAsync()
    {
        if (checkingUpdates || updating || busy || closing || updateConfirming) return;
        checkingUpdates=true; updateRequested=false; lastUpdateCheck=DateTime.UtcNow;
        updateCurrent=updateTarget=null;
        if (File.Exists(Path.Combine(root,"package-managed.txt")))
        {
            // Installer-managed payload is intentionally not a Git checkout.
            // Do not present a misleading source update button.
            updateStatus.Text="Installer-managed · install a newer verified package to update";
            checkingUpdates=false; UpdateButtons(); return;
        }
        updateStatus.Text="Checking updates…"; UpdateButtons();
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
        if (updating || checkingUpdates || busy || closing || storageBusy || updateConfirming || updateCurrent is null || updateTarget is null) return;
        string current=updateCurrent,target=updateTarget;
        updateConfirming=true; UpdateButtons();
        bool approved=false;
        try
        {
            string? theme=null;
            if (showingDashboard && ready && view.CoreWebView2 is not null)
            {
                try { theme=JsonSerializer.Deserialize<string>(await view.CoreWebView2.ExecuteScriptAsync("document.documentElement.dataset.theme || ''")); }
                catch { /* System palette remains available even when the bridge is offline. */ }
            }
            if (updating || checkingUpdates || busy || closing || storageBusy || current!=updateCurrent || target!=updateTarget) return;
            approved=GlassNotice.Show(this,"Update and restart FreeMCP?",
                "Install the verified official main revision "+target[..7]+".\n\nRunning or pending commands must finish first. Remembered OAuth connections can resume if their credentials remain valid. Temporary device grants reset. Full Access resets unless explicitly saved for the same remembered connections. Your ngrok settings are preserved.",
                "Update & restart",confirm:true,theme:theme);
        }
        finally { updateConfirming=false; if (!IsDisposed) UpdateButtons(); }
        if (!approved || IsDisposed || updating || checkingUpdates || busy || closing || storageBusy || current!=updateCurrent || target!=updateTarget) return;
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
        // OS logout/shutdown must not be converted into Hide. Process exit
        // closes the private launcher stdin pipe, which requests owned cleanup.
        if(e.CloseReason is CloseReason.WindowsShutDown or CloseReason.TaskManagerClosing)
        {
            poll.Stop();return;
        }
        e.Cancel = true;
        if (closing || busy || checkingUpdates || updating || updateConfirming || startupBusy || storageBusy)
        {
            quitRequested=false;return;
        }
        if(ShouldHideOnClose(e.CloseReason,keepRunningOnClose,quitRequested,tray?.Visible==true,UseBrowserFallback) && HideToTray())return;
        closing = true; UpdateButtons();
        if (!await StopAsync()) { closing = false; quitRequested=false; ShowFromTray(); UpdateButtons(); return; }
        poll.Stop(); http.Dispose(); allowClose = true;
        Close();
    }
}
