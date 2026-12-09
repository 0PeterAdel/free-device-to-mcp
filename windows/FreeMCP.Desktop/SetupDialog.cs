using System.Diagnostics;
using System.Drawing.Drawing2D;
using System.Net;
using System.Net.Sockets;
using System.Text.Json;

namespace FreeMCP.Desktop;

internal static class LocalPorts
{
    internal static bool CanBind(int port)
    {
        try
        {
            using var socket = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp);
            socket.ExclusiveAddressUse = true;
            socket.Bind(new IPEndPoint(IPAddress.Loopback, port));
            return true;
        }
        catch (SocketException) { return false; }
    }
    internal static void SelfTest()
    {
        using var listener = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp);
        listener.ExclusiveAddressUse = true;
        listener.Bind(new IPEndPoint(IPAddress.Loopback, 0));
        int port = ((IPEndPoint)listener.LocalEndPoint!).Port;
        if (CanBind(port)) throw new InvalidOperationException("Occupied port accepted");
        listener.Close();
        if (!CanBind(port)) throw new InvalidOperationException("Released port rejected");
    }
}

internal sealed record SetupState(string Origin, int? Minutes, bool Agent, bool Configured, bool WebView, bool ScreenCapture)
{
    internal bool Ready => Origin.Length > 0 && Agent && Configured && WebView;
}

internal sealed class SetupDialog : Form
{
    private const string TokenPage = "https://dashboard.ngrok.com/get-started/your-authtoken";
    private const string DomainPage = "https://dashboard.ngrok.com/domains";
    private readonly TextBox token = new() { Dock=DockStyle.Fill, UseSystemPasswordChar=true };
    private readonly TextBox domain = new() { Dock=DockStyle.Fill };
    private readonly Button save = new() { Text="Save & continue", AutoSize=true };
    private readonly CheckBox screenCapture = new() { Text="Prepare optional screen capture support", AutoSize=true };
    private readonly Label status = new() { AutoSize=true, MaximumSize=new Size(470,0) };
    private readonly string python, root;
    private readonly SetupState state;
    private bool saving;

