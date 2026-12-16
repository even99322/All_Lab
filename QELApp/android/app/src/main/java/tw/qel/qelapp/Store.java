package tw.qel.qelapp;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** 設定與登入資料（App 自己的 SharedPreferences；只有這個 App 讀得到）。 */
final class Store {
    static final String LAN = "http://192.168.50.2:8765";
    static final String VPN = "http://100.114.33.20:8765";

    final SharedPreferences p;

    Store(Context ctx) {
        p = ctx.getApplicationContext().getSharedPreferences("qel", Context.MODE_PRIVATE);
        if (p.getString("device", "").isEmpty()) {
            p.edit().putString("device", "an-" + UUID.randomUUID().toString().replace("-", "").substring(0, 20)).apply();
        }
    }

    String lan() { return p.getString("lan", LAN); }

    String vpn() { return p.getString("vpn", VPN); }

    /** 依優先順序：實驗室內網、VPN。 */
    List<String> channels() {
        List<String> out = new ArrayList<>();
        out.add(Hub.trim(lan()));
        String v = Hub.trim(vpn());
        if (!v.isEmpty() && !out.contains(v)) out.add(v);
        return out;
    }

    static String channelName(String base, Store s) {
        return Hub.trim(base).equals(Hub.trim(s.lan())) ? "實驗室內網" : "VPN";
    }

    String base() { return p.getString("base", ""); }

    void setBase(String b) { p.edit().putString("base", b).apply(); }

    String token() { return p.getString("token", ""); }

    String username() { return p.getString("username", ""); }

    JSONObject user() {
        try {
            return new JSONObject(p.getString("user", "{}"));
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    boolean owner() { return user().optBoolean("owner"); }

    String paperlib() { return p.getString("paperlib", ""); }

    String plSession() { return p.getString("plsession", ""); }

    String device() { return p.getString("device", ""); }

    String sub() { return p.getString("sub", ""); }

    long after() { return p.getLong("after", -1); }

    void setFeed(String sub, long after) { p.edit().putString("sub", sub).putLong("after", after).apply(); }

    void saveLogin(String username, String token, JSONObject user, String paperlib, String plsession) {
        p.edit().putString("username", username).putString("token", token).putString("user", user.toString())
                .putString("paperlib", paperlib == null ? "" : paperlib)
                .putString("plsession", plsession == null ? "" : plsession).apply();
        try {                                    // 0.3.5：記住登入過的帳號，像 Google 帳號一樣快速切換
            JSONObject all = accountsJson();
            all.put(username, new JSONObject().put("token", token).put("user", user)
                    .put("paperlib", paperlib == null ? "" : paperlib).put("plsession", plsession == null ? "" : plsession)
                    .put("last", System.currentTimeMillis()));
            p.edit().putString("accounts", all.toString()).apply();
        } catch (Exception ignored) {
        }
    }

    JSONObject accountsJson() {
        try {
            return new JSONObject(p.getString("accounts", "{}"));
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    /** 記住的帳號（最近用的在前）：每個 {username, display_name, owner}。 */
    List<JSONObject> accounts() {
        JSONObject all = accountsJson();
        List<JSONObject> out = new ArrayList<>();
        java.util.Iterator<String> it = all.keys();
        while (it.hasNext()) {
            String k = it.next();
            JSONObject a = all.optJSONObject(k);
            if (a == null) continue;
            JSONObject u = a.optJSONObject("user");
            try {
                out.add(new JSONObject().put("username", k).put("display_name", u == null ? "" : u.optString("display_name"))
                        .put("owner", u != null && u.optBoolean("owner")).put("last", a.optLong("last")));
            } catch (Exception ignored) {
            }
        }
        out.sort((x, y) -> Long.compare(y.optLong("last"), x.optLong("last")));
        return out;
    }

    /** 換成記住的另一個帳號（不用密碼）；沒有 → false。 */
    boolean switchTo(String username) {
        JSONObject a = accountsJson().optJSONObject(username);
        if (a == null || a.optString("token").isEmpty()) return false;
        JSONObject u = a.optJSONObject("user");
        saveLogin(username, a.optString("token"), u == null ? new JSONObject() : u, a.optString("paperlib"),
                a.optString("plsession"));
        p.edit().remove("sub").remove("after").apply();
        return true;
    }

    void removeAccount(String username) {
        JSONObject all = accountsJson();
        all.remove(username);
        p.edit().putString("accounts", all.toString()).apply();
    }

    /** 登出目前的帳號（其他記住的帳號留著）。 */
    void clearLogin() {
        removeAccount(username());
        p.edit().remove("token").remove("user").remove("plsession").remove("sub").remove("after").apply();
    }
}
