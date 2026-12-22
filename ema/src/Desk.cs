using System;
using System.Collections.Generic;
using System.IO;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class Desk : Form
{
    const string Origin = "https://yanjian.local/";
    const string Policy = "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'";
    readonly WebView2 view = new WebView2 { Dock=DockStyle.Fill, AllowExternalDrop=false };
    readonly Workspace space = new Workspace();
    readonly string themeFile = Path.Combine(Program.Data,"theme.txt");
    // Match the header before WebView2 has painted its first frame.
    static readonly Dictionary<string,Color> frames = new Dictionary<string,Color> {
        {"bamboo",Color.White}, {"night",Color.FromArgb(18,19,20)},
        {"blue",Color.White}, {"pear",Color.FromArgb(251,237,202)}
    };
    string theme = "bamboo";
    bool compiling;

    [DllImport("dwmapi.dll")]
    static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);

    void PaintFrame(string name)
    {
        BackColor = view.DefaultBackgroundColor = frames[name];
        if (!IsHandleCreated || SystemInformation.HighContrast) return;
        // Older Windows versions retain their system caption when an attribute is unsupported.
        int dark = name=="night" ? 1 : 0, color = ColorTranslator.ToWin32(BackColor);
        if (DwmSetWindowAttribute(Handle,20,ref dark,4)!=0)
            DwmSetWindowAttribute(Handle,19,ref dark,4);
        DwmSetWindowAttribute(Handle,35,ref color,4);
    }

    internal Desk()
    {
        Text = "EMA · 绘马 — 论文审阅台";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode = AutoScaleMode.Dpi;
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = new Size(1440, 910);
        MinimumSize = new Size(760, 540);
        try
        {
            var file = new FileInfo(themeFile);
            if (file.Exists)
            {
                string saved = file.Length<=32 ? File.ReadAllText(themeFile).Trim() : "";
                theme = frames.ContainsKey(saved) ? saved : "";
            }
        }
        catch (IOException) { theme=""; }
        catch (UnauthorizedAccessException) { theme=""; }
        PaintFrame(theme=="" ? "bamboo" : theme);
        HandleCreated += delegate { PaintFrame(theme=="" ? "bamboo" : theme); };
        Controls.Add(view);
        Shown += async delegate {
            try
            {
                var options = new CoreWebView2EnvironmentOptions();
                if (Program.Port != 0) options.AdditionalBrowserArguments = "--remote-debugging-address=127.0.0.1 --remote-debugging-port=" + Program.Port;
                var env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(Program.Data,"browser"), options);
                await view.EnsureCoreWebView2Async(env);
                var web = view.CoreWebView2;
                web.Settings.AreDevToolsEnabled = Program.Port != 0;
                web.Settings.AreHostObjectsAllowed = false;
                web.Settings.IsPasswordAutosaveEnabled = web.Settings.IsGeneralAutofillEnabled = false;
                web.Settings.IsStatusBarEnabled = false;
                web.Settings.AreDefaultContextMenusEnabled = false;
                web.AddWebResourceRequestedFilter("*", CoreWebView2WebResourceContext.All);
                web.WebResourceRequested += (s,e) => {
                    string url = e.Request.Uri;
                    string file = url == Origin ? "index.html" : url == Origin+"core.js" ? "core.js" :
                        url == Origin+"consistency.js" ? "consistency.js" :
                        url == Origin+"consistency-view.js" ? "consistency-view.js" :
                        url == Origin+"app.js" ? "app.js" : url == Origin+"style.css" ? "style.css" : null;
                    if (file == null || e.Request.Method != "GET")
                        e.Response = env.CreateWebResourceResponse(new MemoryStream(), 403, "Offline", "Content-Type: text/plain");
                    else
                    {
                        string type = file.EndsWith(".js") ? "text/javascript" : file.EndsWith(".css") ? "text/css" : "text/html";
                        byte[] data = Program.Resource(file);
                        if (file=="index.html")
                            data = Program.Utf.GetBytes(Program.Utf.GetString(data).Replace("{{theme}}",theme));
                        e.Response = env.CreateWebResourceResponse(new MemoryStream(data), 200, "OK",
                            "Content-Type: "+type+"; charset=utf-8\r\nX-Content-Type-Options: nosniff\r\nCache-Control: no-store\r\nContent-Security-Policy: "+Policy);
                    }
                };
                web.NavigationStarting += (s,e) => { if (e.Uri != Origin) e.Cancel = true; };
                web.NewWindowRequested += (s,e) => { e.Handled = true; };
                web.DownloadStarting += (s,e) => { e.Cancel = true; };
                web.PermissionRequested += (s,e) => { e.State = CoreWebView2PermissionState.Deny; };
                web.WebMessageReceived += Receive;
                web.Navigate(Origin);
            }
            catch (Exception ex)
            {
                MessageBox.Show(this, "请检查 Microsoft Edge WebView2 Runtime。\n"+ex.Message, "EMA · 绘马 · 初始化失败");
                Close();
            }
        };
    }

    async void Receive(object sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (e.Source != Origin) return;
        int seq = 0;
        try
        {
            var r = Workspace.Json.Deserialize<Request>(e.WebMessageAsJson);
            seq = r.seq;
            object value;
            if (r.op == "folder")
            {
                // Do not start a modal loop inside WebView2's callback.
                await Task.Yield();
                using (var dlg = new FolderBrowserDialog { Description="选择学术工作区或单个课题", ShowNewFolderButton=false, SelectedPath=space.Base })
                    value = dlg.ShowDialog(this) == DialogResult.OK ? space.Scan(dlg.SelectedPath) : null;
            }
            else if (r.op == "theme")
            {
                if (r.text==null || !frames.ContainsKey(r.text)) throw new ArgumentException("未知的阅读主题。");
                PaintFrame(r.text);
                if (r.confirmed)
                {
                    Workspace.Save(themeFile,r.text);
                    theme=r.text;
                }
                value = true;
            }
            else if (r.op == "copy") { Clipboard.SetText(r.text, TextDataFormat.UnicodeText); value = true; }
            else if (r.op == "license") value = Program.Utf.GetString(Program.Resource("notices"));
            else if (r.op == "compile")
            {
                if (compiling) throw new InvalidOperationException("已有编译任务正在运行。");
                var job = space.PrepareCompile(r);
                compiling = true;
                try { value = await Task.Run(job); } finally { compiling = false; }
            }
            else value = space.Handle(r);
            if (!view.IsDisposed) view.CoreWebView2.PostWebMessageAsJson(Workspace.Json.Serialize(new { seq, value }));
        }
        catch (Exception ex)
        {
            if (!view.IsDisposed) view.CoreWebView2.PostWebMessageAsJson(Workspace.Json.Serialize(new { seq, error = ex.Message }));
        }
    }
}
