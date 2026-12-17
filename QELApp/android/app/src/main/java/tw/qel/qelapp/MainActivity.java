package tw.qel.qelapp;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * 量子工程平台 Android 版：內嵌 Hub 的網頁（手機版頁面），跟桌面版一樣走 http 的兩條通道
 * （實驗室內網優先、連不到走 VPN，斷線自動換），登入一次 Hub 與論文庫都登入，Hub 的通知用系統通知顯示，
 * 有新版從 Hub 下載安裝。
 */
public class MainActivity extends Activity {
    /** 選單：{代號, 名稱, 路徑, 只有站長, 分組}。路徑 @paperlib = 論文庫。分組跟桌面版的左側選單一樣。 */
    static final String[][] SECTIONS = {
            {"live", "量測查看", "/m", "", "量測"},
            {"magnet", "電磁鐵", "/magnet", "", "量測"},
            {"setup", "量測設置", "/setup", "", "量測"},
            {"data", "數據查看", "/m/data", "", "數據與論文"},
            {"notebook", "實驗記錄", "/notebook", "", "數據與論文"},
            {"papers", "論文庫", "@paperlib", "", "數據與論文"},
            {"network", "網路用量", "/network", "", "網路與授權"},
            {"licenses", "HFSS 授權", "/licenses", "", "網路與授權"},
            {"printer", "3D 列印", "/printer", "", "網路與授權"},
            {"notify", "通知", "/notify", "", "平台"},
            {"website", "網站", "/website", "", "平台"},
            {"home", "模塊下載", "/portal#/", "", "平台"},
            {"versions", "版本紀錄", "/versions", "", "平台"},
            {"console", "控制台", "/portal#/console", "owner", "平台"},
            {"admin", "帳號與權限", "/portal#/admin", "owner", "平台"},
    };
    static final int CHECK_MS = 10_000, FEED_MS = 8_000, UPDATE_MS = 60 * 60_000;
    static final int REQ_FILE = 11, REQ_NOTIFY = 12;

    Store store;
    // 0.3.4：整個 App 共用、不跟著畫面關掉（畫面被系統重建時，還在跑的登入、連線檢查不會丟到已關掉的執行緒池而當掉）
    static final ExecutorService BG = Executors.newCachedThreadPool();
    final ExecutorService bg = BG;
    final Handler ui = new Handler(Looper.getMainLooper());
    WebView web;
    TextView title, status;
    ProgressBar bar;
    FrameLayout body;
    View loginView;
    String base = "";
    String section = "live";
    int fails = 0;
    boolean resumed = false, polling = false;
    ValueCallback<Uri[]> fileCb;
    long updateDl = -1;
    String pendingUrl = null;
    boolean dark;
    int fg, muted, bgc, line;
    String autoUser = null, autoPw = null;      // 只有 debug 版（CI 模擬器測試）：啟動時直接登入

