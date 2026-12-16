"""1.0.62：流量異常紀錄——路由器對外的速率超過門檻時，記下「那時候誰在用」。

為什麼：2026-12 有一次半夜 12 點左右對外下載 70 GB 以上、持續十幾分鐘，事後只剩每日總量，看不出是誰。
每分鐘的明細只留 25 小時、NAS 的連線明細只留 1 小時，所以要在當下就把快照存起來。

每次讀路由器（約 2 分鐘）呼叫 ``check``：
    下載或上傳速率 ≥ 門檻（預設 200 Mbps，網路用量頁可以改）→ 開一筆異常（或更新進行中的那一筆），存快照：
      * 各來源目前的速率（電腦的桌面版 / 流量監看、NAS 網卡、NAS 上各容器、Tailscale 裝置、Hub 對外…）
      * NAS 上最近 5 分鐘流量最大的連線（哪個程式 / 容器、對方位址）
      * 路由器的速率與「看得到的合計」→ 剩下的就是沒有監看的設備
    速率降回門檻以下 → 這一筆結束（記下持續多久、總量）。
    開始時推播給有開「流量異常」通知的人（預設只有站長）。
紀錄存在 netusage.json 的 extra.netwatch（最多 100 筆，每筆最多 8 張快照）。
只用標準函式庫。
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

THRESH_MBPS = 200            # 預設門檻（Mbps）
MAX_EVENTS = 100
MAX_SNAPS = 8
FRESH_S = 300                # 速率 5 分鐘內讀到的才算「目前」


def _cfg(st: Any) -> Dict[str, Any]:
    x = st.extra.setdefault("netwatch", {})
    x.setdefault("events", [])
    if not isinstance(x.get("mbps"), (int, float)) or x["mbps"] <= 0:
        x["mbps"] = THRESH_MBPS
    return x


def set_threshold(st: Any, mbps: float) -> Dict[str, Any]:
    mbps = max(10.0, min(float(mbps), 10000.0))
    with st.lock:
        _cfg(st)["mbps"] = mbps
        st._dirty = True
    st.save()
    return view(st)


def _name(st: Any, key: str) -> Dict[str, str]:
    """速率的 key → {name, kind}。"""
    kind, _, rest = key.partition(":")
    if key == "router":
        return {"name": "路由器（整個網段）", "kind": "router"}
    if key == "nas":
        return {"name": "NAS（網卡）", "kind": "nas"}
    if kind == "pc":
        pc = st.pcs.get(rest) or {}
        nm = pc.get("label") or pc.get("host") or rest
        return {"name": st.alias(key, nm), "kind": "pc", "ip": str(pc.get("ip") or ""),
                "user": str(pc.get("user") or "")}
    if kind == "ts":
        p = (st.ts.get("peers") or {}).get(rest) or {}
        return {"name": st.alias(key, p.get("name") or rest) + "（VPN）", "kind": "vpn", "ip": str(p.get("ip") or "")}
    if kind == "nns":
        return {"name": f"NAS 上的 {rest}", "kind": "container"}
    if kind == "nif":
        return {"name": f"NAS 網卡 {rest}", "kind": "nasif"}
    if kind == "hub":
        return {"name": "Hub " + ("對區網以外" if rest == "remote" else "對區網"), "kind": "hub"}
    if kind in ("site", "sdev"):
        return {"name": key, "kind": "site"}
    return {"name": key, "kind": kind or "other"}


def snapshot(st: Any, now: Optional[float] = None) -> Dict[str, Any]:
    now = time.time() if now is None else now
    rates: List[Dict[str, Any]] = []
    with st.recent.lock:
        items = list(st.recent.rate.items())
    for key, (up, down, t) in items:
        if now - t > FRESH_S or key.startswith("pcx:") or (up + down) < 64 * 1024:     # < 64 KB/s 不列
            continue
        rates.append(dict(_name(st, key), key=key, up=round(up), down=round(down), age=round(now - t)))
    rates.sort(key=lambda r: -(r["up"] + r["down"]))
    flows: Dict[tuple, Dict[str, Any]] = {}
    try:
        with st.lock:
            fl = [f for f in st._flows if f[0] >= now - FRESH_S]
        for f in fl:
            _t, proc, cont, cmd, proto, remote, rport, _l, _lp, rx, tx, out = f
            k = (cont or proc, remote, rport)
            e = flows.setdefault(k, {"who": cont or proc, "cmd": cmd, "remote": remote, "rport": rport,
                                     "proto": proto, "rx": 0, "tx": 0, "out": out})
            e["rx"] += rx
            e["tx"] += tx
    except Exception:  # noqa: BLE001
        pass
    top = sorted(flows.values(), key=lambda e: -(e["rx"] + e["tx"]))[:10]
    return {"time": now, "rates": rates[:15], "nas_flows": top}


def check(st: Any, up: int, down: int, dt: float, now: Optional[float] = None, notify: Any = None) -> Optional[Dict[str, Any]]:
    """讀完路由器呼叫：這段時間路由器上傳 up、下載 down（bytes），間隔 dt 秒。回傳進行中的異常（沒有 → None）。"""
    if dt <= 0:
        return None
    now = time.time() if now is None else now
    cfg = _cfg(st)
    lim = float(cfg["mbps"]) * 1e6 / 8
    rd, ru = down / dt, up / dt
    evs: List[Dict[str, Any]] = cfg["events"]
    cur = evs[-1] if evs and not evs[-1].get("end") else None
    if max(rd, ru) < lim:
        if cur is not None:
            with st.lock:
                cur["end"] = now
                st._dirty = True
        return None
    snap = snapshot(st, now)
    snap.update(router={"up": round(ru), "down": round(rd)})
    known = sum(r["down"] for r in snap["rates"] if r["kind"] in ("pc", "nas"))
    snap["unknown_down"] = max(0, round(rd - known))
    with st.lock:
        if cur is None:
            cur = {"start": now - dt, "end": None, "down": 0, "up": 0, "peak_down": 0, "peak_up": 0, "snaps": []}
            evs.append(cur)
            del evs[:-MAX_EVENTS]
            new = True
        else:
            new = False
        cur["down"] += int(down)
        cur["up"] += int(up)
        cur["peak_down"] = max(cur["peak_down"], round(rd))
        cur["peak_up"] = max(cur["peak_up"], round(ru))
        cur["last"] = now
        cur["snaps"].append(snap)
        if len(cur["snaps"]) > MAX_SNAPS:                   # 留第一張與最後幾張
            cur["snaps"] = cur["snaps"][:1] + cur["snaps"][-(MAX_SNAPS - 1):]
        st._dirty = True
    if new and notify is not None:
        try:
            top = snap["rates"][0]["name"] if snap["rates"] and snap["rates"][0]["kind"] != "router" else ""
            who = next((r["name"] for r in snap["rates"] if r["kind"] != "router"), "")
            notify("netalert", "", "⚠ 網路流量異常",
                   f"路由器對外 ↓ {rd * 8 / 1e6:.0f} Mbps ↑ {ru * 8 / 1e6:.0f} Mbps（門檻 {cfg['mbps']:.0f}）"
                   + (f"\n目前最大：{who or top}" if (who or top) else "\n看不出是哪一台（沒有監看的設備）"),
                   "/network")
        except Exception:  # noqa: BLE001
            pass
    return cur


def view(st: Any) -> Dict[str, Any]:
    cfg = _cfg(st)
    evs = []
    for e in reversed(cfg["events"]):
        dur = float((e.get("end") or e.get("last") or e["start"])) - float(e["start"])
        evs.append(dict(e, duration=round(dur), ongoing=not e.get("end")))
    return {"mbps": cfg["mbps"], "events": evs}
