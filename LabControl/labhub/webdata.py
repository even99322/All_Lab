"""1.0.71：實驗室網站的資料（qel-web 用）——個人設定、頭像、成員名單、畢業轉校友、校友卡片與舊版還原。

全部存在 NAS 的網站資料夾 ``edits/``（compose 掛到 qel-web 的 ``/edits``，只有這個資料夾可以寫）：

    edits/roster.json            成員名單：卡片 id ↔ 實驗室帳號、角色（成員 / 工作人員）、狀態（在學 / 停權 / 校友）
    edits/profiles/<卡片>.json   成員自己填的個人設定（版本號：兩個分頁同時改不會互蓋）
    edits/alumni/<卡片>.json     校友卡片（照片、標註、畢業年份、目前去向、連結）＋最多 10 個舊版
    edits/media/<檔名>           頭像、校友照片（檔名含內容雜湊，可以長期快取）
    edits/audit.jsonl            誰在什麼時候改了什麼

誰能做什麼（帳號就是實驗室的帳號，跟論文庫、平台同一組；網站不存密碼）：

* 站長（Hub 的 owner）：全部。
* 工作人員（名單上 role = staff，最多 2 位）：管理一般成員、畢業轉校友、還原校友卡片。
* 一般成員：只能改自己的個人設定。第一次登入時，帳號的顯示名稱跟名單上某張還沒綁帳號的卡片同名 → 自動綁上；
  都沒有 → 存第一次個人設定時自動新增一張卡片（新成員）。
* 校友共用帳號（預設 ``ccuqel_alumnus``）：只能改校友卡片，其他只能看；不佔名額。1.0.75：校友帳號的修改先「待核准」，
  站長或工作人員核准後才公開（退回就丟掉）；工作人員自己改的直接公開。
* 停權、已轉校友的個人帳號：不能登入網站（實驗室其他系統由各自的帳號管理決定）。

公開的部分（``GET /api/web/people``）只給「本人選擇公開」的欄位，不給帳號、信箱（除非本人勾選公開）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

STAGES = ("undergraduate", "master-student", "phd-student", "postdoc", "alumni")
ROLES = ("member", "staff")
STATUSES = ("active", "suspended", "alumni")
SEAT_LIMIT = 30
STAFF_LIMIT = 2
MAX_VERSIONS = 10
IMAGE_MAX = 1_000_000
ALUMNI_ACCOUNT = "ccuqel_alumnus"
OLD_ALUMNI_ACCOUNTS = ("qelgradduated",)
_EMAIL = re.compile(r"^[^\s@]{1,64}@[^\s@]{1,190}\.[^\s@]{1,63}$")
_ID = re.compile(r"^[A-Za-z0-9_.\-\u3400-\u9fff]{1,80}$")
_ACCOUNT = re.compile(r"^[^\s\x00-\x1f\x7f/\\<>\"']{1,64}$")         # 1.0.75：論文庫的帳號可以有中文、日文
_MEDIA = re.compile(r"^[a-z0-9][a-z0-9-]{0,100}\.(png|jpg|webp)$")
MEDIA_PREFIX = "/api/web/media/"
_PROFILE_CAPS = {"name": 80, "englishName": 100, "program": 160, "bio": 600, "interests": 300, "email": 200,
                 "website": 400, "github": 400, "joinedYear": 4, "graduatedYear": 4, "avatar": 200,
                 "hideOther": 1200}
_VIS = ("avatar", "bio", "interests", "email", "links", "years")


class DataError(Exception):
    def __init__(self, code: int, msg: str, reason: str = "") -> None:
        super().__init__(msg)
        self.code = code
        self.reason = reason


def _https(v: str) -> bool:
    return not v or bool(re.match(r"^https://[^\s/@:]+(:\d{1,5})?(/[^\s]*)?$", v))


def _http(v: str) -> bool:
    return bool(re.match(r"^https?://[^\s/@:]+(:\d{1,5})?(/[^\s]*)?$", v))


def _year(v: str) -> bool:
    return not v or (bool(re.fullmatch(r"\d{4}", v)) and 1900 <= int(v) <= 2100)


def image_kind(raw: bytes) -> Optional[str]:
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "webp"
    return None


def _text(v: Any, n: int) -> str:
    if not isinstance(v, str) or len(v) > n:
        raise DataError(400, "欄位太長或格式錯誤", "validation")
    return v.strip()


class WebData:
    def __init__(self, root: Path, content: Path, alumni_account: str = "", now: Callable[[], float] = time.time) -> None:
        self.root = Path(root)
        self.content = Path(content)
        self.alumni_account = (alumni_account or os.environ.get("WEBGATE_ALUMNI_ACCOUNT") or ALUMNI_ACCOUNT).lower()
        self.now = now
        self.lock = threading.RLock()
        self._base: Tuple[float, Dict[str, Any]] = (-1.0, {})

    # ---- 檔案 ----
    def writable(self) -> bool:
        """edits/ 要是 compose 掛進來的資料夾（不存在就不寫，免得寫進容器裡、重建就不見）。"""
        if not self.root.is_dir():
            return False
        try:
            t = self.root / ".w"
            t.write_text("x", encoding="utf-8")
            t.unlink()
            return True
        except OSError:
            return False

    def _read(self, rel: str, default: Any) -> Any:
        try:
            return json.loads((self.root / rel).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return default

    def _write(self, rel: str, obj: Any) -> None:
        f = self.root / rel
        if not self.root.is_dir():
            raise DataError(503, "NAS 還沒掛上網站資料夾的 edits/（Hub 更新到 1.0.73 以上，控制代理約 1 分鐘內會自動掛上）", "storage")
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f".{f.name}.{secrets.token_hex(4)}.tmp")
            tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(f)
        except OSError as e:
            raise DataError(503, f"NAS 上的網站資料夾 edits/ 不能寫入（{type(e).__name__}）", "storage") from None

    def _audit(self, by: str, action: str, target: str, detail: str = "") -> None:
        line = json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(self.now())), "by": by,
                           "action": action, "target": target, "detail": detail[:300]}, ensure_ascii=False)
        if not self.root.is_dir():
            return
        try:
            with open(self.root / "audit.jsonl", "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def audit_tail(self, n: int = 200) -> List[Dict[str, Any]]:
        try:
            lines = (self.root / "audit.jsonl").read_text(encoding="utf-8").splitlines()[-n:]
        except OSError:
            return []
        out = []
        for ln in reversed(lines):
            try:
                out.append(json.loads(ln))
            except ValueError:
                pass
        return out

    # ---- NAS 上原本的名單（site/content.json）----
    def base(self) -> Dict[str, Any]:
        f = self.content / "site" / "content.json"
        try:
            mt = f.stat().st_mtime
        except OSError:
            return {"current": {}, "alumni": {}}
        if mt == self._base[0]:
            return self._base[1]
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            d = {}

        def names(recs: Any) -> Dict[str, Dict[str, str]]:
            out: Dict[str, Dict[str, str]] = {}
            for r in recs if isinstance(recs, list) else []:
                if not isinstance(r, dict) or not isinstance(r.get("id"), str):
                    continue
                zh = ((r.get("content") or {}).get("zh-TW") or {}).get("name") or {}
                out[r["id"]] = {"name": str(zh.get("zh-TW") or zh.get("en") or r["id"]), "group": str(r.get("group") or "")}
            return out
        b = {"current": names(d.get("currentMembers")), "alumni": names(d.get("alumniMembers"))}
        self._base = (mt, b)
        return b

    # ---- 名單 ----
    def roster(self) -> Dict[str, Any]:
        with self.lock:
            r = self._read("roster.json", None)
            if isinstance(r, dict) and isinstance(r.get("people"), list):
                ids = {p.get("id") for p in r["people"]}
                extra = [i for i in self.base()["current"] if i not in ids]      # NAS 名單後來加的卡片
                for i in extra:
                    r["people"].append(self._seed(i, self.base()["current"][i]["name"]))
                return r
            return {"revision": 0, "people": [self._seed(i, v["name"]) for i, v in self.base()["current"].items()]}

    @staticmethod
    def _seed(pid: str, name: str) -> Dict[str, Any]:
        return {"id": pid, "name": name, "account": "", "email": "", "role": "member", "status": "active",
                "announcementEmail": True}

    def _person(self, r: Dict[str, Any], *, account: str = "", pid: str = "") -> Optional[Dict[str, Any]]:
        for p in r["people"]:
            if (account and str(p.get("account") or "").lower() == account.lower()) or (pid and p.get("id") == pid):
                return p
        return None

    def who(self, user: Dict[str, Any]) -> Dict[str, Any]:
        """帳號 → 網站角色與卡片。顯示名稱跟還沒綁帳號的卡片同名 → 第一次登入時自動綁上。"""
        uname = str(user.get("username") or "")
        if uname.lower() == self.alumni_account:
            return {"role": "alumni", "card": None, "status": "active"}
        with self.lock:
            r = self.roster()
            p = self._person(r, account=uname)
            if p is None:
                cands = self._free_cards(r, user.get("display_name"))
                if len(cands) == 1 and self.writable():
                    p = cands[0]
                    p["account"] = uname
                    r["revision"] = int(r.get("revision") or 0) + 1
                    self._write("roster.json", r)
                    self._audit(uname, "link", p["id"], "第一次登入，依名字自動綁定卡片")
        role = "owner" if user.get("owner") else (p or {}).get("role") or "member"
        return {"role": role, "card": (p or {}).get("id"), "status": (p or {}).get("status") or "active"}

    def _free_cards(self, r: Dict[str, Any], name: Any) -> List[Dict[str, Any]]:
        """還沒綁帳號、名字相同（不分大小寫、忽略空白）的在學卡片。"""
        n = self._norm(name)
        return [x for x in r["people"] if n and not x.get("account") and x.get("status") != "alumni"
                and self._norm(x.get("name")) == n]

    def duplicates(self) -> List[Dict[str, str]]:
        """新成員自己建的卡片（不在 NAS 名單上）跟 NAS 名單上還沒綁帳號的卡片同名 → 可能是同一個人。"""
        r = self.roster()
        b = self.base()
        listed = set(b["current"]) | set(b["alumni"])
        out = []
        for p in r["people"]:
            if p["id"] in listed or not p.get("account"):
                continue
            cands = [x for x in self._free_cards(r, p.get("name")) if x["id"] in listed]
            if len(cands) == 1:
                out.append({"from": p["id"], "into": cands[0]["id"], "name": str(p.get("name") or ""),
                            "account": str(p.get("account") or "")})
        return out

    def merge(self, user: Dict[str, Any], w: Dict[str, Any], src: Any, dst: Any) -> Dict[str, Any]:
        """把新成員自己建的卡片併回 NAS 名單上原本那張：帳號、個人設定搬過去，新卡片移除。"""
        if not self.is_staff(w):
            raise DataError(403, "只有工作人員可以管理成員", "forbidden")
        b = self.base()
        listed = set(b["current"]) | set(b["alumni"])
        with self.lock:
            r = self.roster()
            a = self._person(r, pid=str(src or ""))
            t = self._person(r, pid=str(dst or ""))
            if a is None or t is None or a is t:
                raise DataError(404, "找不到要合併的卡片", "missing")
            if a["id"] in listed:
                raise DataError(400, "NAS 名單上的卡片不能被併掉，只能併新成員自己建的卡片", "state")
            if t.get("account") and str(t["account"]).lower() != str(a.get("account") or "").lower():
                raise DataError(400, "原本的卡片已經綁了別的帳號", "duplicate")
            if a.get("role") == "staff" and w.get("role") != "owner":
                raise DataError(403, "工作人員的席次只有站長可以調整", "staff")
            rec = self._read(f"profiles/{a['id']}.json", None)
            if isinstance(rec, dict) and isinstance(rec.get("data"), dict):
                cur = self._read(f"profiles/{t['id']}.json", None)
                rev = int(cur.get("revision") or 0) if isinstance(cur, dict) else 0
                self._write(f"profiles/{t['id']}.json", dict(rec, revision=rev + 1, card=t["id"]))
            t["account"] = a.get("account") or t.get("account") or ""
            if a.get("email") and not t.get("email"):
                t["email"] = a["email"]
            if a.get("role") == "staff":
                t["role"] = "staff"
            if isinstance(rec, dict) and isinstance(rec.get("data"), dict) and rec["data"].get("name"):
                t["name"] = rec["data"]["name"]
            r["people"] = [x for x in r["people"] if x is not a]
            r["revision"] = int(r.get("revision") or 0) + 1
            self._write("roster.json", r)
            try:
                (self.root / "profiles" / f"{a['id']}.json").unlink()
            except OSError:
                pass
            self._audit(str(user.get("username") or ""), "merge", t["id"], f"{a['id']} 併入 {t['id']}")
            return r

    def is_staff(self, w: Dict[str, Any]) -> bool:
        return w.get("role") in ("owner", "staff") and w.get("status") == "active"

    def roster_put(self, user: Dict[str, Any], w: Dict[str, Any], revision: Any, people: Any) -> Dict[str, Any]:
        if not self.is_staff(w):
            raise DataError(403, "只有工作人員可以管理成員", "forbidden")
        if not isinstance(people, list) or len(people) > 300:
            raise DataError(400, "名單格式錯誤", "validation")
        clean: List[Dict[str, Any]] = []
        seen_id, seen_acc, seen_mail = set(), set(), set()
        for x in people:
            if not isinstance(x, dict):
                raise DataError(400, "名單格式錯誤", "validation")
            pid = _text(x.get("id"), 80)
            acc = _text(x.get("account") or "", 64)
            mail = _text(x.get("email") or "", 200).lower()
            p = {"id": pid, "name": _text(x.get("name"), 80) or pid, "account": acc, "email": mail,
                 "role": x.get("role"), "status": x.get("status"), "announcementEmail": bool(x.get("announcementEmail"))}
            if not _ID.match(pid) or pid in seen_id:
                raise DataError(400, f"成員代號重複或格式錯誤：{pid}", "validation")
            if acc and (not _ACCOUNT.match(acc) or acc.lower() in seen_acc or acc.lower() == self.alumni_account):
                raise DataError(400, f"帳號重複或格式錯誤：{acc}", "duplicate")
            if mail and (not _EMAIL.match(mail) or mail in seen_mail):
                raise DataError(400, f"信箱重複或格式錯誤：{mail}", "email")
            if p["role"] not in ROLES or p["status"] not in STATUSES:
                raise DataError(400, "角色或狀態錯誤", "validation")
            if p["status"] == "alumni":
                p["announcementEmail"] = False
                p["role"] = "member"
            seen_id.add(pid)
            if acc:
                seen_acc.add(acc.lower())
            if mail:
                seen_mail.add(mail)
            clean.append(p)
        if sum(1 for p in clean if p["status"] == "active") > SEAT_LIMIT:
            raise DataError(400, f"在學成員最多 {SEAT_LIMIT} 位", "seats")
        if sum(1 for p in clean if p["status"] == "active" and p["role"] == "staff") > STAFF_LIMIT:
            raise DataError(400, f"工作人員最多 {STAFF_LIMIT} 位", "staff")
        with self.lock:
            cur = self.roster()
            if int(revision if isinstance(revision, int) else -1) != int(cur.get("revision") or 0):
                raise DataError(409, "名單剛被別人改過，請重新整理再改", "conflict")
            old = {p["id"]: p for p in cur["people"]}
            if w.get("role") != "owner":                  # 工作人員不能動工作人員（含自己）的角色
                for p in clean:
                    o = old.get(p["id"])
                    if bool(o and o.get("role") == "staff") != (p["role"] == "staff") or \
                            bool(o and o.get("role") == "staff" and o != p):
                        raise DataError(403, "工作人員的席次只有站長可以調整", "staff")
            gone = [i for i in old if i not in {p["id"] for p in clean}]
            if gone:
                raise DataError(400, "成員不能直接刪除（請改成停權或校友）", "state")
            nxt = {"revision": int(cur.get("revision") or 0) + 1, "people": clean}
            self._write("roster.json", nxt)
            by = str(user.get("username") or "")
            for p in clean:
                o = old.get(p["id"])
                if o is None:
                    self._audit(by, "add", p["id"], f"{p['name']} · {p['role']}")
                    continue
                grad = o.get("status") != "alumni" and p["status"] == "alumni"
                for k in ("account", "email", "name", "role", "announcementEmail", "status"):
                    if grad and k in ("role", "announcementEmail"):
                        continue                               # 畢業一次記一筆
                    if o.get(k) != p.get(k):
                        act = {"status": "graduate" if p["status"] == "alumni" else "suspend"
                               if p["status"] == "suspended" else "unsuspend"}.get(k, k)
                        self._audit(by, act, p["id"], f"{k}: {o.get(k)} → {p.get(k)}")
            return nxt

    # ---- 個人設定 ----
    def _clean_profile(self, d: Any) -> Dict[str, Any]:
        if not isinstance(d, dict):
            raise DataError(400, "格式錯誤", "validation")
        out: Dict[str, Any] = {k: _text(d.get(k, ""), n) for k, n in _PROFILE_CAPS.items()}
        out["stage"] = d.get("stage")
        vis = d.get("visible") if isinstance(d.get("visible"), dict) else {}
        if not out["name"] or out["stage"] not in STAGES or any(not isinstance(vis.get(k), bool) for k in _VIS):
            raise DataError(400, "請確認姓名與身分", "validation")
        out["visible"] = {k: bool(vis[k]) for k in _VIS}
        if (out["email"] and not _EMAIL.match(out["email"])) or not _https(out["website"]) or not _https(out["github"]) \
                or not _year(out["joinedYear"]) or not _year(out["graduatedYear"]) or \
                (out["joinedYear"] and out["graduatedYear"] and int(out["graduatedYear"]) < int(out["joinedYear"])):
            raise DataError(400, "請確認信箱、HTTPS 連結與年份", "validation")
        if out["avatar"] and not self._media_ok(out["avatar"]):
            raise DataError(400, "頭像要先上傳", "avatar")
        return out

    def _media_ok(self, url: str) -> bool:
        if not url.startswith(MEDIA_PREFIX):
            return False
        name = url[len(MEDIA_PREFIX):]
        return bool(_MEDIA.match(name)) and (self.root / "media" / name).is_file()

    def profile_get(self, user: Dict[str, Any], w: Dict[str, Any]) -> Dict[str, Any]:
        card = w.get("card")
        rec = self._read(f"profiles/{card}.json", None) if card else None
        return {"ok": True, "card": card, "role": w.get("role"), "record": rec if isinstance(rec, dict) else None,
                "writable": self.writable()}

    def profile_put(self, user: Dict[str, Any], w: Dict[str, Any], revision: Any, data: Any) -> Dict[str, Any]:
        if w.get("role") == "alumni":
            raise DataError(403, "校友共用帳號只能改校友卡片", "forbidden")
        clean = self._clean_profile(data)
        uname = str(user.get("username") or "")
        with self.lock:
            card = w.get("card")
            if not card:                                     # NAS 名單上已經有同名、還沒綁帳號的卡片 → 綁那張
                r = self.roster()
                cands = self._free_cards(r, clean["name"])
                if len(cands) == 1:
                    card = cands[0]["id"]
                    cands[0]["account"] = uname
                    r["revision"] = int(r.get("revision") or 0) + 1
                    self._write("roster.json", r)
                    self._audit(uname, "link", card, "第一次儲存個人設定，依名字綁定原本的卡片")
                    w["card"] = card
            if not card:                                     # 新成員：第一次存就新增一張卡片
                r = self.roster()
                if sum(1 for p in r["people"] if p["status"] == "active") >= SEAT_LIMIT:
                    raise DataError(400, f"在學成員已滿 {SEAT_LIMIT} 位，請找工作人員", "seats")
                card = "m-" + secrets.token_hex(5)
                p = self._seed(card, clean["name"])
                p["account"] = uname
                r["people"].append(p)
                r["revision"] = int(r.get("revision") or 0) + 1
                self._write("roster.json", r)
                self._audit(uname, "add", card, "新成員第一次儲存個人設定")
                w["card"] = card
            cur = self._read(f"profiles/{card}.json", None)
            cur_rev = int(cur.get("revision") or 0) if isinstance(cur, dict) else 0
            if int(revision if isinstance(revision, int) else -1) != cur_rev:
                raise DataError(409, "個人設定在別的地方被改過，請重新整理", "conflict")
            rec = {"schemaVersion": 1, "revision": cur_rev + 1, "card": card, "by": uname,
                   "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(self.now())), "data": clean}
            self._write(f"profiles/{card}.json", rec)
            r = self.roster()                                 # 名單上的名字跟著更新
            p = self._person(r, pid=card)
            if p is not None and p.get("name") != clean["name"]:
                p["name"] = clean["name"]
                r["revision"] = int(r.get("revision") or 0) + 1
                self._write("roster.json", r)
            self._audit(uname, "profile", card, f"第 {rec['revision']} 版")
            return {"ok": True, "card": card, "record": rec}

    def save_image(self, owner: str, raw: bytes) -> str:
        kind = image_kind(raw)
        if not raw or len(raw) > IMAGE_MAX or kind is None:
            raise DataError(400, "請選 1 MB 以內的 PNG、JPEG 或 WebP 圖片", "avatar")
        slug = re.sub(r"[^a-z0-9-]", "", owner.lower().replace("_", "-"))[:40] or "img"
        name = f"{slug}-{hashlib.sha256(raw).hexdigest()[:16]}.{kind}"
        f = self.root / "media" / name
        if not self.root.is_dir():
            raise DataError(503, "NAS 還沒掛上網站資料夾的 edits/（Hub 更新到 1.0.73 以上，控制代理約 1 分鐘內會自動掛上）", "storage")
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            if not f.exists():
                tmp = f.with_name(f".{name}.tmp")
                tmp.write_bytes(raw)
                tmp.replace(f)
        except OSError:
            raise DataError(503, "NAS 上的網站資料夾 edits/ 不能寫入", "storage") from None
        return MEDIA_PREFIX + name

    def avatar_put(self, user: Dict[str, Any], w: Dict[str, Any], raw: bytes) -> str:
        if w.get("role") == "alumni":
            raise DataError(403, "校友共用帳號只能改校友卡片", "forbidden")
        url = self.save_image("p-" + hashlib.sha1(str(user.get("username")).encode()).hexdigest()[:8], raw)
        self._audit(str(user.get("username") or ""), "avatar", str(w.get("card") or ""), url)
        return url

    def media(self, name: str) -> Optional[Path]:
        if not _MEDIA.match(name):
            return None
        f = self.root / "media" / name
        return f if f.is_file() else None

    # ---- 校友卡片 ----
    def alumni_ids(self) -> List[str]:
        ids = list(self.base()["alumni"])
        ids += [p["id"] for p in self.roster()["people"] if p.get("status") == "alumni" and p["id"] not in ids]
        return ids

    @staticmethod
    def _clean_alumni(f: Any, this_year: int) -> Dict[str, Any]:
        if not isinstance(f, dict):
            raise DataError(400, "格式錯誤", "validation")
        out = {"photo": _text(f.get("photo") or "", 200), "tag": _text(f.get("tag") or "", 120),
               "graduatedYear": _text(f.get("graduatedYear") or "", 4), "now": _text(f.get("now") or "", 160)}
        if len(out["tag"]) > 30 or len(out["now"]) > 40:
            raise DataError(400, "標註最多 30 字、目前去向最多 40 字", "validation")
        if out["graduatedYear"] and not (re.fullmatch(r"\d{4}", out["graduatedYear"])
                                         and 2000 <= int(out["graduatedYear"]) <= this_year):
            raise DataError(400, "畢業年份不對", "validation")
        links = f.get("links") if isinstance(f.get("links"), list) else []
        clean = []
        for ln in links[:3]:
            if not isinstance(ln, dict):
                continue
            url, label = _text(ln.get("url") or "", 400), _text(ln.get("label") or "", 60)
            if not url:
                continue
            if not _http(url):
                raise DataError(400, "連結要是 http(s) 網址", "validation")
            clean.append({"label": label, "url": url})
        if len(links) > 3:
            raise DataError(400, "連結最多 3 個", "validation")
        out["links"] = clean
        return out

    def alumni_view(self, w: Dict[str, Any]) -> Dict[str, Any]:
        if w.get("role") not in ("alumni", "owner", "staff"):
            raise DataError(403, "只有校友共用帳號與工作人員可以看", "forbidden")
        cards = {}
        for i in self.alumni_ids():
            e = self._read(f"alumni/{i}.json", None)
            if isinstance(e, dict):
                cards[i] = e
        return {"ok": True, "cards": cards, "ids": self.alumni_ids(), "writable": self.writable(),
                "needsApproval": w.get("role") == "alumni",
                "pending": sum(1 for c in cards.values() if isinstance(c.get("pending"), dict))}

    def alumni_put(self, user: Dict[str, Any], w: Dict[str, Any], cid: str, fields: Any, version: Any) -> Dict[str, Any]:
        if w.get("role") not in ("alumni", "owner", "staff") or w.get("status") != "active":
            raise DataError(403, "只有校友共用帳號與工作人員可以改校友卡片", "forbidden")
        if cid not in self.alumni_ids():
            raise DataError(404, "沒有這張校友卡片", "missing")
        clean = self._clean_alumni(fields, time.localtime(self.now()).tm_year)
        if clean["photo"] and not self._media_ok(clean["photo"]):
            clean["photo"] = ""
        with self.lock:
            e = self._read(f"alumni/{cid}.json", None)
            e = e if isinstance(e, dict) else {"version": 0, "current": None, "versions": []}
            if int(version if isinstance(version, int) else -1) != int(e.get("version") or 0):
                raise DataError(409, "這張卡片剛被改過，請重新整理", "conflict")
            at = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(self.now()))
            if w.get("role") == "alumni":                    # 1.0.75：校友帳號的修改先待核准
                base = e.get("current")
                if base == clean or (base is None and not any(clean.values())):
                    e.pop("pending", None)
                else:
                    e["pending"] = {"fields": clean, "at": at, "by": str(user.get("username") or "")}
                self._write(f"alumni/{cid}.json", e)
                self._audit(str(user.get("username") or ""), "alumni-pending", cid, "送出待核准")
                return {"ok": True, "entry": e, "pending": "pending" in e}
            if e.get("current") == clean:
                return {"ok": True, "entry": e, "unchanged": True}
            vers = list(e.get("versions") or [])
            if e.get("current") is not None:
                vers.insert(0, {"at": e.get("at") or at, "by": e.get("by") or "", "fields": e["current"]})
            e = dict(e, version=int(e.get("version") or 0) + 1, current=clean, at=at,
                     by=str(user.get("username") or ""), versions=vers[:MAX_VERSIONS])
            e.pop("restoredFrom", None)
            self._write(f"alumni/{cid}.json", e)
            self._audit(e["by"], "alumni", cid, f"第 {e['version']} 版")
            return {"ok": True, "entry": e}

    def alumni_review(self, user: Dict[str, Any], w: Dict[str, Any], cid: str, approve: bool) -> Dict[str, Any]:
        """1.0.75：核准（待核准的修改變成公開的新版，舊的留在版本紀錄）或退回（丟掉待核准的修改）。"""
        if not self.is_staff(w):
            raise DataError(403, "只有站長與工作人員可以核准", "forbidden")
        with self.lock:
            e = self._read(f"alumni/{cid}.json", None)
            if not isinstance(e, dict) or not isinstance(e.get("pending"), dict):
                raise DataError(404, "這張卡片沒有待核准的修改", "missing")
            pend = e.pop("pending")
            by = str(user.get("username") or "")
            if approve:
                at = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(self.now()))
                vers = list(e.get("versions") or [])
                if e.get("current") is not None:
                    vers.insert(0, {"at": e.get("at") or at, "by": e.get("by") or "", "fields": e["current"]})
                e.update(version=int(e.get("version") or 0) + 1, current=pend["fields"], at=at,
                         by=f"{pend.get('by') or ''}（{by} 核准）", versions=vers[:MAX_VERSIONS])
            self._write(f"alumni/{cid}.json", e)
            self._audit(by, "alumni-approve" if approve else "alumni-reject", cid, str(pend.get("at") or ""))
            return {"ok": True, "entry": e}

    def alumni_pending(self) -> int:
        n = 0
        for i in self.alumni_ids():
            e = self._read(f"alumni/{i}.json", None)
            if isinstance(e, dict) and isinstance(e.get("pending"), dict):
                n += 1
        return n

    def alumni_restore(self, user: Dict[str, Any], w: Dict[str, Any], cid: str, at: Any) -> Dict[str, Any]:
        if not self.is_staff(w):
            raise DataError(403, "只有工作人員可以還原", "forbidden")
        with self.lock:
            e = self._read(f"alumni/{cid}.json", None)
            if not isinstance(e, dict):
                raise DataError(404, "這張卡片沒有舊版", "missing")
            vers = list(e.get("versions") or [])
            hit = next((v for v in vers if v.get("at") == at), None)
            if hit is None:
                raise DataError(404, "找不到這個版本", "missing")
            now = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(self.now()))
            vers.insert(0, {"at": e.get("at") or now, "by": e.get("by") or "", "fields": e.get("current")})
            e = dict(e, version=int(e.get("version") or 0) + 1, current=hit["fields"], at=now,
                     by=str(user.get("username") or ""), restoredFrom=at, versions=vers[:MAX_VERSIONS])
            self._write(f"alumni/{cid}.json", e)
            self._audit(e["by"], "restore", cid, str(at))
            return {"ok": True, "entry": e}

    # ---- 1.0.76：Hub 的帳號清單 ↔ 網站成員卡片 ----
    @staticmethod
    def _norm(v: Any) -> str:
        return re.sub(r"\s+", "", str(v or "")).lower()

    def accounts_view(self, fresh: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Hub（論文庫）的帳號：誰已經對到卡片、哪些可以依名字自動對上、哪些還沒有卡片。
        站長打開時拿最新的並存一份（只存帳號與顯示名稱，不存信箱），工作人員看存下來的那份。"""
        if fresh is not None:
            keep = [{"username": str(u.get("username") or ""), "display_name": str(u.get("display_name") or ""),
                     "disabled": bool(u.get("disabled")), "owner": bool(u.get("owner"))}
                    for u in fresh if isinstance(u, dict) and u.get("username")]
            if self.writable():
                self._write("accounts.json", {"at": self.now(), "accounts": keep})
            cache: Dict[str, Any] = {"at": self.now(), "accounts": keep}
        else:
            c = self._read("accounts.json", None)
            cache = c if isinstance(c, dict) else {"at": None, "accounts": []}
        r = self.roster()
        by_acc = {str(p.get("account") or "").lower(): p for p in r["people"] if p.get("account")}
        free_cards: Dict[str, List[Dict[str, Any]]] = {}
        for p in r["people"]:
            if not p.get("account") and p.get("status") != "alumni":
                free_cards.setdefault(self._norm(p.get("name")), []).append(p)
        out, suggest = [], {}
        taken: set = set()
        for a in cache.get("accounts") or []:
            u = a["username"]
            if u.lower() == self.alumni_account:
                continue
            card = by_acc.get(u.lower())
            item = dict(a, card=card["id"] if card else None, cardName=card["name"] if card else "")
            if card is None and not a.get("disabled"):
                cands = [c for c in free_cards.get(self._norm(a.get("display_name")), []) or
                         free_cards.get(self._norm(u), []) if c["id"] not in taken]
                if len(cands) == 1:
                    suggest[cands[0]["id"]] = u
                    taken.add(cands[0]["id"])
                    item["suggest"] = cands[0]["id"]
            out.append(item)
        return {"ok": True, "fetchedAt": cache.get("at"), "accounts": out, "suggestions": suggest,
                "alumniAccount": self.alumni_account, "live": fresh is not None}

    # ---- 1.0.74：儲存位置（實驗室 NAS）----
    STORAGE_KINDS = ("thesis", "knowledge", "journal", "avatar", "backup")
    _FOLDERS = {"thesis": ("library/論文", "library/壁報"), "knowledge": ("edits/media/knowledge",),
                "journal": ("edits/media/journal",), "avatar": ("edits/media", "site/public/people"), "backup": ()}
    _size_cache: Tuple[float, Dict[str, Any]] = (0.0, {})

    def _folder_size(self, rel: str) -> Tuple[int, int]:
        base = self.root if rel.startswith("edits/") or rel == "edits" else self.content
        sub = rel[len("edits/"):] if rel.startswith("edits/") else rel
        top = base / sub if sub != "edits" else base
        total = n = 0
        if not top.is_dir():
            return 0, 0
        for dirpath, _dirs, files in os.walk(top):
            for f in files:
                try:
                    total += os.stat(os.path.join(dirpath, f)).st_size
                    n += 1
                except OSError:
                    pass
        return total, n

    def storage_view(self, fresh: bool = False) -> Dict[str, Any]:
        vol: Optional[Dict[str, int]] = None
        try:
            v = os.statvfs(self.content)
            total = v.f_blocks * v.f_frsize
            vol = {"totalBytes": total, "freeBytes": v.f_bavail * v.f_frsize,
                   "usedBytes": total - v.f_bfree * v.f_frsize}
        except (OSError, AttributeError):
            vol = None
        now = self.now()
        if fresh or now - self._size_cache[0] > 600:
            folders: Dict[str, Any] = {}
            for k in self.STORAGE_KINDS:
                paths = self._FOLDERS[k]
                b = n = 0
                for rel in paths:
                    x, y = self._folder_size(rel)
                    b, n = b + x, n + y
                folders[k] = {"paths": ["實驗室網站/" + r for r in paths], "bytes": b, "files": n}
            folders["backup"]["note"] = "Hub 的備份在 docker/LabControlHub/backups（Hub 控制台管理）"
            self._size_cache = (now, folders)
        locs = self._read("storage.json", None)
        return {"ok": True, "volume": vol, "folders": self._size_cache[1], "checkedAt": now,
                "locations": locs.get("locations") if isinstance(locs, dict) else None, "writable": self.writable()}

    def storage_put(self, user: Dict[str, Any], w: Dict[str, Any], locations: Any) -> Dict[str, Any]:
        if not self.is_staff(w):
            raise DataError(403, "只有工作人員可以改儲存位置", "forbidden")
        if not isinstance(locations, list) or not 1 <= len(locations) <= 6:
            raise DataError(400, "儲存位置要 1～6 個", "validation")
        clean, ids = [], set()
        for x in locations:
            if not isinstance(x, dict):
                raise DataError(400, "格式錯誤", "validation")
            lid, name = _text(x.get("id"), 40), _text(x.get("name"), 30)
            prov, quota = x.get("provider"), x.get("quotaGB")
            kinds = x.get("kinds") if isinstance(x.get("kinds"), list) else None
            if not re.fullmatch(r"[a-z0-9-]{1,40}", lid) or lid in ids or not name \
                    or prov not in ("nas", "google-drive", "other") or not isinstance(quota, (int, float)) \
                    or not 0 < quota <= 100000 or kinds is None or any(k not in self.STORAGE_KINDS for k in kinds) \
                    or not isinstance(x.get("active"), bool):
                raise DataError(400, "儲存位置的欄位不對", "validation")
            ids.add(lid)
            clean.append({"id": lid, "name": name, "provider": prov, "quotaGB": quota,
                          "kinds": [k for k in self.STORAGE_KINDS if k in kinds], "active": x["active"]})
        with self.lock:
            self._write("storage.json", {"locations": clean})
            self._audit(str(user.get("username") or ""), "storage", "", ", ".join(c["name"] for c in clean))
        return self.storage_view()

    # ---- 公開 ----
    def public(self) -> Dict[str, Any]:
        r = self.roster()
        base_cur = self.base()["current"]
        profiles, status, added = {}, {}, []
        for p in r["people"]:
            pid = p["id"]
            if p.get("status") == "alumni":
                status[pid] = "alumni"
            rec = self._read(f"profiles/{pid}.json", None)
            if isinstance(rec, dict) and isinstance(rec.get("data"), dict):
                d = dict(rec["data"])
                v = d.get("visible") or {}
                for k, fields in (("email", ("email",)), ("links", ("website", "github")), ("bio", ("bio",)),
                                  ("interests", ("interests",)), ("years", ("joinedYear", "graduatedYear")),
                                  ("avatar", ("avatar",))):
                    if not v.get(k):
                        for f in fields:
                            d[f] = ""
                profiles[pid] = {"data": d, "updatedAt": rec.get("updatedAt") or ""}
                if pid not in base_cur and pid not in self.base()["alumni"]:
                    added.append(pid)
        alumni = {}
        for i in self.alumni_ids():
            e = self._read(f"alumni/{i}.json", None)
            if isinstance(e, dict) and isinstance(e.get("current"), dict):
                alumni[i] = e["current"]
        return {"ok": True, "version": 1, "profiles": profiles, "status": status, "added": added, "alumni": alumni}