    internal static async Task<string> HelperAsync(string python, string root, string action, string? payload=null)
    {
        var info=new ProcessStartInfo(python) { WorkingDirectory=root, UseShellExecute=false,
            CreateNoWindow=true, RedirectStandardOutput=true, RedirectStandardError=true, RedirectStandardInput=true,
            StandardOutputEncoding=System.Text.Encoding.UTF8, StandardErrorEncoding=System.Text.Encoding.UTF8 };
        info.ArgumentList.Add("-X"); info.ArgumentList.Add("utf8");
        info.ArgumentList.Add(Path.Combine(root,"windows","first_run.py"));
        info.ArgumentList.Add(action);
        using var proc=Process.Start(info) ?? throw new InvalidOperationException();
        var output=proc.StandardOutput.ReadToEndAsync();
        var errors=proc.StandardError.ReadToEndAsync();
        if (payload is not null) await proc.StandardInput.WriteAsync(payload);
        proc.StandardInput.Close();
        await proc.WaitForExitAsync();
        string result=await output; await errors;
        if (proc.ExitCode!=0) throw new InvalidOperationException("Local setup check failed.");
        return result;
    }
    internal static async Task<SetupState> ReadStateAsync(string python,string root)
    {
        using var doc=JsonDocument.Parse(await HelperAsync(python,root,"--gui-status"));
        var v=doc.RootElement;
        return new(v.GetProperty("origin").GetString()??"",
            v.GetProperty("minutes").ValueKind==JsonValueKind.Null?null:v.GetProperty("minutes").GetInt32(),
            v.GetProperty("agent").GetBoolean(),v.GetProperty("configured").GetBoolean(),v.GetProperty("webview").GetBoolean(),v.GetProperty("screen_capture").GetBoolean());
    }
    private static void OpenPage(string url)
    {
        try { Process.Start(new ProcessStartInfo(url){UseShellExecute=true}); }
        catch { GlassNotice.Show(null,"Open in your browser",url); }
    }
    internal static void ApplyPalette(params Control[] items)
    {
        if(SystemInformation.HighContrast) return;
        bool dark=true;
        try { dark=(int?)Microsoft.Win32.Registry.GetValue(
            @"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            "AppsUseLightTheme",0)==0; } catch {}
        Color canvas=dark?Color.FromArgb(16,17,22):Color.FromArgb(216,216,213);
        Color surface=dark?Color.FromArgb(37,41,51):Color.FromArgb(244,243,239);
        Color ink=dark?Color.FromArgb(242,243,248):Color.FromArgb(32,41,46);
        void Paint(Control c)
        {
            if(c is Microsoft.Web.WebView2.WinForms.WebView2) return;
            c.BackColor=c is Button or TextBox or ComboBox or SetupCard?surface:canvas;
            if (c.Parent is SetupCard && c is Label or CheckBox) c.BackColor=Color.Transparent;
            c.ForeColor=ink;
            if(c is Button b){b.FlatStyle=FlatStyle.Flat;b.UseVisualStyleBackColor=false;b.FlatAppearance.BorderColor=dark?Color.FromArgb(85,89,101):Color.FromArgb(187,203,220);}
            if(c is Button primary && primary.Name=="setup-primary") { primary.BackColor=dark?Color.FromArgb(193,218,255):Color.FromArgb(51,75,98); primary.ForeColor=dark?Color.FromArgb(16,17,22):Color.White; }
            foreach(Control child in c.Controls) Paint(child);
        }
        foreach(var c in items) Paint(c);
    }
    internal SetupDialog(string python,string root,SetupState state)
    {
        this.python=python;this.root=root;this.state=state;
        Text="FreeMCP | Setup";Icon=AppBrand.Icon;
        AutoScaleMode=AutoScaleMode.Dpi;StartPosition=FormStartPosition.CenterParent;
        Font=SystemFonts.MessageBoxFont;Size=new Size(600,620);MinimumSize=new Size(360,420);
        var layout=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=1,AutoScroll=true,Padding=new Padding(18)};
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        void Add(Control c) {int row=layout.RowCount++;layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.Controls.Add(c,0,row);}
        // Glass-inspired native cards keep the same palette even before a
        // tunnel exists. The token stays in a masked native control.
        Add(new Label{Text="FREE MCP   /   STEP 03",AutoSize=true});
        var brand=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Fill};
        string logoPath=Path.Combine(root,"FreeMCP-brand.png");
        if(File.Exists(logoPath))
        {
            using var source=Image.FromFile(logoPath);
            var logo=new PictureBox{Size=new Size(42,42),SizeMode=PictureBoxSizeMode.Zoom,Image=new Bitmap(source)};
            logo.Disposed+=(_,_)=>logo.Image?.Dispose();
            brand.Controls.Add(logo);
        }
        brand.Controls.Add(new Label{Text="Connect your AI",AutoSize=true,Font=new Font(Font.FontFamily,Font.Size+8,FontStyle.Bold)});
        Add(brand);
        Add(new Label{Text="Connect your ngrok account once. We will remember your settings.",AutoSize=true,MaximumSize=new Size(520,0)});
        SetupCard Card(string title)
        {
            var card=new SetupCard{AutoSize=true,AutoSizeMode=AutoSizeMode.GrowAndShrink,Dock=DockStyle.Fill,ColumnCount=1,Padding=new Padding(14),Margin=new Padding(0,5,0,5)};
            card.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
            card.AddRow(new Label{Text=title,AutoSize=true,Font=new Font(Font.FontFamily,Font.Size+2,FontStyle.Bold)});
            Add(card);return card;
        }
        var account=Card("01   Authtoken");
        account.AddRow(new Label{Text="Copy your token from ngrok. It stays on this device.",AutoSize=true,MaximumSize=new Size(480,0)});
        var tokenPage=new Button{Text="Get Authtoken ↗",AutoSize=true,MinimumSize=new Size(150,34)};tokenPage.Click+=(_,_)=>OpenPage(TokenPage);account.AddRow(tokenPage);
        account.AddRow(token);
        token.PlaceholderText=state.Configured?"Saved configuration • leave blank to keep it":"Paste your Authtoken";
        var address=Card("02   Assigned domain");
        var domainPage=new Button{Text="Get assigned domain ↗",AutoSize=true,MinimumSize=new Size(150,34)};domainPage.Click+=(_,_)=>OpenPage(DomainPage);address.AddRow(domainPage);
        domain.Text=state.Origin;address.AddRow(domain);
        screenCapture.Checked=!state.ScreenCapture;screenCapture.Visible=!state.ScreenCapture;Add(screenCapture);
        save.Name="setup-primary";
        status.Text=state.Agent && state.WebView?"Save the configuration, then select Start in FreeMCP.":"A required component is missing. Close this window and retry FreeMCP Setup.";
        Add(status);
        var buttons=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Fill};
        var cancel=new Button{Text="Not now",AutoSize=true,DialogResult=DialogResult.Cancel};
        buttons.Controls.Add(save);buttons.Controls.Add(cancel);CancelButton=cancel;
        save.Enabled=state.Agent&&state.WebView;
        save.Click+=async (_,_)=>await SaveAsync();
        FormClosing+=(_,e)=>{if(saving)e.Cancel=true;};
        var shell=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2};
        shell.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        shell.RowStyles.Add(new RowStyle(SizeType.Percent,100));shell.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        buttons.Padding=new Padding(18,4,18,12);buttons.FlowDirection=FlowDirection.RightToLeft;
        shell.Controls.Add(layout,0,0);shell.Controls.Add(buttons,0,1);Controls.Add(shell);ApplyPalette(this);
        Load+=(_,_)=>{var area=Screen.FromControl(this).WorkingArea;Size=new Size(Math.Min(Width,area.Width),Math.Min(Height,area.Height));};
    }
    internal static void SelfTest()
    {
        // Exercise real controls, without opening the browser, saving a token or starting an agent.
        using var fresh = new SetupDialog("", "", new("",60,true,false,true,false));
        fresh.Show();
        Application.DoEvents();
        if (!fresh.token.Visible || !fresh.token.UseSystemPasswordChar ||
            !fresh.domain.Visible || !fresh.save.Visible || !fresh.save.Enabled ||
            fresh.token.PlaceholderText.Contains("Saved") || !fresh.screenCapture.Checked)
            throw new InvalidOperationException("Fresh graphical setup controls are incorrect.");
        fresh.Close();
        using var missing = new SetupDialog("", "", new("",60,false,false,true,false));
        if (missing.save.Enabled) throw new InvalidOperationException("Missing dependency can be accepted.");
        using var saved = new SetupDialog("", "", new("https://fixture.ngrok-free.dev",60,true,true,true,true));
        if (!saved.token.PlaceholderText.Contains("Saved") || saved.domain.Text != "https://fixture.ngrok-free.dev")
            throw new InvalidOperationException("Existing setup is not preserved.");
    }
    private async Task SaveAsync()
    {
        if(saving)return;
        saving=true;save.Enabled=false;
        using var loading=new SetupLoading(this);
        loading.Show(this);Enabled=false;loading.Activate();
        bool success=false;
        try
        {
            var payload=JsonSerializer.Serialize(new {origin=domain.Text,minutes=state.Minutes,token=token.Text,screen_capture=screenCapture.Checked && !state.ScreenCapture});
            await HelperAsync(python,root,"--gui-save",payload);
            token.Clear();
            success=true;
        }
        catch {status.Text="Could not save setup. Check your token, assigned ngrok domain and installed ngrok agent.";}
        finally {
            loading.Complete();saving=false;
            if(!IsDisposed){ if(success){DialogResult=DialogResult.OK;Close();} else {Enabled=true;Activate();save.Enabled=true;} }
        }
    }
}

