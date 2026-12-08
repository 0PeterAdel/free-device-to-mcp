using System.Diagnostics;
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
    private readonly CheckBox keep = new() { Text="Keep my existing ngrok configuration", AutoSize=true };
    private readonly Button save = new() { Text="Save & continue", AutoSize=true };
    private readonly CheckBox screenCapture = new() { Text="Install optional screen capture support (Pillow)", AutoSize=true };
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
        Color canvas=dark?Color.FromArgb(26,28,35):Color.FromArgb(244,248,252);
        Color surface=dark?Color.FromArgb(37,41,51):Color.FromArgb(229,237,248);
        Color ink=dark?Color.FromArgb(242,243,248):Color.FromArgb(32,51,78);
        void Paint(Control c)
        {
            if(c is Microsoft.Web.WebView2.WinForms.WebView2) return;
            c.BackColor=c is Button or TextBox or ComboBox?surface:canvas;
            c.ForeColor=ink;
            if(c is Button b){b.FlatStyle=FlatStyle.Flat;b.UseVisualStyleBackColor=false;b.FlatAppearance.BorderColor=dark?Color.FromArgb(85,89,101):Color.FromArgb(187,203,220);}
            foreach(Control child in c.Controls) Paint(child);
        }
        foreach(var c in items) Paint(c);
    }
    internal SetupDialog(string python,string root,SetupState state,bool openTokenPage=true)
    {
        this.python=python;this.root=root;this.state=state;
        Text="FreeMCP · Connect your ngrok account";
        AutoScaleMode=AutoScaleMode.Dpi;StartPosition=FormStartPosition.CenterParent;
        Font=SystemFonts.MessageBoxFont;Size=new Size(560,470);
        var layout=new TableLayoutPanel {Dock=DockStyle.Fill,ColumnCount=1,AutoScroll=true,Padding=new Padding(18)};
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));
        void Add(Control c) {int row=layout.RowCount++;layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));layout.Controls.Add(c,0,row);}
        Add(new Label{Text="Connect your ngrok account",AutoSize=true,Font=new Font(Font.FontFamily,Font.Size+5,FontStyle.Bold)});
        Add(new Label{Text="1. Sign in to ngrok and copy your Authtoken. It stays on this device.",AutoSize=true,MaximumSize=new Size(470,0)});
        var tokenPage=new Button{Text="Open Authtoken page",AutoSize=true};tokenPage.Click+=(_,_)=>OpenPage(TokenPage);Add(tokenPage);
        Add(token);
        keep.Enabled=state.Configured;keep.Checked=state.Configured && state.Origin.Length>0;Add(keep);
        Add(new Label{Text="2. Copy your assigned ngrok domain (not /mcp).",AutoSize=true});
        var domainPage=new Button{Text="Open ngrok domains",AutoSize=true};domainPage.Click+=(_,_)=>OpenPage(DomainPage);Add(domainPage);
        domain.Text=state.Origin;Add(domain);
        screenCapture.Checked=!state.ScreenCapture;screenCapture.Visible=!state.ScreenCapture;Add(screenCapture);
        status.Text=state.Agent && state.WebView?"Save the configuration, then select Start in FreeMCP.":"A required component is missing. Close this window and retry FreeMCP Setup.";
        Add(status);
        var buttons=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Fill};
        var cancel=new Button{Text="Not now",AutoSize=true,DialogResult=DialogResult.Cancel};
        buttons.Controls.Add(save);buttons.Controls.Add(cancel);Add(buttons);CancelButton=cancel;
        save.Enabled=state.Agent&&state.WebView;
        save.Click+=async (_,_)=>await SaveAsync();
        FormClosing+=(_,e)=>{if(saving)e.Cancel=true;};
        Controls.Add(layout);ApplyPalette(this);
        Shown+=(_,_)=>{if(openTokenPage && state.Agent && !state.Configured) OpenPage(TokenPage);};
    }
    internal static void SelfTest()
    {
        // Exercise real controls, without opening the browser, saving a token or starting an agent.
        using var fresh = new SetupDialog("", "", new("",60,true,false,true,false),false);
        fresh.Show();
        Application.DoEvents();
        if (!fresh.token.Visible || !fresh.token.UseSystemPasswordChar ||
            !fresh.domain.Visible || !fresh.save.Visible || !fresh.save.Enabled ||
            fresh.keep.Enabled || !fresh.screenCapture.Checked)
            throw new InvalidOperationException("Fresh graphical setup controls are incorrect.");
        fresh.Close();
        using var missing = new SetupDialog("", "", new("",60,false,false,true,false),false);
        if (missing.save.Enabled) throw new InvalidOperationException("Missing dependency can be accepted.");
        using var saved = new SetupDialog("", "", new("https://fixture.ngrok-free.dev",60,true,true,true,true),false);
        if (!saved.keep.Checked || saved.domain.Text != "https://fixture.ngrok-free.dev")
            throw new InvalidOperationException("Existing setup is not preserved.");
    }
    private async Task SaveAsync()
    {
        if(saving)return;
        saving=true;save.Enabled=false;status.Text="Saving and verifying local ngrok configuration…";
        try
        {
            var payload=JsonSerializer.Serialize(new {origin=domain.Text,minutes=state.Minutes,token=token.Text,keep=keep.Checked,screen_capture=screenCapture.Checked && !state.ScreenCapture});
            await HelperAsync(python,root,"--gui-save",payload);
            token.Clear();
            saving=false;DialogResult=DialogResult.OK;Close();
        }
        catch {status.Text="Could not save setup. Check your token, assigned ngrok domain and installed ngrok agent.";}
        finally {saving=false;if(!IsDisposed)save.Enabled=true;}
    }
}
