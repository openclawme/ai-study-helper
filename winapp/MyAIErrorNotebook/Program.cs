using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Windows.Services.Store;
using WinRT.Interop;

namespace MyAIErrorNotebook;

internal static class Program
{
    public const string AppUrl = "https://goodgoodstudy.cc/";
    public const string AppVersion = "1.1.1";

    [STAThread]
    private static void Main()
    {
        try { Application.SetHighDpiMode(HighDpiMode.PerMonitorV2); } catch { }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        Application.Run(new MainForm());
    }
}

internal sealed class MainForm : Form
{
    private readonly WebView2 _web = new();
    private CoreWebView2Environment? _env;
    private StoreContext? _store;
    private bool _storeInitFailed;
    private string? _storeError;

    private static readonly Dictionary<string, string> StoreIdBySku = new(StringComparer.OrdinalIgnoreCase)
    {
        ["gcl_pro_monthly"] = "9PK4GLJ88T9Q",
        ["gcl_pro_max_monthly"] = "9N3N2MNDT9J5",
        ["gcl_boost"] = "9P8RSXV8TR0V",
    };

    private static bool IsZh =>
        System.Globalization.CultureInfo.CurrentUICulture.Name.StartsWith("zh", StringComparison.OrdinalIgnoreCase);

    private const string BridgeScript = @"(function () {
  if (!window.chrome || !window.chrome.webview) return;
  var pending = {};
  var seq = 0;
  window.chrome.webview.addEventListener('message', function (ev) {
    var msg;
    try { msg = JSON.parse(ev.data); } catch (e) { return; }
    if (!msg || msg.source !== 'gcl-native') return;
    var p = pending[msg.id];
    if (!p) return;
    delete pending[msg.id];
    if (msg.ok) p.resolve(msg.result || {});
    else p.reject(new Error(msg.error || '原生商店操作失败'));
  });
  function call(action, payload) {
    return new Promise(function (resolve, reject) {
      var id = ++seq;
      pending[id] = { resolve: resolve, reject: reject };
      window.chrome.webview.postMessage({ source: 'gcl-web', id: id, action: action, payload: payload || {} });
    });
  }
  window.__gclNativeStore = {
    version: 1,
    isAvailable: function () { return call('available', {}); },
    purchase: function (sku) { return call('purchase', { sku: sku }); },
    restore: function () { return call('restore', {}); }
  };
  try { window.dispatchEvent(new Event('gcl-native-store-ready')); } catch (e) {}
})();";

    public MainForm()
    {
        Text = IsZh ? "我的AI错题本" : "My AI Error Notebook";
        Width = 1280;
        Height = 860;
        MinimumSize = new Size(900, 620);
        StartPosition = FormStartPosition.CenterScreen;
        BackColor = Color.FromArgb(233, 242, 251);
        try { Icon = new Icon(Path.Combine(AppContext.BaseDirectory, "app.ico")); } catch { }

        _web.Dock = DockStyle.Fill;
        Controls.Add(_web);
        Load += async (_, _) => await InitWebViewAsync();
        FormClosed += (_, _) => { try { _store = null; } catch { } };
    }

    private void ShowInfo(string title, string msg)
    {
        MessageBox.Show(this, msg, title, MessageBoxButtons.OK, MessageBoxIcon.Information);
    }

    private async Task InitWebViewAsync()
    {
        try
        {
            var dataDir = Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "MyAIErrorNotebook", "WebView2");
            Directory.CreateDirectory(dataDir);
            _env = await CoreWebView2Environment.CreateAsync(null, dataDir);
            await _web.EnsureCoreWebView2Async(_env);
            var core = _web.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsBuiltInErrorPageEnabled = true;
            core.Settings.UserAgent = core.Settings.UserAgent + " MyAIErrorNotebook/" + Program.AppVersion;
            await core.AddScriptToExecuteOnDocumentCreatedAsync(BridgeScript);
            core.WebMessageReceived += OnWebMessage;
            core.NewWindowRequested += OnNewWindowRequested;
            core.NavigationStarting += OnNavigationStarting;
            core.DownloadStarting += OnDownloadStarting;
            core.DocumentTitleChanged += (_, _) =>
            {
                try
                {
                    if (!string.IsNullOrWhiteSpace(core.DocumentTitle))
                        Text = core.DocumentTitle;
                }
                catch { }
            };
            core.Navigate(Program.AppUrl);
        }
        catch (Exception ex)
        {
            var hint = IsZh
                ? "无法启动内嵌浏览器。\n\n请确认已安装 Microsoft Edge WebView2 Runtime（Windows 11 通常自带）。\n\n" + ex.Message
                : "Could not start the embedded browser.\n\nPlease make sure Microsoft Edge WebView2 Runtime is installed.\n\n" + ex.Message;
            MessageBox.Show(this, hint, IsZh ? "启动失败" : "Startup error",
                MessageBoxButtons.OK, MessageBoxIcon.Error);
        }
    }

    private StoreContext? GetStore()
    {
        if (_store != null) return _store;
        if (_storeInitFailed) return null;
        try
        {
            var ctx = StoreContext.GetDefault();
            InitializeWithWindow.Initialize(ctx, Handle);
            _store = ctx;
            _storeError = null;
            return ctx;
        }
        catch (Exception ex)
        {
            _storeInitFailed = true;
            _storeError = ex.Message;
            return null;
        }
    }

    private static bool IsAllowedHost(Uri u)
    {
        return u.Scheme == Uri.UriSchemeHttps &&
               (u.Host.Equals("goodgoodstudy.cc", StringComparison.OrdinalIgnoreCase) ||
                u.Host.EndsWith(".goodgoodstudy.cc", StringComparison.OrdinalIgnoreCase));
    }

    private static bool IsAllowedSource(string? source)
    {
        return Uri.TryCreate(source ?? "", UriKind.Absolute, out var u) && IsAllowedHost(u);
    }

    private static bool IsInternalNavigation(string? raw)
    {
        if (!Uri.TryCreate(raw ?? "", UriKind.Absolute, out var u)) return true;
        if (u.Scheme != Uri.UriSchemeHttp && u.Scheme != Uri.UriSchemeHttps) return true;
        return IsAllowedHost(u);
    }

    private void OnNavigationStarting(object? sender, CoreWebView2NavigationStartingEventArgs e)
    {
        if (IsInternalNavigation(e.Uri)) return;
        e.Cancel = true;
        try { Process.Start(new ProcessStartInfo(e.Uri) { UseShellExecute = true }); }
        catch { }
    }

    private void OnWebMessage(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        _ = HandleWebMessageAsync(e);
    }

    private async Task HandleWebMessageAsync(CoreWebView2WebMessageReceivedEventArgs e)
    {
        int id = 0;
        string action = "";
        string sku = "";
        try
        {
            // 只信任 https://goodgoodstudy.cc 页面发来的消息，避免被导航到外部页面后调用原生商店接口。
            string? source = null;
            try { source = e.Source; } catch { }
            if (!IsAllowedSource(source)) return;
            using var doc = JsonDocument.Parse(e.WebMessageAsJson);
            var root = doc.RootElement;
            if (root.TryGetProperty("source", out var src) && src.GetString() != "gcl-web") return;
            if (root.TryGetProperty("id", out var idEl) && idEl.TryGetInt32(out var parsedId)) id = parsedId;
            if (root.TryGetProperty("action", out var actionEl)) action = actionEl.GetString() ?? "";
            if (root.TryGetProperty("payload", out var payload) && payload.ValueKind == JsonValueKind.Object &&
                payload.TryGetProperty("sku", out var skuEl))
                sku = skuEl.GetString() ?? "";
        }
        catch
        {
            return;
        }

        try
        {
            object result = action switch
            {
                "available" => await HandleAvailableAsync(),
                "purchase" => await HandlePurchaseAsync(sku),
                "restore" => await HandleRestoreAsync(),
                _ => throw new InvalidOperationException("未知操作: " + action),
            };
            Reply(id, true, result, null);
        }
        catch (Exception ex)
        {
            Reply(id, false, null, ex.Message);
        }
    }

    private void Reply(int id, bool ok, object? result, string? error)
    {
        try
        {
            var core = _web.CoreWebView2;
            if (core == null) return;
            var payload = JsonSerializer.Serialize(new Dictionary<string, object?>
            {
                ["source"] = "gcl-native",
                ["id"] = id,
                ["ok"] = ok,
                ["result"] = result,
                ["error"] = error,
            });
            core.PostWebMessageAsString(payload);
        }
        catch { }
    }

    private static string MatchSku(StoreProduct? p)
    {
        if (p == null) return "";
        try
        {
            var token = p.InAppOfferToken ?? "";
            if (StoreIdBySku.ContainsKey(token)) return token;
        }
        catch { }
        try
        {
            var sid = p.StoreId ?? "";
            foreach (var kv in StoreIdBySku)
                if (string.Equals(kv.Value, sid, StringComparison.OrdinalIgnoreCase)) return kv.Key;
        }
        catch { }
        return "";
    }

    private static string MatchSkuByStoreId(string? sid)
    {
        if (string.IsNullOrWhiteSpace(sid)) return "";
        var raw = sid.Trim();
        foreach (var kv in StoreIdBySku)
        {
            if (raw.Equals(kv.Value, StringComparison.OrdinalIgnoreCase) ||
                raw.StartsWith(kv.Value + "/", StringComparison.OrdinalIgnoreCase) ||
                raw.StartsWith(kv.Value + "_", StringComparison.OrdinalIgnoreCase))
                return kv.Key;
        }
        return "";
    }

    private static string MatchSkuByLicense(StoreLicense? lic)
    {
        if (lic == null) return "";
        try
        {
            var sku = MatchSkuByStoreId(lic.SkuStoreId);
            if (!string.IsNullOrEmpty(sku)) return sku;
        }
        catch { }
        try
        {
            var token = lic.InAppOfferToken ?? "";
            if (StoreIdBySku.ContainsKey(token)) return token;
        }
        catch { }
        return "";
    }

    /// <summary>当前 Microsoft 账号已激活的订阅 SKU（从商店许可证读取，不会拉起收银台）。</summary>
    private static async Task<HashSet<string>> GetOwnedSubscriptionSkusAsync(StoreContext ctx)
    {
        var owned = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        try
        {
            var lic = await ctx.GetAppLicenseAsync();
            var addons = lic?.AddOnLicenses;
            if (addons != null)
            {
                foreach (var kv in addons)
                {
                    var addon = kv.Value;
                    if (addon == null || !addon.IsActive) continue;
                    var sku = MatchSkuByLicense(addon);
                    if (string.IsNullOrEmpty(sku) || sku == "gcl_boost") continue;
                    owned.Add(sku);
                }
            }
        }
        catch { }
        return owned;
    }

    private static bool LooksAlreadyOwnedText(string? msg)
    {
        if (string.IsNullOrEmpty(msg)) return false;
        return msg.Contains("UserAlreadyOwnsContent", StringComparison.OrdinalIgnoreCase)
            || msg.Contains("PUR-UserAlreadyOwns", StringComparison.OrdinalIgnoreCase)
            || msg.Contains("already owns", StringComparison.OrdinalIgnoreCase)
            || msg.Contains("已拥有", StringComparison.OrdinalIgnoreCase);
    }

    private async Task<object> HandleAvailableAsync()
    {
        var ctx = GetStore();
        if (ctx == null) return new { ok = false, error = _storeError ?? "Microsoft Store 不可用" };
        try
        {
            var prices = new Dictionary<string, string>();
            var res = await ctx.GetAssociatedStoreProductsAsync(new[] { "Durable", "Consumable", "UnmanagedConsumable" });
            if (res.ExtendedError != null)
                return new { ok = false, error = res.ExtendedError.Message };
            void Collect(IReadOnlyDictionary<string, StoreProduct>? products)
            {
                if (products == null) return;
                foreach (var kv in products)
                {
                    var p = kv.Value;
                    var sku = MatchSku(p);
                    if (string.IsNullOrEmpty(sku) || prices.ContainsKey(sku)) continue;
                    var price = "";
                    try { price = p?.Price?.FormattedPrice ?? ""; } catch { }
                    if (string.IsNullOrEmpty(price))
                    {
                        try { price = p?.Price?.FormattedRecurrencePrice ?? ""; } catch { }
                    }
                    if (!string.IsNullOrEmpty(price)) prices[sku] = price;
                }
            }
            Collect(res.Products);
            if (prices.Count < StoreIdBySku.Count)
            {
                // 关联商品列表偶尔会漏掉尚未同步到当前市场的 add-on；再按 Store ID 精确查一次。
                try
                {
                    var res2 = await ctx.GetStoreProductsAsync(
                        new[] { "Durable", "Consumable", "UnmanagedConsumable" },
                        StoreIdBySku.Values.ToList());
                    if (res2 != null && res2.ExtendedError == null) Collect(res2.Products);
                }
                catch { }
            }
            var owned = await GetOwnedSubscriptionSkusAsync(ctx);
            return new { ok = true, prices, storeIds = StoreIdBySku, owned = owned.ToArray() };
        }
        catch (Exception ex)
        {
            return new { ok = false, error = ex.Message };
        }
    }

    private async Task<object> HandlePurchaseAsync(string sku)
    {
        if (!StoreIdBySku.TryGetValue(sku, out var storeId))
            return new { ok = false, status = "InvalidSku", error = "未知商品" };
        var ctx = GetStore();
        if (ctx == null) return new { ok = false, status = "Unavailable", error = _storeError ?? "Microsoft Store 不可用" };
        try
        {
            if (!string.Equals(sku, "gcl_boost", StringComparison.OrdinalIgnoreCase))
            {
                var ownedNow = await GetOwnedSubscriptionSkusAsync(ctx);
                if (ownedNow.Contains(sku))
                {
                    return new { ok = false, status = "AlreadyPurchased",
                                 alreadyOwned = true, owned = true, error = "该订阅已拥有" };
                }
            }
            var res = await ctx.RequestPurchaseAsync(storeId);
            var status = res.Status.ToString();
            var ext = res.ExtendedError;
            var extText = ext != null
                ? "0x" + ((uint)ext.HResult).ToString("X8") + " " + ext.Message
                : "";
            if (res.Status == StorePurchaseStatus.Succeeded)
            {
                var fulfilled = true;
                string? fulfillErr = null;
                if (string.Equals(sku, "gcl_boost", StringComparison.OrdinalIgnoreCase))
                {
                    var trackingId = Guid.NewGuid();
                    fulfilled = false;
                    for (var attempt = 0; attempt < 3 && !fulfilled; attempt++)
                    {
                        try
                        {
                            var fr = await ctx.ReportConsumableFulfillmentAsync(storeId, 1, trackingId);
                            if (fr.ExtendedError == null && fr.Status == StoreConsumableStatus.Succeeded)
                            {
                                fulfilled = true;
                                fulfillErr = null;
                            }
                            else
                            {
                                fulfillErr = fr.ExtendedError != null
                                    ? fr.ExtendedError.Message
                                    : ("StoreConsumableStatus=" + fr.Status);
                            }
                        }
                        catch (Exception ex)
                        {
                            fulfillErr = ex.Message;
                        }
                        if (!fulfilled) await Task.Delay(350);
                    }
                }
                var token = "native-store:" + storeId + ":" + DateTimeOffset.UtcNow.ToUnixTimeSeconds();
                return new { ok = true, status, token, fulfilled, error = fulfillErr };
            }
            if (res.Status == StorePurchaseStatus.AlreadyPurchased || LooksAlreadyOwnedText(extText))
                return new { ok = false, status = "AlreadyPurchased", alreadyOwned = true, error = "该商品已拥有" };
            if (res.Status == StorePurchaseStatus.NotPurchased)
                return new { ok = false, status, canceled = true, error = "已取消购买" };
            var err = extText.Length > 0 ? ("Microsoft Store " + status + " (" + extText + ")") : ("Microsoft Store " + status);
            return new { ok = false, status, error = err };
        }
        catch (Exception ex)
        {
            if (LooksAlreadyOwnedText(ex.Message))
                return new { ok = false, status = "AlreadyPurchased", alreadyOwned = true, error = "该商品已拥有" };
            return new { ok = false, status = "Exception", error = ex.Message };
        }
    }

    private async Task<object> HandleRestoreAsync()
    {
        var ctx = GetStore();
        if (ctx == null) return new { ok = false, error = _storeError ?? "Microsoft Store 不可用" };
        try
        {
            var items = new List<Dictionary<string, string>>();
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            var res = await ctx.GetUserCollectionAsync(new[] { "Durable", "Consumable", "UnmanagedConsumable" });
            if (res.ExtendedError != null) return new { ok = false, error = res.ExtendedError.Message };
            foreach (var kv in res.Products)
            {
                var p = kv.Value;
                var sku = MatchSku(p);
                if (string.IsNullOrEmpty(sku)) continue;
                if (!seen.Add(sku)) continue;
                items.Add(new Dictionary<string, string>
                {
                    ["itemId"] = sku,
                    ["purchaseToken"] = "native-restore:" + (p?.StoreId ?? ""),
                });
            }
            var owned = await GetOwnedSubscriptionSkusAsync(ctx);
            foreach (var sku in owned)
            {
                if (!seen.Add(sku)) continue;
                items.Add(new Dictionary<string, string>
                {
                    ["itemId"] = sku,
                    ["purchaseToken"] = "native-license:" + sku,
                });
            }
            return new { ok = true, items };
        }
        catch (Exception ex)
        {
            return new { ok = false, error = ex.Message };
        }
    }

    private void OnNewWindowRequested(object? sender, CoreWebView2NewWindowRequestedEventArgs e)
    {
        var uri = e.Uri ?? "";
        e.Handled = true;
        if (Uri.TryCreate(uri, UriKind.Absolute, out var u) &&
            (u.Host.Equals("goodgoodstudy.cc", StringComparison.OrdinalIgnoreCase) ||
             u.Host.EndsWith(".goodgoodstudy.cc", StringComparison.OrdinalIgnoreCase)))
        {
            OpenInternalPopup(uri);
            return;
        }
        try
        {
            Process.Start(new ProcessStartInfo(uri) { UseShellExecute = true });
        }
        catch { }
    }

    private void OpenInternalPopup(string uri)
    {
        try
        {
            var win = new Form
            {
                Text = IsZh ? "我的AI错题本" : "My AI Error Notebook",
                Width = 1100,
                Height = 820,
                StartPosition = FormStartPosition.CenterParent,
                Owner = this,
                Icon = Icon,
            };
            var wv = new WebView2 { Dock = DockStyle.Fill };
            win.Controls.Add(wv);
            win.Load += async (_, _) =>
            {
                try
                {
                    await wv.EnsureCoreWebView2Async(_env);
                    if (wv.CoreWebView2 != null)
                    {
                        wv.CoreWebView2.Settings.AreDevToolsEnabled = false;
                        wv.CoreWebView2.Settings.UserAgent =
                            wv.CoreWebView2.Settings.UserAgent + " MyAIErrorNotebook/" + Program.AppVersion;
                        wv.CoreWebView2.DownloadStarting += OnDownloadStarting;
                        wv.CoreWebView2.NavigationStarting += OnNavigationStarting;
                        wv.CoreWebView2.NewWindowRequested += OnNewWindowRequested;
                        wv.CoreWebView2.Navigate(uri);
                    }
                }
                catch { }
            };
            win.Show(this);
        }
        catch { }
    }

    private void OnDownloadStarting(object? sender, CoreWebView2DownloadStartingEventArgs e)
    {
        try
        {
            var raw = e.DownloadOperation?.Uri ?? "";
            var fileName = "download.pdf";
            if (Uri.TryCreate(raw, UriKind.Absolute, out var u))
            {
                var candidate = Path.GetFileName(Uri.UnescapeDataString(u.LocalPath));
                if (!string.IsNullOrWhiteSpace(candidate)) fileName = candidate;
            }
            using var dlg = new SaveFileDialog
            {
                FileName = fileName,
                OverwritePrompt = true,
                Title = IsZh ? "保存文件" : "Save file",
            };
            if (dlg.ShowDialog(this) == DialogResult.OK)
            {
                e.ResultFilePath = dlg.FileName;
                e.Handled = true;
            }
            else
            {
                e.Cancel = true;
                e.Handled = true;
            }
        }
        catch { }
    }
}