    // ------------------------------------------------------------------ 畫面
    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        store = new Store(this);
        dark = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
        fg = dark ? 0xffe9ecef : 0xff1c1f24;
        muted = dark ? 0xff8b939d : 0xff6b7280;
        bgc = dark ? 0xff0e1116 : 0xfff3f4f6;
        line = dark ? 0xff2a313b : 0xffe2e5e9;
        getWindow().setStatusBarColor(dark ? 0xff151a21 : 0xffffffff);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_DRAWS_SYSTEM_BAR_BACKGROUNDS);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(bgc);
        root.setFitsSystemWindows(true);

        LinearLayout top = new LinearLayout(this);
        top.setOrientation(LinearLayout.HORIZONTAL);
        top.setGravity(Gravity.CENTER_VERTICAL);
        top.setBackgroundColor(dark ? 0xff151a21 : 0xffffffff);
        top.setPadding(dp(4), dp(4), dp(10), dp(4));
        TextView menu = button("☰", 22);
        menu.setOnClickListener(v -> openDrawer());
        top.addView(menu, new LinearLayout.LayoutParams(dp(48), dp(48)));
        title = new TextView(this);
        title.setTextColor(fg);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setSingleLine(true);
        title.setText("量子工程平台");
        top.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        TextView back = button("‹", 26);
        back.setOnClickListener(v -> { if (web.canGoBack()) web.goBack(); });
        top.addView(back, new LinearLayout.LayoutParams(dp(40), dp(48)));
        TextView reload = button("⟳", 20);
        reload.setOnClickListener(v -> web.reload());
        top.addView(reload, new LinearLayout.LayoutParams(dp(40), dp(48)));
        status = new TextView(this);
        status.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
        status.setTextColor(muted);
        status.setPadding(dp(6), 0, 0, 0);
        status.setOnClickListener(v -> showChannels());
        top.addView(status);
        root.addView(top);

        bar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        bar.setMax(100);
        bar.setVisibility(View.INVISIBLE);
        root.addView(bar, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(3)));

        body = new FrameLayout(this);
        web = new WebView(this);
        setupWeb();
        body.addView(web);
        root.addView(body, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        FrameLayout frame = new FrameLayout(this);
        frame.addView(root);
        drawer = buildDrawerShell();
        frame.addView(drawer);
        setContentView(frame);

        Notifier.ensureChannel(this);
        registerDownloads();
        Intent it = getIntent();
        if (BuildConfig.DEBUG && it != null && it.hasExtra("lan")) {      // CI：測試用的 Hub 位址與帳號
            String lan = it.getStringExtra("lan"), vpn = it.getStringExtra("vpn");
            store.p.edit().putString("lan", lan).putString("vpn", vpn == null ? lan : vpn).apply();
            autoUser = it.getStringExtra("user");
            autoPw = it.getStringExtra("pw");
        }
        handleIntent(it);
        setStatus("偵測連線中…", muted);
        bg.execute(this::start);
    }

    TextView button(String text, int sp) {
        TextView b = new TextView(this);
        b.setText(text);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        b.setTextColor(fg);
        b.setGravity(Gravity.CENTER);
        TypedValue tv = new TypedValue();
        getTheme().resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, tv, true);
        b.setBackgroundResource(tv.resourceId);
        return b;
    }

    /** 背景執行緒做完 → 回到畫面執行緒；畫面已經關掉（被系統重建、返回鍵結束）就不做。 */
    void onUi(Runnable r) {
        ui.post(() -> {
            if (!isFinishing() && !isDestroyed()) r.run();
        });
    }

    int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    void setStatus(String text, int color) {
        onUi(() -> {
            status.setText(text);
            status.setTextColor(color);
        });
    }

    void toast(String t) {
        onUi(() -> Toast.makeText(this, t, Toast.LENGTH_LONG).show());
    }

    // ------------------------------------------------------------------ 網頁
    void setupWeb() {
        WebSettings ws = web.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setDatabaseEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setUserAgentString(ws.getUserAgentString() + " " + Hub.UA);
        ws.setCacheMode(WebSettings.LOAD_DEFAULT);
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);
        web.setBackgroundColor(bgc);
        web.addJavascriptInterface(new Bridge(), "qelAndroid");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri u = req.getUrl();
                String sc = u.getScheme() == null ? "" : u.getScheme();
                if ((sc.equals("http") || sc.equals("https")) && isOurs(u)) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (Exception e) {
                    toast("沒有可以開這個連結的程式");
                }
                return true;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                bar.setVisibility(View.INVISIBLE);
            }

            @Override
            public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) {
                    setStatus("● 連不到", 0xffc92a2a);
                    bg.execute(() -> recheck(true));
                }
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onProgressChanged(WebView view, int p) {
                bar.setVisibility(p < 100 ? View.VISIBLE : View.INVISIBLE);
                bar.setProgress(p);
            }

            @Override
            public void onReceivedTitle(WebView view, String t) {
                String name = sectionName(section);
                title.setText(name.isEmpty() ? (t == null ? "量子工程平台" : t) : name);
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                try {
                    startActivityForResult(params.createIntent(), REQ_FILE);
                } catch (Exception e) {
                    fileCb = null;
                    return false;
                }
                return true;
            }
        });
        web.setDownloadListener((url, ua, cd, mime, len) -> download(url, cd, mime));
    }

    /** 給網頁用：Hub「通知」頁看到這個就設定這台 App 的通知（不用瀏覽器推播）。 */
    final class Bridge {
        @JavascriptInterface
        public String info() {
            try {
                return new JSONObject().put("version", BuildConfig.VERSION_NAME).put("device", store.device())
                        .put("name", Build.MODEL + " Android").put("platform", "android").toString();
            } catch (Exception e) {
                return "{}";
            }
        }
    }

    boolean isOurs(Uri u) {
        String h = u.getHost() == null ? "" : u.getHost();
        for (String c : store.channels()) {
            if (h.equals(Uri.parse(c).getHost())) return true;
        }
        String pl = store.paperlib();
        return !pl.isEmpty() && h.equals(Uri.parse(pl).getHost());
    }

    String sectionName(String key) {
        for (String[] s : SECTIONS) if (s[0].equals(key)) return s[1];
        return "";
    }

    String sectionOf(String path) {
        if (path == null) return "";
        if (path.startsWith("/m/data") || path.equals("/data")) return "data";
        if (path.equals("/m") || path.equals("/live")) return "live";
        for (String[] s : SECTIONS) {
            String p = s[2].split("#")[0];
            if (!p.startsWith("@") && !p.equals("/portal") && path.equals(p)) return s[0];
        }
        return "";
    }

    /** 論文庫的網址換成目前通道的主機（session 在兩個主機都設了）。 */
    String paperlibHere() {
        String pl = store.paperlib();
        if (pl.isEmpty() || base.isEmpty()) return pl;
        Uri p = Uri.parse(pl), b = Uri.parse(base);
        return p.buildUpon().encodedAuthority(b.getHost() + (p.getPort() > 0 ? ":" + p.getPort() : "")).build().toString();
    }

    void open(String key) {
        for (String[] s : SECTIONS) {
            if (!s[0].equals(key)) continue;
            section = key;
            title.setText(s[1]);
            store.p.edit().putString("section", key).apply();
            if (s[2].equals("@paperlib")) {
                String pl = paperlibHere();
                if (pl.isEmpty()) toast("Hub 沒有設定論文庫");
                else web.loadUrl(pl);
            } else {
                web.loadUrl(base + s[2]);
            }
            return;
        }
    }

    void openPath(String path) {
        String key = sectionOf(path.split("#")[0]);
        if (!key.isEmpty()) {
            section = key;
            title.setText(sectionName(key));
        }
        web.loadUrl(base + path);
    }

    // ---- 側邊選單（分組，像桌面版的左側選單）----
    FrameLayout drawer;
    LinearLayout drawerPanel, drawerList;
    View scrim;
    boolean drawerOpen = false;

    int cardColor() { return dark ? 0xff151a21 : 0xffffffff; }

    int accent() { return dark ? 0xff4dabf7 : 0xff1971c2; }

    FrameLayout buildDrawerShell() {
        FrameLayout d = new FrameLayout(this);
        d.setVisibility(View.GONE);
        scrim = new View(this);
        scrim.setBackgroundColor(0x88000000);
        scrim.setOnClickListener(v -> closeDrawer());
        d.addView(scrim, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        drawerPanel = new LinearLayout(this);
        drawerPanel.setOrientation(LinearLayout.VERTICAL);
        drawerPanel.setBackgroundColor(cardColor());
        drawerPanel.setElevation(dp(16));
        drawerPanel.setFitsSystemWindows(true);
        drawerPanel.setClickable(true);
        ScrollView sv = new ScrollView(this);
        drawerList = new LinearLayout(this);
        drawerList.setOrientation(LinearLayout.VERTICAL);
        drawerList.setPadding(0, dp(8), 0, dp(16));
        sv.addView(drawerList);
        drawerPanel.addView(sv, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        int w = Math.min(dp(300), (int) (getResources().getDisplayMetrics().widthPixels * 0.82f));
        d.addView(drawerPanel, new FrameLayout.LayoutParams(w, ViewGroup.LayoutParams.MATCH_PARENT, Gravity.START));
        return d;
    }

    void openDrawer() {
        if (store.token().isEmpty() || drawerOpen) return;
        fillDrawer();
        drawerOpen = true;
        drawer.setVisibility(View.VISIBLE);
        drawer.bringToFront();
        scrim.setAlpha(0f);
        scrim.animate().alpha(1f).setDuration(180).start();
        drawerPanel.setTranslationX(-drawerPanel.getLayoutParams().width);
        drawerPanel.animate().translationX(0).setDuration(200).start();
    }

    void closeDrawer() {
        if (!drawerOpen) return;
        drawerOpen = false;
        scrim.animate().alpha(0f).setDuration(160).start();
        drawerPanel.animate().translationX(-drawerPanel.getWidth()).setDuration(180)
                .withEndAction(() -> drawer.setVisibility(View.GONE)).start();
    }

    TextView drawerText(String text, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        if (bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setSingleLine(true);
        return t;
    }

    void drawerItem(String text, boolean selected, Runnable action) {
        TextView t = drawerText(text, 15, selected ? accent() : fg, selected);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setPadding(dp(16), 0, dp(16), 0);
        android.graphics.drawable.GradientDrawable bgd = new android.graphics.drawable.GradientDrawable();
        bgd.setCornerRadius(dp(10));
        bgd.setColor(selected ? (dark ? 0x334dabf7 : 0x1a1971c2) : 0x00000000);
        t.setBackground(bgd);
        t.setOnClickListener(v -> {
            closeDrawer();
            ui.postDelayed(action, 120);
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(44));
        lp.setMargins(dp(10), dp(1), dp(10), dp(1));
        drawerList.addView(t, lp);
    }

    void drawerHeader(String text) {
        TextView h = drawerText(text, 12, muted, true);
        h.setPadding(dp(26), dp(14), dp(16), dp(4));
        drawerList.addView(h);
    }

    void drawerLine() {
        View v = new View(this);
        v.setBackgroundColor(line);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 1);
        lp.setMargins(dp(16), dp(12), dp(16), dp(4));
        drawerList.addView(v, lp);
    }

    void fillDrawer() {
        drawerList.removeAllViews();
        // 頂端：程式名稱＋帳號＋連線
        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.VERTICAL);
        head.setPadding(dp(26), dp(12), dp(16), dp(6));
        head.addView(drawerText("量子工程平台", 19, fg, true));
        JSONObject u = store.user();
        String name = u.optString("display_name", "");
        if (name.isEmpty()) name = store.username();
        String tag = store.owner() && !name.contains("站長") ? "（站長）" : "";
        head.addView(drawerText(name + tag + "　·　" + shortName(base)
                + "　·　" + BuildConfig.VERSION_NAME, 13, muted, false));
        drawerList.addView(head);
        // 0.3.5：記住的其他帳號，點一下就切換
        String cur = store.username();
        for (JSONObject a : store.accounts()) {
            final String un = a.optString("username");
            if (un.equals(cur)) continue;
            String dn = a.optString("display_name", "");
            drawerItem("↺ " + (dn.isEmpty() ? un : dn + "（" + un + "）") + (a.optBoolean("owner") ? "　站長" : ""), false,
                    () -> switchAccount(un));
        }
        drawerItem("＋ 新增帳號", false, () -> showLogin("登入另一個帳號（目前的帳號會記住，之後可以直接切回來）", true));
        drawerLine();
        boolean owner = store.owner();
        String group = "";
        for (String[] sct : SECTIONS) {
            if (sct[3].equals("owner") && !owner) continue;
            if (!sct[4].equals(group)) {
                group = sct[4];
                drawerHeader(group);
            }
            final String key = sct[0];
            drawerItem(sct[1], key.equals(section), () -> open(key));
        }
        drawerLine();
        drawerItem("通道與位址", false, this::showChannels);
        drawerItem("檢查更新", false, () -> bg.execute(() -> checkUpdate(true)));
        drawerItem("登出（" + store.username() + "）", false, this::confirmLogout);
    }

    void about() {
        new AlertDialog.Builder(this).setTitle("量子工程平台")
                .setMessage("Android 版 " + BuildConfig.VERSION_NAME + "\n目前連線：" + Store.channelName(base, store) + "（" + base + "）\n"
                        + "Hub 與論文庫的手機版；關掉 App 時每 15 分鐘檢查一次通知。")
                .setPositiveButton("確定", null).show();
    }

    // ------------------------------------------------------------------ 通道
    void start() {
        String b = probe();
        if (b == null) {
            onUi(() -> showOffline());
            return;
        }
        setBase(b);
        if (store.token().isEmpty() && autoUser != null) {
            String err = doLogin(autoUser, autoPw, "");
            autoUser = null;
            if (err == null) {
                onUi(this::afterLogin);
                return;
            }
        }
        if (store.token().isEmpty()) {
            onUi(() -> showLogin(""));
            return;
        }
        try {
            JSONObject me = Hub.me(base, store.token());
            store.p.edit().putString("user", me.optJSONObject("user") != null ? me.optJSONObject("user").toString()
                    : store.user().toString()).apply();
            String pl = me.optString("paperlib_url", "");
            if (!pl.isEmpty()) store.p.edit().putString("paperlib", pl).apply();
            onUi(this::afterLogin);
        } catch (Hub.HubException e) {
            if (e.code == 401 || e.code == 403) {
                store.clearLogin();
                onUi(() -> showLogin("登入已過期，請重新登入"));
            } else {
                onUi(this::afterLogin);
            }
        } catch (IOException e) {
            onUi(this::afterLogin);
        }
    }

    /** 依序試：實驗室內網、VPN → 第一個連得到的；都不行 → null。 */
    String probe() {
        for (String c : store.channels()) {
            for (int t = 0; t < 2; t++) {
                try {
                    long ms = Hub.ping(c, 3000);
                    setStatus("● " + shortName(c) + " " + ms + "ms", 0xff2f9e44);
                    return c;
                } catch (IOException ignored) {
                }
            }
        }
        return null;
    }

    /** 上方狀態用的短名稱（標題才放得下）。 */
    String shortName(String b) {
        return Hub.trim(b).equals(Hub.trim(store.lan())) ? "內網" : "VPN";
    }

    void setBase(String b) {
        base = Hub.trim(b);
        store.setBase(base);
    }

    /** 每 10 秒：目前的通道還在嗎？連續 2 次不行 → 換。force = 網頁載入失敗時馬上重找。 */
    void recheck(boolean force) {
        if (base.isEmpty()) {
            String b = probe();
            if (b != null) {
                setBase(b);
                onUi(() -> { if (store.token().isEmpty()) showLogin(""); else afterLogin(); });
            }
            return;
        }
        try {
            long ms = Hub.ping(base, 3000);
            fails = 0;
            setStatus("● " + shortName(base) + " " + ms + "ms", 0xff2f9e44);
            if (force) return;
            String lan = Hub.trim(store.lan());
            if (!base.equals(lan)) {                         // 在 VPN 上、內網又連得到 → 換回內網
                try {
                    Hub.ping(lan, 2000);
                    switchTo(lan);
                } catch (IOException ignored) {
                }
            }
        } catch (IOException e) {
            fails++;
            if (fails < 2 && !force) return;
            String b = probe();
            if (b == null) {
                setStatus("● 連不到 Hub", 0xffc92a2a);
            } else if (!b.equals(base)) {
                switchTo(b);
            }
        }
    }

    void switchTo(String b) {
        String old = base;
        setBase(b);
        fails = 0;
        setStatus("● " + shortName(b), 0xff2f9e44);
        onUi(() -> {
            setCookies();
            String cur = web.getUrl();
            if (cur != null && !old.isEmpty() && cur.startsWith(old)) web.loadUrl(base + cur.substring(old.length()));
            else if (cur != null && cur.startsWith(Hub.trim(store.paperlib()))) web.loadUrl(paperlibHere());
            else web.reload();
            toast("改走" + Store.channelName(b, store));
        });
    }

    void showChannels() {
        LinearLayout f = form();
        EditText lan = field(f, "實驗室內網位址", store.lan(), false);
        EditText vpn = field(f, "VPN 位址", store.vpn(), false);
        new AlertDialog.Builder(this).setTitle("通道（內網優先，連不到走 VPN）").setView(f)
                .setPositiveButton("存", (d, w) -> {
                    store.p.edit().putString("lan", fix(lan.getText().toString(), Store.LAN))
                            .putString("vpn", fix(vpn.getText().toString(), Store.VPN)).apply();
                    base = "";
                    bg.execute(() -> recheck(true));
                })
                .setNeutralButton("恢復預設", (d, w) -> {
                    store.p.edit().remove("lan").remove("vpn").apply();
                    base = "";
                    bg.execute(() -> recheck(true));
                })
                .setNegativeButton("取消", null).show();
    }

    static String fix(String u, String def) {
        u = Hub.trim(u);
        if (u.isEmpty()) return def;
        return u.contains("://") ? u : "http://" + u;
    }

    void showOffline() {
        body.removeAllViews();
        LinearLayout f = form();
        TextView t = new TextView(this);
        t.setText("連不到 Hub\n\n要連在實驗室的網路（Wi-Fi），或在外面開著 VPN（Tailscale）。\n內網 " + store.lan() + "\nVPN " + store.vpn());
        t.setTextColor(fg);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        f.addView(t);
        Button retry = new Button(this);
        retry.setText("重新連線");
        retry.setOnClickListener(v -> {
            setStatus("偵測連線中…", muted);
            body.removeAllViews();
            body.addView(web);
            bg.execute(this::start);
        });
        f.addView(retry);
        Button ch = new Button(this);
        ch.setText("改位址…");
        ch.setOnClickListener(v -> showChannels());
        f.addView(ch);
        body.addView(wrap(f));
        setStatus("● 連不到 Hub", 0xffc92a2a);
        ui.postDelayed(() -> {
            if (base.isEmpty() && resumed) bg.execute(() -> {
                String b = probe();
                if (b != null) {
                    setBase(b);
                    onUi(() -> {
                        body.removeAllViews();
                        body.addView(web);
                        bg.execute(this::start);
                    });
                }
            });
        }, CHECK_MS);
    }

    // ------------------------------------------------------------------ 登入
    LinearLayout form() {
        LinearLayout f = new LinearLayout(this);
        f.setOrientation(LinearLayout.VERTICAL);
        f.setPadding(dp(24), dp(20), dp(24), dp(20));
        return f;
    }

    View wrap(View v) {
        ScrollView sv = new ScrollView(this);
        sv.addView(v);
        return sv;
    }

    EditText field(LinearLayout f, String label, String value, boolean password) {
        TextView l = new TextView(this);
        l.setText(label);
        l.setTextColor(muted);
        l.setPadding(0, dp(10), 0, 0);
        f.addView(l);
        EditText e = new EditText(this);
        e.setText(value);
        e.setSingleLine(true);
        e.setTextColor(fg);
        e.setInputType(password ? InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
                : InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        f.addView(e);
        return e;
    }

    void showLogin(String message) {
        showLogin(message, false);
    }

    void showLogin(String message, boolean blank) {
        body.removeAllViews();
        LinearLayout f = form();
        TextView h = new TextView(this);
        h.setText("量子工程平台");
        h.setTextSize(TypedValue.COMPLEX_UNIT_SP, 22);
        h.setTypeface(Typeface.DEFAULT_BOLD);
        h.setTextColor(fg);
        f.addView(h);
        TextView sub = new TextView(this);
        sub.setText("用論文庫的帳號登入");
        sub.setTextColor(muted);
        f.addView(sub);
        TextView msg = new TextView(this);
        msg.setTextColor(0xffc92a2a);
        msg.setText(message);
        msg.setPadding(0, dp(8), 0, 0);
        f.addView(msg);
        EditText user = field(f, "帳號", blank ? "" : store.username(), false);
        if (blank && !store.token().isEmpty()) {              // 新增帳號時可以取消、回到原本的帳號
            Button cancel = new Button(this);
            cancel.setText("取消");
            cancel.setOnClickListener(v -> afterLogin());
            f.addView(cancel, 0);
        }
        EditText pw = field(f, "密碼", "", true);
        EditText code = field(f, "兩步驟驗證碼（有開的才要）", "", false);
        code.setInputType(InputType.TYPE_CLASS_NUMBER);
        Button go = new Button(this);
        go.setText("登入");
        f.addView(go);
        go.setOnClickListener(v -> {
            String u = user.getText().toString().trim(), p = pw.getText().toString(), c = code.getText().toString().trim();
            if (u.isEmpty() || p.isEmpty()) {
                msg.setText("請輸入帳號和密碼");
                return;
            }
            go.setEnabled(false);
            msg.setTextColor(muted);
            msg.setText("登入中…");
            bg.execute(() -> {
                String err = doLogin(u, p, c);
                onUi(() -> {
                    go.setEnabled(true);
                    if (err == null) {
                        afterLogin();
                    } else {
                        msg.setTextColor(0xffc92a2a);
                        msg.setText(err);
                    }
                });
            });
        });
        loginView = wrap(f);
        body.addView(loginView);
        title.setText("登入");
    }

    /** 登入 Hub（必要）與論文庫（失敗不影響）→ null = 成功，否則錯誤訊息。 */
    String doLogin(String user, String pw, String code) {
        if (base.isEmpty()) {
            String b = probe();
            if (b == null) return "連不到 Hub（實驗室網路或 VPN）";
            setBase(b);
        }
        try {
            JSONObject r = Hub.login(base, user, pw, code);
            String token = r.optString("token");
            JSONObject me = Hub.me(base, token);
            JSONObject u = me.optJSONObject("user");
            if (u == null) u = r.optJSONObject("user");
            if (u == null) u = new JSONObject();
            String pl = me.optString("paperlib_url", r.optString("paperlib_url", ""));
            String sess = "";
            if (!pl.isEmpty()) {
                try {
                    sess = Hub.paperlibLogin(pl, user, pw, code);
                } catch (IOException e) {
                    toast("論文庫沒有自動登入（" + e.getMessage() + "）：在論文庫頁面再登入一次");
                }
            }
            store.saveLogin(user, token, u, pl, sess);
            return null;
        } catch (Hub.HubException e) {
            if ("need_2fa".equals(e.getMessage())) return "這個帳號開了兩步驟驗證：請填驗證碼再按登入";
            return e.code == 0 ? "連不到 Hub：" + e.getMessage() : e.getMessage();
        } catch (IOException e) {
            return "連不到 Hub：" + e.getMessage();
        }
    }

    void setCookies() {
        CookieManager cm = CookieManager.getInstance();
        String tok = store.token();
        for (String c : store.channels()) cm.setCookie(c, "labhub_token=" + tok + "; Path=/; Max-Age=2592000");
        String sess = store.plSession(), pl = store.paperlib();
        if (!sess.isEmpty() && !pl.isEmpty()) {
            Uri p = Uri.parse(pl);
            List<String> hosts = new ArrayList<>();
            hosts.add(pl);
            for (String c : store.channels()) {
                hosts.add(p.buildUpon().encodedAuthority(Uri.parse(c).getHost() + (p.getPort() > 0 ? ":" + p.getPort() : ""))
                        .build().toString());
            }
            for (String h : hosts) cm.setCookie(h, "plsession=" + sess + "; Path=/; Max-Age=604800");
        }
        cm.flush();
    }

    void afterLogin() {
        loginView = null;
        body.removeAllViews();
        body.addView(web);
        setCookies();
        if (pendingUrl != null) {
            openPath(pendingUrl);
            pendingUrl = null;
        } else {
            String last = store.p.getString("section", "live");
            boolean ok = false;
            for (String[] s : SECTIONS) if (s[0].equals(last) && (!s[3].equals("owner") || store.owner())) ok = true;
            open(ok ? last : "live");
        }
        askNotifyPermission();
        bg.execute(this::setupNotify);
        FeedJob.schedule(this);
        startTimers();
        ui.postDelayed(() -> bg.execute(() -> checkUpdate(false)), 4000);
    }

    /** 0.3.5：換成記住的另一個帳號：先確認那個帳號的登入還有效，再換 cookie、重新載入。 */
    void switchAccount(String username) {
        JSONObject a = store.accountsJson().optJSONObject(username);
        if (a == null) return;
        final String tok = a.optString("token");
        setStatus("切換帳號中…", muted);
        bg.execute(() -> {
            int code = 200;
            JSONObject me = null;
            try {
                me = Hub.me(base, tok);
            } catch (Hub.HubException e) {
                code = e.code;
            } catch (IOException e) {
                code = 0;
            }
            final int c = code;
            final JSONObject m = me;
            onUi(() -> {
                if (c == 401 || c == 403) {
                    store.removeAccount(username);
                    store.p.edit().putString("username", username).apply();
                    showLogin(username + " 的登入已過期，請重新登入");
                    return;
                }
                if (!store.switchTo(username)) return;
                if (m != null && m.optJSONObject("user") != null) store.p.edit().putString("user", m.optJSONObject("user").toString()).apply();
                CookieManager.getInstance().removeAllCookies(null);
                web.clearHistory();
                afterLogin();
                bg.execute(this::setupNotify);
                toast("已切換到 " + (m != null && m.optJSONObject("user") != null
                        ? m.optJSONObject("user").optString("display_name", username) : username));
                bg.execute(() -> recheck(true));
            });
        });
    }

    void confirmLogout() {
        new AlertDialog.Builder(this).setTitle("登出").setMessage("登出 " + store.username() + "？（這支手機不再記住這個帳號）")
                .setPositiveButton("登出", (d, w) -> {
                    String tok = store.token(), b = base;
                    bg.execute(() -> Hub.logout(b, tok));
                    store.clearLogin();
                    CookieManager.getInstance().removeAllCookies(null);
                    web.loadUrl("about:blank");
                    List<JSONObject> rest = store.accounts();
                    if (rest.isEmpty()) {
                        FeedJob.cancel(this);
                        showLogin("");
                    } else {
                        switchAccount(rest.get(0).optString("username"));    // 還有記住的帳號 → 換過去
                    }
                })
                .setNegativeButton("取消", null).show();
    }

    // ------------------------------------------------------------------ 通知
    void askNotifyPermission() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED && !store.p.getBoolean("asked_notify", false)) {
            store.p.edit().putBoolean("asked_notify", true).apply();
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, REQ_NOTIFY);
        }
    }

    /** Hub 上這支手機的通知訂閱（Hub 1.0.60 起）：沒有就建一個（預設開）；舊的 Hub 沒有 → 不收通知。 */
    void setupNotify() {
        try {
            String name = Build.MODEL + " Android";
            JSONObject sub = Hub.notifyDesktop(base, store.token(), store.device(), name, false, null);
            if (sub == null) sub = Hub.notifyDesktop(base, store.token(), store.device(), name, true, Boolean.TRUE);
            if (sub != null && !sub.optString("id").equals(store.sub())) store.setFeed(sub.optString("id"), -1);
        } catch (IOException ignored) {
        }
    }

    final Runnable feedTick = new Runnable() {
        @Override
        public void run() {
            if (resumed && !polling && !base.isEmpty() && !store.token().isEmpty()) {
                polling = true;
                final String b = base;
                bg.execute(() -> {
                    if (store.sub().isEmpty()) setupNotify();
                    Notifier.poll(MainActivity.this, b);
                    polling = false;
                });
            }
            ui.postDelayed(this, FEED_MS);
        }
    };

    final Runnable checkTick = new Runnable() {
        @Override
        public void run() {
            if (resumed && !store.token().isEmpty()) bg.execute(() -> recheck(false));
            ui.postDelayed(this, CHECK_MS);
        }
    };

    final Runnable updateTick = new Runnable() {
        @Override
        public void run() {
            bg.execute(() -> checkUpdate(false));
            ui.postDelayed(this, UPDATE_MS);
        }
    };

    boolean timers = false;

    void startTimers() {
        if (timers) return;
        timers = true;
        ui.postDelayed(feedTick, 2000);
        ui.postDelayed(checkTick, CHECK_MS);
        ui.postDelayed(updateTick, UPDATE_MS);
    }

    // ------------------------------------------------------------------ 更新
    void checkUpdate(boolean manual) {
        if (base.isEmpty()) return;
        try {
            JSONObject r = Hub.watch(base, BuildConfig.VERSION_NAME);
            JSONObject app = r.optJSONObject("app");
            JSONArray dl = app == null ? null : app.optJSONArray("downloads");
            JSONObject best = null;
            for (int i = 0; dl != null && i < dl.length(); i++) {
                JSONObject f = dl.optJSONObject(i);
                if (f != null && "android".equals(f.optString("platform"))
                        && (best == null || Hub.newer(f.optString("version"), best.optString("version")))) best = f;
            }
            if (best != null && Hub.newer(best.optString("version"), BuildConfig.VERSION_NAME)) {
                final JSONObject f = best;
                onUi(() -> offerUpdate(f));
            } else if (manual) {
                toast("已經是最新版（" + BuildConfig.VERSION_NAME + "）");
            }
        } catch (IOException e) {
            if (manual) toast("檢查更新失敗：" + e.getMessage());
        }
    }

    void offerUpdate(JSONObject f) {
        if (isFinishing()) return;
        new AlertDialog.Builder(this).setTitle("有新版 " + f.optString("version"))
                .setMessage("下載並安裝量子工程平台 " + f.optString("version") + "（" + (f.optLong("size") / 1048576) + " MB）？")
                .setPositiveButton("更新", (d, w) -> startUpdate(f))
                .setNegativeButton("之後", null).show();
    }

    void startUpdate(JSONObject f) {
        if (!getPackageManager().canRequestPackageInstalls()) {
            new AlertDialog.Builder(this).setTitle("要允許安裝")
                    .setMessage("第一次更新要允許「量子工程平台」安裝應用程式：在接下來的設定頁打開「允許這個來源」，回來再按一次更新。")
                    .setPositiveButton("去設定", (d, w) -> startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:" + getPackageName()))))
                    .setNegativeButton("取消", null).show();
            return;
        }
        DownloadManager dm = getSystemService(DownloadManager.class);
        String name = f.optString("name", "QELApp.apk");
        DownloadManager.Request req = new DownloadManager.Request(Uri.parse(base + f.optString("url")))
                .setTitle("量子工程平台 " + f.optString("version"))
                .setMimeType("application/vnd.android.package-archive")
                .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
                .setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, name);
        updateDl = dm.enqueue(req);
        toast("下載新版中…（完成後會跳出安裝畫面）");
    }

    final BroadcastReceiver dlDone = new BroadcastReceiver() {
        @Override
        public void onReceive(Context ctx, Intent i) {
            long id = i.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1);
            if (id != updateDl || id < 0) return;
            updateDl = -1;
            DownloadManager dm = getSystemService(DownloadManager.class);
            Uri u = dm.getUriForDownloadedFile(id);
            if (u == null) {
                toast("新版下載失敗");
                return;
            }
            Intent inst = new Intent(Intent.ACTION_VIEW);
            inst.setDataAndType(u, "application/vnd.android.package-archive");
            inst.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            try {
                startActivity(inst);
            } catch (Exception e) {
                toast("沒辦法開啟安裝畫面：到「下載」裡點新版的 APK 安裝");
            }
        }
    };

    void registerDownloads() {
        IntentFilter f = new IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(dlDone, f, Context.RECEIVER_EXPORTED);
        else registerReceiver(dlDone, f);
    }

    /** 網頁裡的下載（數據檔、報告…）→ 系統的「下載」資料夾（帶著登入的 cookie）。 */
    void download(String url, String cd, String mime) {
        try {
            String name = URLUtil.guessFileName(url, cd, mime);
            DownloadManager.Request req = new DownloadManager.Request(Uri.parse(url))
                    .setTitle(name)
                    .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
                    .setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
            String ck = CookieManager.getInstance().getCookie(url);
            if (ck != null) req.addRequestHeader("Cookie", ck);
            req.addRequestHeader("User-Agent", Hub.UA);
            if (mime != null) req.setMimeType(mime);
            getSystemService(DownloadManager.class).enqueue(req);
            toast("下載中：" + name + "（在「下載」裡）");
        } catch (Exception e) {
            toast("沒辦法下載：" + e.getMessage());
        }
    }

    // ------------------------------------------------------------------ 生命週期
    void handleIntent(Intent i) {
        if (BuildConfig.DEBUG && i != null && i.getBooleanExtra("drawer", false)) {   // CI 截圖用
            ui.postDelayed(this::openDrawer, 800);
            return;
        }
        if (BuildConfig.DEBUG && i != null && i.hasExtra("login2")) {                 // CI：再登入一個帳號
            final String u2 = i.getStringExtra("login2"), p2 = i.getStringExtra("pw2");
            bg.execute(() -> {
                String err = doLogin(u2, p2, "");
                onUi(() -> { if (err == null) afterLogin(); else toast(err); });
            });
            return;
        }
        if (BuildConfig.DEBUG && i != null && i.hasExtra("switch")) {                 // CI：切回記住的帳號
            switchAccount(i.getStringExtra("switch"));
            return;
        }
        String url = i == null ? null : i.getStringExtra("url");
        if (url == null || url.isEmpty()) return;
        if (!base.isEmpty() && !store.token().isEmpty() && loginView == null) openPath(url);
        else pendingUrl = url;
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        handleIntent(i);
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        web.onResume();
    }

    @Override
    protected void onPause() {
        resumed = false;
        web.onPause();
        CookieManager.getInstance().flush();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        try {
            unregisterReceiver(dlDone);
        } catch (Exception ignored) {
        }
        ui.removeCallbacksAndMessages(null);
        web.destroy();
        super.onDestroy();
    }

    @Override
    public void onBackPressed() {
        if (drawerOpen) closeDrawer();
        else if (web.getParent() != null && web.canGoBack()) web.goBack();
        else moveTaskToBack(true);
    }

    @Override
    protected void onActivityResult(int req, int res, Intent data) {
        super.onActivityResult(req, res, data);
        if (req == REQ_FILE && fileCb != null) {
            fileCb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res, data));
            fileCb = null;
        }
    }
}