internal sealed class SetupCard : TableLayoutPanel
{
    internal SetupCard(){DoubleBuffered=true;}
    internal void AddRow(Control control)
    {
        int row=RowCount++;
        RowStyles.Add(new RowStyle(SizeType.AutoSize));
        Controls.Add(control,0,row);
    }
    protected override void OnPaintBackground(PaintEventArgs e)
    {
        if(SystemInformation.HighContrast || ClientRectangle.Width<1 || ClientRectangle.Height<1)
        { base.OnPaintBackground(e);return; }
        var tint=BackColor.GetBrightness()<.5f?Color.FromArgb(51,58,75):Color.FromArgb(255,255,255);
        using var fill=new LinearGradientBrush(ClientRectangle,tint,BackColor,125f);
        e.Graphics.FillRectangle(fill,ClientRectangle);
        using var edge=new Pen(Color.FromArgb(120,BackColor.GetBrightness()<.5f?Color.LightSteelBlue:Color.White));
        e.Graphics.DrawRectangle(edge,0,0,Width-1,Height-1);
    }
}

internal sealed class SetupLoading : Form
{
    private bool complete;
    internal SetupLoading(Form owner)
    {
        Text="FreeMCP | Preparing";Icon=AppBrand.Icon;StartPosition=FormStartPosition.CenterParent;
        AutoScaleMode=AutoScaleMode.Dpi;Size=new Size(380,180);
        FormBorderStyle=FormBorderStyle.FixedDialog;ControlBox=false;ShowInTaskbar=false;
        var layout=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(20),ColumnCount=1,RowCount=3};
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        layout.Controls.Add(new Label{Text="Saving your setup",AutoSize=true,Font=new Font(SystemFonts.MessageBoxFont.FontFamily,14,FontStyle.Bold)},0,0);
        layout.Controls.Add(new Label{Text="Verifying ngrok and preparing your device…",AutoSize=true},0,1);
        layout.Controls.Add(new ProgressBar{Style=ProgressBarStyle.Marquee,MarqueeAnimationSpeed=30,Dock=DockStyle.Top,Height=12,Margin=new Padding(0,16,0,0)},0,2);
        Controls.Add(layout);SetupDialog.ApplyPalette(this);
        FormClosing+=(_,e)=>{if(!complete)e.Cancel=true;};
    }
    internal void Complete(){complete=true;Close();}
}
