package tw.qel.qelapp;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.Proxy;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** 跟 Hub / 論文庫講話（http，不經系統 Proxy；跟桌面版 qelapp/hub.py 同一套 API）。 */
final class Hub {
    static final String UA = "QELApp-Android/" + BuildConfig.VERSION_NAME;

    private Hub() {
    }

    static final class HubException extends IOException {
        final int code;

        HubException(int code, String msg) {
            super(msg);
            this.code = code;
        }
    }

    static final class Resp {
        int code;
        JSONObject json;
        Map<String, List<String>> headers;
    }

    static String trim(String base) {
        String b = base == null ? "" : base.trim();
        while (b.endsWith("/")) b = b.substring(0, b.length() - 1);
        return b;
    }

    static String enc(String s) {
        try {
            return URLEncoder.encode(s, "UTF-8");
        } catch (Exception e) {
            return s;
        }
    }

    static Resp call(String base, String method, String path, JSONObject body, String token, int timeoutMs,
                     Map<String, String> headers) throws IOException {
        HttpURLConnection c;
        int code;
        try {
            c = (HttpURLConnection) new URL(trim(base) + path).openConnection(Proxy.NO_PROXY);
            c.setConnectTimeout(timeoutMs);
            c.setReadTimeout(timeoutMs);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod(method);
            c.setRequestProperty("User-Agent", UA);
            c.setRequestProperty("Accept", "application/json");
            if (token != null && !token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
            if (headers != null) {
                for (Map.Entry<String, String> e : headers.entrySet()) c.setRequestProperty(e.getKey(), e.getValue());
            }
            if (body != null) {
                byte[] b = body.toString().getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json");
                c.setFixedLengthStreamingMode(b.length);
                try (OutputStream o = c.getOutputStream()) {
                    o.write(b);
                }
            }
            code = c.getResponseCode();
        } catch (IOException e) {
            throw new HubException(0, "連不到：" + e.getMessage());
        }
        Resp r = new Resp();
        r.code = code;
        r.headers = c.getHeaderFields();
        String text = "";
        try {
            InputStream in = code >= 400 ? c.getErrorStream() : c.getInputStream();
            if (in != null) text = readAll(in);
        } catch (IOException e) {
            text = "";
        } finally {
            c.disconnect();
        }
        try {
            r.json = text.isEmpty() ? new JSONObject() : new JSONObject(text);
        } catch (JSONException e) {
            r.json = new JSONObject();
        }
        if (code >= 400) {
            String err = r.json.optString("error", "");
            if (err.isEmpty()) err = r.json.optString("detail", "");
            if (err.isEmpty()) err = "回應 " + code;
            throw new HubException(code, err);
        }
        return r;
    }

    static String readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[16384];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        in.close();
        return out.toString("UTF-8");
    }

    /** /api/ping → 毫秒；不是 Hub 或連不上 → 例外。 */
    static long ping(String base, int timeoutMs) throws IOException {
        long t0 = System.nanoTime();
        Resp r = call(base, "GET", "/api/ping", null, null, timeoutMs, null);
        if (!"labhub".equals(r.json.optString("server"))) throw new HubException(r.code, "不是 Hub");
        return (System.nanoTime() - t0) / 1_000_000L;
    }

    static JSONObject login(String base, String user, String pw, String code) throws IOException {
        JSONObject b = new JSONObject();
        try {
            b.put("username", user).put("password", pw).put("client", UA);
            if (code != null && !code.isEmpty()) b.put("code", code);
        } catch (JSONException ignored) {
        }
        Resp r = call(base, "POST", "/api/platform/login", b, null, 20000, null);
        if (r.json.optString("token").isEmpty()) throw new HubException(401, "登入失敗");
        return r.json;
    }

    static JSONObject me(String base, String token) throws IOException {
        return call(base, "GET", "/api/platform/me", null, token, 10000, null).json;
    }

    static void logout(String base, String token) {
        try {
            call(base, "POST", "/api/platform/logout", new JSONObject(), token, 5000, null);
        } catch (IOException ignored) {
        }
    }

    private static final Pattern PL_COOKIE = Pattern.compile("plsession=([^;\\s]+)");

    /** 登入論文庫 → plsession；要兩步驟驗證 → HubException(401, "need_2fa")。 */
    static String paperlibLogin(String url, String user, String pw, String code) throws IOException {
        JSONObject b = new JSONObject();
        try {
            b.put("username", user).put("password", pw);
            if (code != null && !code.isEmpty()) b.put("code", code);
        } catch (JSONException ignored) {
        }
        Map<String, String> h = new java.util.HashMap<>();
        h.put("X-PL", "1");
        Resp r = call(url, "POST", "/api/auth/login", b, null, 15000, h);
        if (r.json.optBoolean("need_2fa")) throw new HubException(401, "need_2fa");
        for (Map.Entry<String, List<String>> e : r.headers.entrySet()) {
            if (e.getKey() == null || !e.getKey().equalsIgnoreCase("Set-Cookie")) continue;
            for (String v : e.getValue()) {
                Matcher m = PL_COOKIE.matcher(v);
                if (m.find()) return m.group(1);
            }
        }
        throw new HubException(502, "論文庫沒有回傳登入 session");
    }

    // ---- 通知（Hub 1.0.60 起：桌面版 / Android 自己的訂閱，Hub 把通知留著讓 App 來拿）----
    static JSONObject notifyDesktop(String base, String token, String device, String name, boolean create,
                                    Boolean enabled) throws IOException {
        JSONObject b = new JSONObject();
        try {
            b.put("device", device).put("name", name).put("create", create);
            if (enabled != null) b.put("enabled", enabled.booleanValue());
        } catch (JSONException ignored) {
        }
        return call(base, "POST", "/api/notify/desktop", b, token, 10000, null).json.optJSONObject("sub");
    }

    static JSONObject feed(String base, String token, String sub, long after) throws IOException {
        return call(base, "GET", "/api/notify/feed?sub=" + enc(sub) + "&after=" + after, null, token, 10000, null).json;
    }

    /** 有沒有新版：{changed, app: {version, downloads: [...]}}。 */
    static JSONObject watch(String base, String version) throws IOException {
        return call(base, "GET", "/get/watch?app=qelapp&version=" + enc(version) + "&wait=0", null, null, 10000, null).json;
    }

    static int[] vkey(String v) {
        String[] p = (v == null ? "0" : v).split("\\.");
        int[] out = new int[4];
        for (int i = 0; i < 4 && i < p.length; i++) {
            try {
                out[i] = Integer.parseInt(p[i]);
            } catch (NumberFormatException e) {
                out[i] = 0;
            }
        }
        return out;
    }

    static boolean newer(String a, String b) {
        int[] x = vkey(a), y = vkey(b);
        for (int i = 0; i < 4; i++) {
            if (x[i] != y[i]) return x[i] > y[i];
        }
        return false;
    }
}
