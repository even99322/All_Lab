#!/usr/bin/env bash
# CI：Android 模擬器裡裝 debug 版 → 連測試 Hub（10.0.2.2:18765）→ 登入 → 開頁面 → Hub 送一則通知 → 要跳出系統通知、不能當掉
set -uo pipefail
APK=QELApp/android/app/build/outputs/apk/debug/app-debug.apk
OUT="$RUNNER_TEMP/android-e2e"
mkdir -p "$OUT"
shot() { adb exec-out screencap -p > "$OUT/$1.png"; }
adb install -r "$APK" || exit 1
adb shell pm grant tw.qel.qelapp android.permission.POST_NOTIFICATIONS || true
adb logcat -c
adb shell am start -n tw.qel.qelapp/.MainActivity --es lan http://10.0.2.2:18765 --es vpn http://10.0.2.2:18765 \
  --es user admin --es pw adminpw
sleep 35
shot 1_login_live
adb shell am start -n tw.qel.qelapp/.MainActivity --es url /notify
sleep 12
shot 2_notify
curl -s -X POST -H "Content-Type: application/json" \
  -d '{"host":"LAB-PC9","user":"u","task":"SIM_S","label":"S 參數模擬","ok":true,"elapsed":60}' \
  http://127.0.0.1:18765/api/hfss/event
echo
sleep 25
adb shell dumpsys notification --noredact > "$OUT/notifications.txt"
shot 3_after_event
adb shell am start -n tw.qel.qelapp/.MainActivity --ez drawer true
sleep 4
shot 3b_drawer
adb shell input keyevent KEYCODE_BACK
sleep 2
# 0.3.5：再登入一個帳號 → 側邊選單有兩個帳號 → 切回 admin
adb shell am start -n tw.qel.qelapp/.MainActivity --es login2 alice --es pw2 alicepw
sleep 10
adb shell am start -n tw.qel.qelapp/.MainActivity --ez drawer true
sleep 4
shot 3c_accounts
adb shell input keyevent KEYCODE_BACK
sleep 2
adb shell am start -n tw.qel.qelapp/.MainActivity --es switch admin
sleep 10
adb shell am start -n tw.qel.qelapp/.MainActivity --ez drawer true
sleep 4
shot 3d_switched
adb shell input keyevent KEYCODE_BACK
sleep 2
adb shell am start -n tw.qel.qelapp/.MainActivity --es url /m/data
sleep 12
shot 4_data
adb shell am start -n tw.qel.qelapp/.MainActivity --es url /network
sleep 12
shot 5_network
adb logcat -d > "$OUT/logcat.txt"
ok=0
if grep -q "FATAL EXCEPTION" "$OUT/logcat.txt"; then
  echo "::error::App 當掉了"; grep -A40 "FATAL EXCEPTION" "$OUT/logcat.txt" | grep "AndroidRuntime" | head -60; ok=1
fi
if grep -q "S 參數模擬完成" "$OUT/notifications.txt"; then echo "::notice title=Android::收到 Hub 的通知"
else echo "::error::沒有跳出 Hub 的通知（notifications.txt）"; grep -n "tw.qel.qelapp" "$OUT/notifications.txt" | head; ok=1; fi
grep -E "chromium|qelapp|WebView" "$OUT/logcat.txt" | grep -iE "error|uncaught" | head -20 || true
# 截圖縮小放進紀錄（不用下載 artifact 就看得到）
for f in "$OUT"/*.png; do
  j="${f%.png}.jpg"
  ffmpeg -loglevel error -y -i "$f" -vf scale=360:-1 -q:v 7 "$j" || convert "$f" -resize 360x -quality 55 "$j" || cp "$f" "$j"
  echo "SHOT $(basename "$f") $(base64 -w0 "$j")"
done
exit $ok
