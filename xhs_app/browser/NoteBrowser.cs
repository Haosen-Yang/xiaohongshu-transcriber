using System;
using System.IO;
using System.Drawing;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class NoteBrowser : Form {
    const string Home = "https://www.xiaohongshu.com/explore";
    static readonly Regex NotePath = new Regex(@"^/(?:explore|discovery/item|search_result|user/profile/[a-f0-9]{24})/([a-f0-9]{24})/?$", RegexOptions.IgnoreCase);
    static readonly Regex MediaHost = new Regex(@"^(?:[a-z0-9-]+\.)+xhscdn\.com$", RegexOptions.IgnoreCase);
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 20000 };
    static readonly string Inspector = new StreamReader(typeof(NoteBrowser).Assembly.GetManifestResourceStream("player.js"), Encoding.UTF8).ReadToEnd();
    readonly WebView2 view = new WebView2();
    readonly Label message = new Label();
    readonly Button leave = new Button();
    readonly Button clear = new Button();
    readonly Timer timer = new Timer { Interval = 600 };
    readonly string start;
    readonly bool account;
    readonly DateTime opened = DateTime.UtcNow;
    string targetId;
    bool inspecting, done, initializing = true, loginRequested;
    int attempts;
    public object answer = new { status = "cancel" };
    public class Result {
        public string status { get; set; }
        public string title { get; set; }
        public string media { get; set; }
        public string[] alternates { get; set; }
        public double seconds { get; set; }
        public string id { get; set; }
    }

    static bool Allowed(Uri uri) {
#if WEBVIEW_TEST
        if (uri.Scheme == "http" && uri.Host == "127.0.0.1" && uri.Port.ToString() == Environment.GetEnvironmentVariable("NOTE_TEST_PORT")) return true;
#endif
        if (uri.Scheme != "https" || uri.UserInfo.Length > 0 || !uri.IsDefaultPort) return false;
        string h = uri.IdnHost.ToLowerInvariant();
        return h == "xiaohongshu.com" || h.EndsWith(".xiaohongshu.com",StringComparison.Ordinal) ||
            h == "xhslink.com" || h == "www.xhslink.com" || h == "xhslink.cn" || h == "www.xhslink.cn";
    }

    static string GetId(Uri uri) {
        var match = NotePath.Match(uri.AbsolutePath);
        return match.Success ? match.Groups[1].Value.ToLowerInvariant() : null;
    }

    NoteBrowser(string request) {
        account = request == "login";
        start = account ? Home : request;
        var uri = new Uri(start);
        if (!Allowed(uri)) throw new ArgumentException();
        targetId = GetId(uri);
        Text = account ? "小红书转文字  ·  登录与账号" : "小红书转文字  ·  打开视频笔记";
        StartPosition = FormStartPosition.CenterScreen;
        Font = new Font("Microsoft YaHei UI", 10f);
        AutoScaleMode = AutoScaleMode.Dpi;
        AutoScaleDimensions = new SizeF(96f, 96f);
        ClientSize = new Size(1040,700);
        MinimumSize = new Size(760,490);
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor = Color.White;
        var top = new Panel { Height=58, Dock=DockStyle.Top, Padding=new Padding(14,9,14,9), BackColor=Color.FromArgb(255,245,247) };
        leave.Text = account ? "完成并返回" : "取消转写";
        leave.BackColor = Color.FromArgb(217,35,68);
        leave.ForeColor = Color.White;
        leave.FlatStyle = FlatStyle.Flat;
        leave.FlatAppearance.BorderSize = 0;
        leave.Dock = DockStyle.Right;
        leave.Width = 126;
        leave.Click += delegate {
            if (account && loginRequested && MessageBox.Show(this,
                "网页仍有登录提示。请点网页里的「登录」并扫码，确认头像出现后再返回。\n现在就离开吗？",
                "还未完成登录", MessageBoxButtons.YesNo, MessageBoxIcon.Information,
                MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
            Finish(account ? (loginRequested ? "not_signed_in" : "returned") : "cancel");
        };
        clear.Text = "清除本机登录";
        clear.Visible = account;
        clear.Enabled = false;
        clear.Width = 145;
        clear.FlatStyle = FlatStyle.Flat;
        clear.FlatAppearance.BorderSize = 0;
        clear.Dock = DockStyle.Right;
        clear.Click += ClearLogin;
        message.Dock = DockStyle.Fill;
        message.TextAlign = ContentAlignment.MiddleLeft;
        message.AutoEllipsis = true;
        message.Text = "正在打开小红书官方网页…";
        top.Controls.Add(message);
        top.Controls.Add(clear);
        top.Controls.Add(leave);
        view.Dock = DockStyle.Fill;
        Controls.Add(view);
        Controls.Add(top);
        Shown += Initialize;
        FormClosing += delegate { done=true; timer.Stop(); };
        timer.Tick += Inspect;
#if WEBVIEW_TEST
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        Location = new Point(-10000,-10000);
#endif
    }

    void Finish(string status) {
        if (done) return;
        answer = new { status = status };
        Close();
    }

    async void Initialize(object sender, EventArgs ea) {
        try {
            string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                          "NoteVoiceXHS","WebProfile");
#if WEBVIEW_TEST
            profile = Environment.GetEnvironmentVariable("NOTE_TEST_PROFILE");
            if (String.IsNullOrEmpty(profile)) throw new Exception();
#endif
            var env = await CoreWebView2Environment.CreateAsync(null,profile);
            if (done) return;
            await view.EnsureCoreWebView2Async(env);
            if (done) return;
            var core = view.CoreWebView2;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.PermissionRequested += (s,e) => e.State=CoreWebView2PermissionState.Deny;
            core.NewWindowRequested += (s,e) => e.Handled=true;
            core.DownloadStarting += (s,e) => e.Cancel=true;
            core.NavigationStarting += (s,e) => {
                Uri u;
                e.Cancel = !Uri.TryCreate(e.Uri,UriKind.Absolute,out u) || !Allowed(u);
                if (e.Cancel || account) return;
                var id = GetId(u);
                if (targetId == null && id != null) targetId=id;
                if (id != null && targetId != id) {
                    e.Cancel=true; message.Text="请回到分享链接指定的那条笔记。";
                }
            };
            core.NavigationCompleted += (s,e) => {
                if (done) return;
                if (!e.IsSuccess) {
                    if (e.WebErrorStatus != CoreWebView2WebErrorStatus.OperationCanceled)
                        message.Text="小红书网页加载失败，请检查网络后重试。";
                    return;
                }
                clear.Enabled=true;
                message.Text = account ? "请在小红书官网登录，确认登录后点「完成并返回」。"
                                       : "正在读取这条笔记。如果网页提示登录，请在官网完成。";
            };
            initializing=false;
            if (!account) core.IsMuted=true;
            timer.Start();
            core.Navigate(start);
            await Task.Run(delegate {
                try { Console.ReadLine(); } catch {}
            });
            if (!done) Finish("cancel");
        } catch (Exception) {
            if (!done) Finish(initializing ? "runtime" : "network");
        }
    }

    async void ClearLogin(object sender, EventArgs ea) {
        if (MessageBox.Show(this,"只清除此工具内的小红书登录、网站数据与缓存，已保存的逐字稿不受影响。确认清除吗？",
                            "清除本机登录",MessageBoxButtons.OKCancel,MessageBoxIcon.Question,
                            MessageBoxDefaultButton.Button2) != DialogResult.OK) return;
        clear.Enabled=false;
        leave.Enabled=false;
        try {
            view.CoreWebView2.Stop();
            await view.CoreWebView2.Profile.ClearBrowsingDataAsync();
            Finish("cleared");
        } catch { Finish("clear_failed"); }
    }

    async void Inspect(object sender, EventArgs ea) {
        if (done || inspecting) return;
        var age = (DateTime.UtcNow - opened).TotalSeconds;
#if WEBVIEW_TEST
        if (age > 22) { Finish("test_timeout"); return; }
#endif
        if (!account && age > 240) { Finish("expired"); return; }
        var url = view.Source;
        if (url==null || !Allowed(url)) return;
        if (account) {
            if (!clear.Enabled) return;
            inspecting = true;
            try {
                var pending = await view.CoreWebView2.ExecuteScriptAsync(
                    @"[...document.querySelectorAll('#login-btn,.login-container,.login-modal,.captcha-container')].some(e=>e.getClientRects().length && getComputedStyle(e).visibility!=='hidden')");
                if (done) return;
                loginRequested = pending=="true" || url.AbsolutePath.StartsWith("/login");
                message.Text = loginRequested ? "请点网页里的「登录」，扫码后再点「完成并返回」。" :
                    "确认网页已显示头像后，点右侧「完成并返回」。";
            } catch { } finally { inspecting=false; }
            return;
        }
        if (url.AbsolutePath.StartsWith("/404") || url.AbsolutePath.StartsWith("/error")) {
            Finish("unavailable"); return;
        }
        if (url.AbsolutePath.StartsWith("/login")) {
            message.Text="请在小红书官网登录。完成后如未跳回视频，请返回再试。";
#if WEBVIEW_TEST
            Finish("login");
#endif
            return;
        }
        var id=GetId(url);
        if (id == null) {
            if (age > 15) message.Text = "请确认打开的是视频笔记。登录后可返回，再粘贴一次分享链接。";
            return;
        }
        if (targetId==null) targetId=id;
        if (id!=targetId) { Finish("mismatch"); return; }
        inspecting=true;
        try {
            string json=await view.CoreWebView2.ExecuteScriptAsync(Inspector);
            if (done || url != view.Source) return;
            var result=Json.Deserialize<Result>(json);
            if (result==null) {
                attempts++;
                if (attempts>12) message.Text="请确认视频能在下方正常播放。需要时请点击视频的播放按钮。";
                if (attempts>75) Finish("stream");
                return;
            }
            if (result.status=="image") { Finish("image"); return; }
            if (result.status=="login") {
                message.Text="请在小红书网页完成登录，工具将继续读取当前笔记。";
#if WEBVIEW_TEST
                Finish("login");
#endif
                return;
            }
            if (result.status=="stream") {
                if (++attempts > 10) Finish("stream");
                return;
            }
            Uri media;
            if (result.status != "playable" || result.id != targetId || !Uri.TryCreate(result.media,UriKind.Absolute,out media)
                || media.Scheme!="https" || media.UserInfo.Length!=0 || !media.IsDefaultPort || !MediaHost.IsMatch(media.IdnHost)
                || result.media.Length>4096) { Finish("mismatch");return; }
            answer=result;
            Close();
        } catch {
            if (!done && ++attempts>18) Finish("unavailable");
        } finally { inspecting=false; }
    }

    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Console.SetIn(new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false)));
        Console.SetOut(new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush=true });
        object result = new { status="runtime" };
        try {
            string request=Console.ReadLine();
            if (!String.IsNullOrEmpty(request)) {
                using (var form = new NoteBrowser(request)) {
                    Application.Run(form);
                    result = form.answer;
                }
            }
        } catch {}
        Console.WriteLine(Json.Serialize(result));
    }
}
