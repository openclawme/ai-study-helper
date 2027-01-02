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
    public const string AppVersion = "1.1.5";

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

    private readonly string _locale = NativeText.DetectSystemLocale();

    private const string BridgeScript = @"(function () {
  if (!window.chrome || !window.chrome.webview) return;
  // 只在主框架注入桥接，避免被模型生成的同源动画 iframe 调用原生商店接口
  if (window.top !== window) return;
  var pending = {};
  var seq = 0;
  window.chrome.webview.addEventListener('message', function (ev) {
    var msg;
    try { msg = JSON.parse(ev.data); } catch (e) { return; }
    if (!msg || msg.source !== 'gcl-native') return;
    var p = pending[msg.id];
    if (!p) return;
    delete pending[msg.id];
    if (p.timer) clearTimeout(p.timer);
    if (msg.ok) p.resolve(msg.result || {});
    else p.reject(new Error(msg.error || __NATIVE_OP_FAILED__));
  });
  function call(action, payload, timeoutMs) {
    return new Promise(function (resolve, reject) {
      var id = ++seq;
      var ms = timeoutMs || 30000;
      var timer = setTimeout(function () {
        if (!pending[id]) return;
        delete pending[id];
        reject(new Error('Native operation timeout: ' + action));
      }, ms);
      pending[id] = { resolve: resolve, reject: reject, timer: timer };
      window.chrome.webview.postMessage({ source: 'gcl-web', id: id, action: action, payload: payload || {} });
    });
  }
  window.__gclNativeStore = {
    version: 1,
    isAvailable: function () { return call('available', {}, 15000); },
    purchase: function (sku) { return call('purchase', { sku: sku }, 600000); },
    fulfill: function (token) { return call('fulfill', { token: token }); },
    collectionsKey: function (serviceTicket, publisherUserId) {
      return call('collectionsKey', { serviceTicket: serviceTicket, publisherUserId: publisherUserId });
    },
    restore: function () { return call('restore', {}); },
    rate: function () { return call('rate', {}, 60000); }
  };
  try { window.dispatchEvent(new Event('gcl-native-store-ready')); } catch (e) {}
})();";

    public MainForm()
    {
        Text = NativeText.T(_locale, "app_title");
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
            var options = new CoreWebView2EnvironmentOptions
            {
                AdditionalBrowserArguments = "--accept-lang=" + _locale
            };
            _env = await CoreWebView2Environment.CreateAsync(null, dataDir, options);
            await _web.EnsureCoreWebView2Async(_env);
            var core = _web.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsBuiltInErrorPageEnabled = true;
            core.Settings.UserAgent = core.Settings.UserAgent + " MyAIErrorNotebook/" + Program.AppVersion;
            var bridge = BridgeScript.Replace("__NATIVE_OP_FAILED__",
                JsonSerializer.Serialize(NativeText.T(_locale, "native_op_failed")));
            await core.AddScriptToExecuteOnDocumentCreatedAsync(bridge);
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
            // 强制更新检查：未安装 Microsoft Store 标记的 mandatory 更新前，不进入应用。
            var store = GetStore();
            if (store != null && !await EnsureMandatoryUpdateAsync(store))
            {
                Close();
                return;
            }
            core.Navigate(Program.AppUrl + "?lang=" + Uri.EscapeDataString(_locale));
        }
        catch (Exception ex)
        {
            var hint = string.Format(NativeText.T(_locale, "startup_error_body"), ex.Message);
            MessageBox.Show(this, hint, NativeText.T(_locale, "startup_error_title"),
                MessageBoxButtons.OK, MessageBoxIcon.Error);
            Close();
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
               u.IsDefaultPort &&
               u.Host.Equals("goodgoodstudy.cc", StringComparison.OrdinalIgnoreCase);
    }

    private static bool IsAllowedSource(string? source)
    {
        return Uri.TryCreate(source ?? "", UriKind.Absolute, out var u) && IsAllowedHost(u);
    }

    private static bool IsInternalNavigation(string? raw)
    {
        // 只允许精确主站的 HTTPS；无法解析或非 HTTP(S) 一律拒绝（不交给外部浏览器）
        return Uri.TryCreate(raw ?? "", UriKind.Absolute, out var u) && IsAllowedHost(u);
    }

    private static bool IsSafeExternalHttp(string? raw)
    {
        return Uri.TryCreate(raw ?? "", UriKind.Absolute, out var u) &&
               (u.Scheme == Uri.UriSchemeHttps || u.Scheme == Uri.UriSchemeHttp) &&
               u.Host.Length > 0 && !IsAllowedHost(u);
    }

    private void OnNavigationStarting(object? sender, CoreWebView2NavigationStartingEventArgs e)
    {
        if (IsInternalNavigation(e.Uri)) return;
        e.Cancel = true;
        if (IsSafeExternalHttp(e.Uri))
        {
            try { Process.Start(new ProcessStartInfo(e.Uri) { UseShellExecute = true }); }
            catch { }
        }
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
        string rootPayloadToken = "";
        string serviceTicket = "";
        string publisherUserId = "";
        try
        {
            // 只信任 https://goodgoodstudy.cc 主页面发来的消息，避免被导航到外部页面后调用原生商店接口。
            string? source = null;
            try { source = e.Source; } catch { }
            if (!IsAllowedSource(source)) return;
            using var doc = JsonDocument.Parse(e.WebMessageAsJson);
            var root = doc.RootElement;
            if (root.TryGetProperty("id", out var idEl) && idEl.TryGetInt32(out var parsedId)) id = parsedId;
            if (!root.TryGetProperty("source", out var src) || src.GetString() != "gcl-web")
            {
                Reply(id, false, null, "Invalid message source");
                return;
            }
            if (root.TryGetProperty("action", out var actionEl)) action = actionEl.GetString() ?? "";
            if (root.TryGetProperty("payload", out var payload) && payload.ValueKind == JsonValueKind.Object)
            {
                if (payload.TryGetProperty("sku", out var skuEl))
                    sku = skuEl.GetString() ?? "";
                if (payload.TryGetProperty("token", out var tokenEl))
                    rootPayloadToken = tokenEl.GetString() ?? "";
                if (payload.TryGetProperty("serviceTicket", out var ticketEl))
                    serviceTicket = ticketEl.GetString() ?? "";
                if (payload.TryGetProperty("publisherUserId", out var pubUserEl))
                    publisherUserId = pubUserEl.GetString() ?? "";
            }
        }
        catch
        {
            if (id > 0) Reply(id, false, null, "Invalid message");
            return;
        }

        try
        {
            object result = action switch
            {
                "available" => await HandleAvailableAsync(),
                "purchase" => await HandlePurchaseAsync(sku),
                "fulfill" => await HandleFulfillAsync(
                    (rootPayloadToken ?? "")),
                "collectionsKey" => await HandleCollectionsKeyAsync(serviceTicket, publisherUserId),
                "restore" => await HandleRestoreAsync(),
                "rate" => await HandleRateAsync(),
                _ => throw new InvalidOperationException(NativeText.T(_locale, "unknown_action") + action),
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

    /// <summary>检查并强制安装 Store 标记为 Mandatory 的更新；返回 false 表示应用应退出。</summary>
    private async Task<bool> EnsureMandatoryUpdateAsync(StoreContext ctx)
    {
        while (true)
        {
            IReadOnlyList<StorePackageUpdate> updates;
            try
            {
                updates = await ctx.GetAppAndOptionalStorePackageUpdatesAsync();
            }
            catch
            {
                // 商店暂时不可用/离线时不阻塞启动；有更新时下一次启动仍会检查。
                return true;
            }
            var mandatory = updates == null
                ? new List<StorePackageUpdate>()
                : updates.Where(u => u != null && u.Mandatory).ToList();
            if (mandatory.Count == 0) return true;
            using var dlg = new MandatoryUpdateDialog(_locale, ctx, mandatory);
            var result = dlg.ShowDialog(this);
            if (result == DialogResult.Retry) continue;
            return false;
        }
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
        if (ctx == null) return new { ok = false, error = _storeError ?? NativeText.T(_locale, "native_store_unavailable") };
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
            return new { ok = false, status = "InvalidSku", error = NativeText.T(_locale, "unknown_product") };
        var ctx = GetStore();
        if (ctx == null) return new { ok = false, status = "Unavailable", error = _storeError ?? NativeText.T(_locale, "native_store_unavailable") };
        try
        {
            if (!string.Equals(sku, "gcl_boost", StringComparison.OrdinalIgnoreCase))
            {
                var ownedNow = await GetOwnedSubscriptionSkusAsync(ctx);
                if (ownedNow.Contains(sku))
                {
                    return new { ok = false, status = "AlreadyPurchased",
                                 alreadyOwned = true, owned = true, error = NativeText.T(_locale, "subscription_owned") };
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
                // 易耗品不要在这里立刻履约：先交凭证给后端入账，入账成功后再由网页调用 fulfill。
                // 订阅商品不需要 ReportConsumableFulfillment。
                var isBoost = string.Equals(sku, "gcl_boost", StringComparison.OrdinalIgnoreCase);
                var token = "native-store:" + storeId + ":" + Guid.NewGuid().ToString("N");
                return new { ok = true, status, token, fulfilled = !isBoost,
                             needsFulfill = isBoost, error = "" };
            }
            if (res.Status == StorePurchaseStatus.AlreadyPurchased || LooksAlreadyOwnedText(extText))
                return new { ok = false, status = "AlreadyPurchased", alreadyOwned = true, error = NativeText.T(_locale, "product_owned") };
            // 带 ExtendedError 的 NotPurchased 是商店服务端失败，不能伪装成“用户取消”
            if (res.Status == StorePurchaseStatus.NotPurchased && ext == null)
                return new { ok = false, status, canceled = true, error = NativeText.T(_locale, "purchase_canceled") };
            var err = extText.Length > 0 ? ("Microsoft Store " + status + " (" + extText + ")") : ("Microsoft Store " + status);
            return new { ok = false, status, error = err, hresult = ext != null ? "0x" + ((uint)ext.HResult).ToString("X8") : "" };
        }
        catch (Exception ex)
        {
            if (LooksAlreadyOwnedText(ex.Message))
                return new { ok = false, status = "AlreadyPurchased", alreadyOwned = true, error = NativeText.T(_locale, "product_owned") };
            return new { ok = false, status = "Exception", error = ex.Message };
        }
    }

    private async Task<object> HandleCollectionsKeyAsync(string serviceTicket, string publisherUserId)
    {
        if (string.IsNullOrWhiteSpace(serviceTicket))
            return new { ok = false, error = "Missing service ticket" };
        var ctx = GetStore();
        if (ctx == null) return new { ok = false, error = _storeError ?? NativeText.T(_locale, "native_store_unavailable") };
        try
        {
            var key = await ctx.GetCustomerCollectionsIdAsync(
                serviceTicket, string.IsNullOrWhiteSpace(publisherUserId) ? "gcl-user" : publisherUserId);
            if (string.IsNullOrWhiteSpace(key))
                return new { ok = false, error = "Microsoft Store returned an empty collections key. Ensure the app is signed in to Microsoft Store and linked to the Entra app." };
            return new { ok = true, key };
        }
        catch (Exception ex)
        {
            return new { ok = false, error = ex.Message };
        }
    }

    private async Task<object> HandleFulfillAsync(string token)
    {
        // token 格式：native-store:{storeId}:{guid}，guid 同时作为幂等 trackingId
        var parts = (token ?? "").Split(':');
        if (parts.Length != 3 || parts[0] != "native-store" ||
            !StoreIdBySku.ContainsValue(parts[1]) ||
            string.IsNullOrWhiteSpace(parts[2]) || parts[1] != "9P8RSXV8TR0V")
            return new { ok = false, error = NativeText.T(_locale, "unknown_product") };
        if (!Guid.TryParseExact(parts[2], "N", out var trackingId))
            return new { ok = false, error = NativeText.T(_locale, "native_op_failed") };
        var ctx = GetStore();
        if (ctx == null) return new { ok = false, error = _storeError ?? NativeText.T(_locale, "native_store_unavailable") };
        string? fulfillErr = null;
        for (var attempt = 0; attempt < 3; attempt++)
        {
            try
            {
                var fr = await ctx.ReportConsumableFulfillmentAsync(parts[1], 1, trackingId);
                if (fr.ExtendedError == null && fr.Status == StoreConsumableStatus.Succeeded)
                    return new { ok = true, fulfilled = true, status = fr.Status.ToString() };
                fulfillErr = fr.ExtendedError != null
                    ? fr.ExtendedError.Message
                    : ("StoreConsumableStatus=" + fr.Status);
            }
            catch (Exception ex)
            {
                fulfillErr = ex.Message;
            }
            await Task.Delay(350 * (attempt + 1));
        }
        return new { ok = false, fulfilled = false, error = fulfillErr ?? NativeText.T(_locale, "native_op_failed") };
    }

    private async Task<object> HandleRateAsync()
    {
        var ctx = GetStore();
        if (ctx == null) return new { ok = false, error = _storeError ?? NativeText.T(_locale, "native_store_unavailable") };
        try
        {
            var res = await ctx.RequestRateAndReviewAppAsync();
            if (res.ExtendedError != null)
                return new { ok = false, error = res.ExtendedError.Message };
            return new { ok = true, status = res.Status.ToString() };
        }
        catch (Exception ex)
        {
            return new { ok = false, error = ex.Message };
        }
    }

    private async Task<object> HandleRestoreAsync()
    {
        var ctx = GetStore();
        if (ctx == null) return new { ok = false, error = _storeError ?? NativeText.T(_locale, "native_store_unavailable") };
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
        if (IsInternalNavigation(uri))
        {
            OpenInternalPopup(uri);
            return;
        }
        // 只有普通 HTTP(S) 外链才交给系统浏览器；file:/ms-*/自定义协议一律忽略
        if (!IsSafeExternalHttp(uri)) return;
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
            if (uri.IndexOf("lang=", StringComparison.OrdinalIgnoreCase) < 0)
            {
                uri += (uri.Contains("?") ? "&" : "?") + "lang=" + Uri.EscapeDataString(_locale);
            }
            var win = new Form
            {
                Text = NativeText.T(_locale, "app_title"),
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
                Title = NativeText.T(_locale, "save_file"),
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

/// <summary>强制更新对话框：下载安装期间不可关闭；失败只能重试或退出应用。</summary>
internal sealed class MandatoryUpdateDialog : Form
{
    private readonly string _locale;
    private readonly StoreContext _ctx;
    private readonly IReadOnlyList<StorePackageUpdate> _updates;
    private readonly Label _label;
    private readonly ProgressBar _bar;
    private readonly Button _retry;
    private readonly Button _exit;
    private bool _running;
    private bool _allowClose;

    private string T(string key) => NativeText.T(_locale, key);

    public MandatoryUpdateDialog(string locale, StoreContext ctx, IReadOnlyList<StorePackageUpdate> updates)
    {
        _locale = NativeText.NormalizeLocale(locale);
        _ctx = ctx;
        _updates = updates;
        Text = T("update_required_title");
        ClientSize = new Size(460, 168);
        StartPosition = FormStartPosition.CenterParent;
        FormBorderStyle = FormBorderStyle.FixedDialog;
        MaximizeBox = false;
        MinimizeBox = false;
        ControlBox = false;
        ShowInTaskbar = false;
        BackColor = Color.White;

        _label = new Label
        {
            Location = new Point(20, 18),
            Size = new Size(420, 64),
            Font = new Font("Segoe UI", 10F),
            Text = T("update_required_body"),
        };
        _bar = new ProgressBar
        {
            Location = new Point(20, 92),
            Size = new Size(420, 18),
            Style = ProgressBarStyle.Marquee,
            MarqueeAnimationSpeed = 30,
        };
        _retry = new Button
        {
            Text = T("retry"),
            Location = new Point(246, 122),
            Size = new Size(96, 30),
            Visible = false,
        };
        _exit = new Button
        {
            Text = T("exit"),
            Location = new Point(350, 122),
            Size = new Size(90, 30),
            Visible = false,
        };
        Controls.AddRange(new Control[] { _label, _bar, _retry, _exit });
        _retry.Click += async (_, _) => await RunUpdateAsync();
        _exit.Click += (_, _) => { _allowClose = true; DialogResult = DialogResult.Cancel; Close(); };
        Shown += async (_, _) => await RunUpdateAsync();
        FormClosing += (_, e) =>
        {
            if (!_allowClose) e.Cancel = true;
        };
    }

    private void ShowError(string? detail)
    {
        _bar.Visible = false;
        _label.Text = T("update_failed_body")
            + (string.IsNullOrWhiteSpace(detail) ? "" : "\n" + detail);
        _retry.Visible = true;
        _exit.Visible = true;
    }

    private async Task RunUpdateAsync()
    {
        if (_running) return;
        _running = true;
        _retry.Visible = false;
        _exit.Visible = false;
        _bar.Visible = true;
        _bar.Style = ProgressBarStyle.Marquee;
        _bar.MarqueeAnimationSpeed = 30;
        _label.Text = T("update_required_body");
        try
        {
            var result = await _ctx.RequestDownloadAndInstallStorePackageUpdatesAsync(_updates);
            if (result != null && result.OverallState == StorePackageUpdateState.Completed)
            {
                _bar.Style = ProgressBarStyle.Continuous;
                _bar.MarqueeAnimationSpeed = 0;
                _bar.Value = 100;
                _allowClose = true;
                MessageBox.Show(this,
                    T("update_complete_body"),
                    T("update_complete_title"),
                    MessageBoxButtons.OK, MessageBoxIcon.Information);
                DialogResult = DialogResult.OK;
                Close();
            }
            else
            {
                ShowError(result != null ? result.OverallState.ToString() : "Unknown state");
            }
        }
        catch (Exception ex)
        {
            ShowError(ex.Message);
        }
        finally
        {
            _running = false;
        }
    }
}
