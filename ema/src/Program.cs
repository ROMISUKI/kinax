using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("EMA · 绘马 — 论文审阅台")]
[assembly: AssemblyCompany("段小段")]
[assembly: AssemblyProduct("EMA · 绘马")]
[assembly: AssemblyVersion("2.4.0.0")]
[assembly: AssemblyFileVersion("2.4.0.0")]

internal static class Program
{
    internal static string Data, Root;
    internal static int Port;
    internal static UTF8Encoding Utf = new UTF8Encoding(false, true);

    [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)]
    private static extern bool SetDllDirectory(string path);

    internal static byte[] Resource(string name)
    {
        using (var input = Assembly.GetExecutingAssembly().GetManifestResourceStream("YJ." + name))
        using (var gz = new GZipStream(input, CompressionMode.Decompress))
        using (var output = new MemoryStream()) { gz.CopyTo(output); return output.ToArray(); }
    }

    internal static string Hash(byte[] bytes)
    {
        using (var hash = SHA256.Create())
            return BitConverter.ToString(hash.ComputeHash(bytes)).Replace("-", "").ToLowerInvariant();
    }

    [STAThread]
    static void Main(string[] args)
    {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        try
        {
            // Keep the v1 profile and mutex: both versions operate on the same edit journal.
            Data = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "YanJian");
            if (args.Length == 4 && args[0] == "--test" && Path.IsPathRooted(args[1]) &&
                new DirectoryInfo(args[1]).Name.StartsWith("yanjian-test-") &&
                int.TryParse(args[2], out Port) && Port >= 1024 && Port <= 65535)
            {
                Data = Path.GetFullPath(args[1]);
                args = new [] { args[3] };
            }
            if (args.Length > 1) throw new ArgumentException("请传入一个工作区、课题目录或稿件路径。");
            Root = args.Length == 1 ? Path.GetFullPath(args[0]) : Path.GetDirectoryName(Application.ExecutablePath);
            if (args.Length == 0 && !Workspace.HasTopics(Root) && Workspace.HasTopics(Environment.CurrentDirectory))
                Root = Environment.CurrentDirectory;
            bool created;
            using (var mutex = new Mutex(true, @"Local\YanJian-" + Hash(Utf.GetBytes(Data.ToLowerInvariant())), out created))
            {
                if (!created) { MessageBox.Show("EMA · 绘马已打开，请在当前窗口切换课题。", "EMA · 绘马"); return; }
                AppDomain.CurrentDomain.AssemblyResolve += (sender, e) => {
                    string name = new AssemblyName(e.Name).Name;
                    if (name != "Microsoft.Web.WebView2.Core" && name != "Microsoft.Web.WebView2.WinForms") return null;
                    return Assembly.Load(Resource(name + ".dll"));
                };
                string sdk = Path.Combine(Data, "sdk", "1.0.4314.35");
                Directory.CreateDirectory(sdk);
                string loader = Path.Combine(sdk, "WebView2Loader.dll");
                var embedded = Resource("WebView2Loader.dll");
                if (!File.Exists(loader) || Hash(File.ReadAllBytes(loader)) != Hash(embedded))
                    File.WriteAllBytes(loader, embedded);
                if (!SetDllDirectory(sdk)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                Launch();
            }
        }
        catch (Exception ex) { MessageBox.Show(ex.Message, "EMA · 绘马 · 启动失败", MessageBoxButtons.OK, MessageBoxIcon.Error); }
    }

    [MethodImpl(MethodImplOptions.NoInlining)]
    static void Launch() { Application.Run(new Desk()); }
}
