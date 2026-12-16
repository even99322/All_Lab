package tw.qel.qelapp;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;

/** Hub 的通知（量測結束、模擬結束、監看提醒）→ Android 系統通知。開著 App 時每 8 秒、關掉時每 15 分鐘來拿一次。 */
final class Notifier {
    static final String CHANNEL = "events";

    private Notifier() {
    }

    static void ensureChannel(Context ctx) {
        NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        if (nm != null && nm.getNotificationChannel(CHANNEL) == null) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, "量測 / 模擬結束", NotificationManager.IMPORTANCE_HIGH);
            ch.setDescription("Hub「通知」頁選的通知");
            nm.createNotificationChannel(ch);
        }
    }

    static void show(Context ctx, JSONObject ev) {
        ensureChannel(ctx);
        NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        if (nm == null) return;
        if (Build.VERSION.SDK_INT >= 33 && !nm.areNotificationsEnabled()) return;
        Intent open = new Intent(ctx, MainActivity.class);
        open.putExtra("url", ev.optString("url", "/"));
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        int id = (int) (ev.optLong("seq", System.currentTimeMillis()) & 0x7fffffff);
        PendingIntent pi = PendingIntent.getActivity(ctx, id, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        String body = ev.optString("body", "");
        Notification n = new Notification.Builder(ctx, CHANNEL)
                .setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(ev.optString("title", "量子工程平台"))
                .setContentText(body.split("\n", 2)[0])
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setAutoCancel(true)
                .setContentIntent(pi)
                .build();
        try {
            nm.notify(id, n);
        } catch (SecurityException ignored) {      // 使用者沒有允許通知
        }
    }

    /** 背景執行緒呼叫：拿一次 feed、顯示新的通知。回傳顯示了幾則；沒有訂閱或連不到 → -1。 */
    static int poll(Context ctx, String base) {
        Store s = new Store(ctx);
        String sub = s.sub(), token = s.token();
        if (sub.isEmpty() || token.isEmpty() || base == null || base.isEmpty()) return -1;
        long after = s.after();
        s.p.edit().putLong("polled", System.currentTimeMillis()).apply();
        try {
            JSONObject r = Hub.feed(base, token, sub, after);
            long seq = r.optLong("seq", after);
            int n = 0;
            if (after >= 0) {
                JSONArray evs = r.optJSONArray("events");
                for (int i = 0; evs != null && i < evs.length(); i++) {
                    JSONObject ev = evs.optJSONObject(i);
                    if (ev != null) {
                        show(ctx, ev);
                        n++;
                    }
                }
            }
            s.setFeed(sub, Math.max(seq, after));
            return n;
        } catch (Hub.HubException e) {
            if (e.code == 403 || e.code == 404) s.setFeed("", -1);        // 訂閱被刪了：下次開 App 再建
            return -1;
        } catch (IOException e) {
            return -1;
        }
    }

    /** 關掉 App 時用：存著的通道先試，不行再依序試。 */
    static String reachable(Store s) {
        java.util.List<String> order = new java.util.ArrayList<>();
        if (!s.base().isEmpty()) order.add(s.base());
        for (String c : s.channels()) if (!order.contains(c)) order.add(c);
        for (String b : order) {
            try {
                Hub.ping(b, 3000);
                return b;
            } catch (IOException ignored) {
            }
        }
        return null;
    }
}
