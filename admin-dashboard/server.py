#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UNITARY 後台 — 本機可視化 dashboard（Python stdlib only，bind 127.0.0.1:7788）

商品：讀 board-game/print-catalog.json → 卡片列表；儲存＝POST Google Apps Script Web App
      （寫入商品管理 Sheet 對應行）→ 背景觸發 board-game/scripts/sync_sheet_catalog.py
      → 一分鐘內 commit＋push＋CDN 驗證。
教學：直接讀寫 ~/Documents/ObsidianVault/UNITARY-網站/嘅 遊戲／文章 md
      （frontmatter 保留，只改 title／內文）；md→html 預覽直接 import sync script 嗰套 converter。
訂單：私人訂單 Sheet 入口（唔拉數據）。
設定：Apps Script Web App URL 存 ~/.hermes/unitary_admin_config.json（chmod 600）。

⚠️ 呢個 server 唔會改 sync_sheet_catalog.py、唔會掂 cron —— 佢哋照運作。
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = 7788
HERE = Path(__file__).resolve().parent
REPO = HERE.parent                       # .../unitary-website
SCRIPTS = REPO / "board-game" / "scripts"
CATALOG = REPO / "board-game" / "print-catalog.json"
SERVICE = REPO / "board-game" / "print-service.json"
IMG_DIR = REPO / "print" / "img"
VAULT = Path.home() / "Documents" / "ObsidianVault" / "UNITARY-網站"
CONFIG = Path.home() / ".hermes" / "unitary_admin_config.json"
SYNC_STATE = Path.home() / ".hermes" / "unitary_sync_state.json"
SYNC_SCRIPT = SCRIPTS / "sync_sheet_catalog.py"
ORDERS_SHEET_URL = "https://docs.google.com/spreadsheets/d/1mvJTrJJ_3HzfTDA0V3OtiW6TEaCLlgSqJrsVF3mrY70/"
KINDS = ("遊戲", "文章")
NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\- ]*\.md")

# md→html / frontmatter 解析直接用 sync script 嗰套（一致保證）
_spec = importlib.util.spec_from_file_location("unitary_sync", str(SYNC_SCRIPT))
if _spec is None or _spec.loader is None:
    raise RuntimeError(f"載入唔到 sync script：{SYNC_SCRIPT}")
SYNC = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(SYNC)


class ApiError(Exception):
    pass


def _now():
    return datetime.now().isoformat(timespec="seconds")


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as e:
        raise ApiError(f"讀 {path} 失敗：{e}")


def unit_rate():
    """內部每克價（同 build_pages.py 一致：PETG 優先，冇就用 PLA，再冇 0.6）。"""
    pg = (load_json(SERVICE).get("per_gram") or {})
    r = pg.get("petg") if pg.get("petg") is not None else pg.get("pla")
    return float(r) if r is not None else 0.6


# ===== 商品 =====
def products_payload():
    doc = load_json(CATALOG)
    rate = unit_rate()
    out = []
    for it in doc.get("items") or []:
        grams = int(it.get("grams_estimate") or 0)
        default_price = int(grams * rate + 0.5)
        ov = it.get("price_override")
        img = IMG_DIR / f"{it.get('id')}.jpg"
        out.append({
            "id": it.get("id"), "model": it.get("name"),
            "category": it.get("category") or "", "grams": grams,
            "image": f"/img/{it.get('id')}.jpg" if img.exists() else None,
            "price_default": default_price,
            "price_override": ov,
            "price_current": int(round(float(ov))) if ov else default_price,
            "display": not it.get("skip_render"),
            "blurb": it.get("blurb") or "",
            "sort_order": it.get("sort_order"),
            "status": it.get("status") or "",
            "first_batch": bool(it.get("first_batch")),
            "license_type": it.get("license_type") or "",
            "author": it.get("author") or "",
            "source_url": it.get("source_url") or "",
            "can_modify": it.get("can_modify"),
        })
    out.sort(key=lambda x: (x["sort_order"] is None,
                            x["sort_order"] or 0,
                            (x["model"] or "").lower()))
    return out


def validate_product_save(payload):
    pid = str(payload.get("id") or "").strip()
    model = str(payload.get("model") or "").strip()
    if not pid or not model:
        raise ApiError("缺少 id／model")
    known = {it["id"]: it["model"] for it in products_payload()}
    if pid not in known:
        raise ApiError(f"唔認得呢款商品 id：{pid}")
    display = payload.get("display")
    if not isinstance(display, bool):
        raise ApiError("display 要係 true/false")
    ov = payload.get("price_override")
    if ov in ("", None):
        ov_out = ""
    else:
        try:
            v = float(str(ov).replace("HK$", "").replace("$", "").replace(",", "").strip())
        except ValueError:
            raise ApiError(f"售價要係數字，而家係「{ov}」")
        if not (0 < v < 100000):
            raise ApiError(f"售價要係 0 至 100000 之間，而家係 {v}")
        ov_out = int(round(v))
    sort = payload.get("sort")
    if sort in ("", None):
        sort_out = ""
    else:
        try:
            sv = float(str(sort).strip())
        except ValueError:
            raise ApiError(f"排序要係整數，而家係「{sort}」")
        if sv < 0 or sv != int(sv):
            raise ApiError(f"排序要係 ≥0 整數，而家係 {sort}")
        sort_out = int(sv)
    blurb = str(payload.get("blurb") or "").strip()
    if len(blurb) > 120:
        raise ApiError("賣點一句上限 120 字（而家 " + str(len(blurb)) + "）")
    return {
        "model": known[pid],          # Sheet 用商品名做鎖匙
        "display": "N" if not display else "Y",
        "price_override": ov_out,
        "blurb": blurb,
        "sort": sort_out,
    }


def post_to_script(url, payload, timeout=30):
    """POST JSON 去 Apps Script Web App（自動跟 302 redirect；回應要係 JSON）。"""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"Content-Type": "application/json",
                                          "User-Agent": "unitary-admin-dashboard/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", "replace")
    try:
        return json.loads(raw)
    except Exception:
        return {"ok": False, "error": f"Apps Script 回應唔係 JSON（前 200 字）：{raw[:200]}"}


# ===== 同步 runner（背景，一次一個，protect git lock）=====
class SyncRunner:
    def __init__(self):
        self._lock = threading.Lock()
        self._running = False
        self._pending = False
        self.last = {"state": "idle", "when": None, "detail": "未跑過", "attempts": 0}

    def snapshot(self):
        with self._lock:
            running, snap = self._running, dict(self.last)
        st = {}
        if SYNC_STATE.exists():
            try:
                st = json.loads(SYNC_STATE.read_text(encoding="utf-8"))
            except Exception:
                st = {}
        snap["running"] = running
        snap["sheet_state"] = {k: st.get(k) for k in
                               ("last_ok", "last_commit", "verify", "last_changes",
                                "fail_streak", "last_fail")}
        return snap

    def trigger(self, why=""):
        with self._lock:
            if self._running:
                self._pending = True
                return {"queued": True}
            self._running = True
        self.last = {"state": "running", "when": _now(), "detail": why or "手動觸發", "attempts": 0}
        threading.Thread(target=self._run, args=(why,), daemon=True).start()
        return {"started": True}

    def _run(self, why):
        result = dict(self.last)
        try:
            for attempt in range(1, 5):
                result["attempts"] = attempt
                p = subprocess.run([sys.executable, str(SYNC_SCRIPT)], cwd=str(REPO),
                                   capture_output=True, text=True, timeout=600)
                out = ((p.stdout or "") + (p.stderr or "")).strip()
                if "✅" in out:
                    result.update({"state": "done", "detail": out.splitlines()[-1][:400]})
                    break
                if p.returncode != 0:
                    result.update({"state": "error", "detail": (out or f"exit {p.returncode}")[-400:]})
                    break
                if attempt < 4:
                    time.sleep(10)
            else:
                result.update({"state": "pending",
                               "detail": "4 次都偵測唔到改動（Sheet 未生效或冇嘢要同步）；cron 30 分鐘內會再試"})
        except Exception as e:
            result.update({"state": "error", "detail": str(e)[:400]})
        finally:
            with self._lock:
                self._running = False
                queued = self._pending
                self._pending = False
            self.last = result
            if queued:
                self.trigger("排隊任務")


RUNNER = SyncRunner()


# ===== 教學內容 =====
def _fm_meta(text):
    """fm 內文 → dict（同 sync script parse_fm 語意，但唔鬧缺 published）。"""
    m = SYNC.FM_RE.match(text)
    if not m:
        return {}, "", False
    meta = {}
    for ln in m.group(1).split("\n"):
        if not ln.strip() or ln.strip().startswith("#"):
            continue
        if ":" not in ln:
            continue
        k, v = ln.split(":", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        meta[k.strip()] = v
    return meta, m.group(2).strip("\n"), True


def content_list():
    out = {}
    for kind in KINDS:
        items = []
        d = VAULT / kind
        if d.is_dir():
            for f in sorted(d.glob("*.md")):
                try:
                    raw = f.read_text(encoding="utf-8")
                except Exception:
                    continue
                meta, _body, fm_ok = _fm_meta(raw)
                pub = str(meta.get("published")).lower()
                items.append({
                    "name": f.name, "title": meta.get("title") or f.stem,
                    "published": pub == "true" if pub in ("true", "false") else None,
                    "order": int(float(meta["order"])) if str(meta.get("order") or "").replace(".", "", 1).isdigit() else None,
                    "slug": meta.get("slug") or "", "date": meta.get("date") or "",
                    "category": meta.get("category") or "", "desc": meta.get("desc") or "",
                    "fm_ok": fm_ok,
                })
        out[kind] = items
    return out


def _safe_content_path(kind, name):
    if kind not in KINDS:
        raise ApiError(f"kind 要係 {'／'.join(KINDS)}")
    if not NAME_RE.fullmatch(name) or ".." in name or "/" in name:
        raise ApiError(f"檔名唔啱：{name}")
    p = VAULT / kind / name
    if not p.exists():
        raise ApiError(f"搵唔到 {kind}/{name}")
    return p


def content_file(kind, name):
    p = _safe_content_path(kind, name)
    raw = p.read_text(encoding="utf-8")
    meta, body, fm_ok = _fm_meta(raw)
    return {"kind": kind, "name": name, "raw": raw, "title": meta.get("title") or "",
            "body": body, "meta": meta, "fm_ok": fm_ok,
            "published": str(meta.get("published")).lower() == "true"}


def save_content(payload):
    kind = str(payload.get("kind") or "")
    name = str(payload.get("name") or "")
    p = _safe_content_path(kind, name)
    raw = p.read_text(encoding="utf-8")
    mode = payload.get("mode") or "structured"
    sync = payload.get("sync", True)
    if mode == "raw":
        new_raw = str(payload.get("raw") or "")
        if SYNC.FM_RE.match(new_raw) is None:
            raise ApiError("raw 儲存都要有 frontmatter（檔頂 --- ... ---），否則 sync 會跳過")
        new_raw = new_raw.rstrip("\n") + "\n"
        SYNC.parse_fm(new_raw)      # 覺得要 published:true/false
    else:
        m = SYNC.FM_RE.match(raw)
        if m is None:
            raise ApiError("呢個檔 frontmatter 壞咗，只可以用 raw 模式儲存")
        title = str(payload.get("title") or "").strip().replace("\n", " ")
        body = str(payload.get("body") or "").replace("\r\n", "\n").strip("\n")
        if not title:
            raise ApiError("title 唔可以空")
        out_lines, done = [], False
        for ln in m.group(1).split("\n"):
            if not done and ln.split(":", 1)[0].strip() == "title":
                out_lines.append("title: " + title)
                done = True
            else:
                out_lines.append(ln)
        if not done:
            out_lines.insert(0, "title: " + title)
        new_raw = "---\n" + "\n".join(out_lines) + "\n---\n\n" + body + "\n"
        meta2, _ = SYNC.parse_fm(new_raw)   # published 等欄位原封不動先過到
    if new_raw == raw:
        return {"ok": True, "changed": False, "msg": "內容冇變，唔使同步"}
    p.write_text(new_raw, encoding="utf-8")
    if sync:
        RUNNER.trigger(f"教學內容：{kind}/{name}")
    return {"ok": True, "changed": True, "msg": f"已寫入 {kind}/{name}"}


# ===== 設定 =====
def config_read():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def config_write(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    try:
        os.chmod(CONFIG, 0o600)
    except OSError:
        pass


def script_url():
    u = str(config_read().get("apps_script_url") or "").strip()
    return u or None


def check_script_url(u):
    u = str(u or "").strip()
    if not u:
        return None
    if u.startswith(("https://script.google.com/", "http://127.0.0.1", "http://localhost")):
        return u
    raise ApiError("URL 要係 https://script.google.com/... 開頭（本機測試可以先 http://127.0.0.1）")


# ===== HTTP =====
CONTENT_TYPES = {".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                 ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml",
                 ".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".ico": "image/x-icon"}


class Handler(BaseHTTPRequestHandler):
    server_version = "UnitaryAdmin/1.0"

    def log_message(self, format, *args):
        sys.stdout.write("[%s] %s\n" % (_now(), format % args))

    # ---- helpers ----
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def _file(self, path):
        p = Path(path)
        if not p.is_file():
            return self._json({"ok": False, "error": "404"}, 404)
        ctype = CONTENT_TYPES.get(p.suffix.lower(), "application/octet-stream")
        self._send(200, p.read_bytes(), ctype)

    def _payload(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 2_000_000:
            raise ApiError("Request body 空白或太大")
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except json.JSONDecodeError as e:
            raise ApiError(f"JSON 壞咗：{e}")

    # ---- routes ----
    def do_GET(self):
        try:
            path = urllib.parse.urlparse(self.path).path
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if path == "/" or path == "/index.html":
                return self._file(HERE / "templates" / "index.html")
            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                if "/" in rel or ".." in rel:
                    return self._json({"ok": False, "error": "404"}, 404)
                return self._file(HERE / "static" / rel)
            if path.startswith("/img/"):
                nm = urllib.parse.unquote(path[len("/img/"):])
                if not re.fullmatch(r"[\w\-. ]+\.(jpg|jpeg|png|webp)", nm):
                    return self._json({"ok": False, "error": "404"}, 404)
                return self._file(IMG_DIR / nm)
            if path == "/api/ping":
                return self._json({"ok": True, "now": _now()})
            if path == "/api/products":
                return self._json({"ok": True, "connected": bool(script_url()),
                                   "rate": unit_rate(), "products": products_payload()})
            if path == "/api/content":
                return self._json({"ok": True, "kinds": content_list()})
            if path == "/api/content/file":
                return self._json({"ok": True, "file": content_file(
                    (qs.get("kind") or [""])[0], (qs.get("name") or [""])[0])})
            if path == "/api/sync/status":
                return self._json({"ok": True, "sync": RUNNER.snapshot()})
            if path == "/api/setup/status":
                u = script_url()
                return self._json({"ok": True, "connected": bool(u), "url": u})
            if path == "/api/setup/code":
                code = (HERE / "apps_script.js").read_text(encoding="utf-8")
                return self._json({"ok": True, "code": code})
            return self._json({"ok": False, "error": "404"}, 404)
        except ApiError as e:
            return self._json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            return self._json({"ok": False, "error": f"伺服器錯誤：{e}"}, 500)

    def do_POST(self):
        try:
            path = urllib.parse.urlparse(self.path).path
            payload = self._payload()
            if path == "/api/products/save":
                out = validate_product_save(payload)
                url = script_url()
                if not url:
                    return self._json({"ok": False, "connected": False,
                                       "error": "未連接 Apps Script —— 去「設定」頁跟精靈一次過搞掂"})
                resp = post_to_script(url, out)
                if resp.get("ok"):
                    if payload.get("sync", True):
                        RUNNER.trigger(f"商品：{out['model']}")
                    return self._json({"ok": True, "sheet": resp})
                return self._json({"ok": False, "error": str(resp.get("error") or "Apps Script 回報失敗"),
                                   "sheet": resp})
            if path == "/api/content/save":
                return self._json({"ok": True, **save_content(payload)})
            if path == "/api/preview":
                body = str(payload.get("body") or "")
                return self._json({"ok": True, "html": SYNC.md_body_to_html(body)})
            if path == "/api/sync/run":
                return self._json({"ok": True, **RUNNER.trigger(payload.get("why") or "手動觸發")})
            if path == "/api/setup/url":
                u = check_script_url(payload.get("url"))
                cfg = config_read()
                if u:
                    cfg["apps_script_url"] = u
                    cfg["set_at"] = _now()
                    config_write(cfg)
                    return self._json({"ok": True, "connected": True, "url": u})
                cfg.pop("apps_script_url", None)
                config_write(cfg)
                return self._json({"ok": True, "connected": False})
            if path == "/api/setup/test":
                u = check_script_url(payload.get("url") or script_url())
                if not u:
                    return self._json({"ok": False, "error": "未設定 URL"})
                resp = post_to_script(u, {"action": "ping"})
                if resp.get("ok"):
                    return self._json({"ok": True, "reply": resp})
                return self._json({"ok": False, "error": str(resp.get("error") or "ping 失敗"), "reply": resp})
            return self._json({"ok": False, "error": "404"}, 404)
        except ApiError as e:
            return self._json({"ok": False, "error": str(e)}, 400)
        except Exception as e:
            return self._json({"ok": False, "error": f"伺服器錯誤：{e}"}, 500)


def main():
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"⚠️  Port {PORT} 已被佔用 —— 後台應該已經行緊，開 http://127.0.0.1:{PORT} 就得。")
        sys.exit(1)
    srv.daemon_threads = True
    print(f"✅ UNITARY 後台行緊：http://127.0.0.1:{PORT}")
    print("   關呢個 Terminal 視窗 ＝ 停後台。商品／教學儲存會即刻觸發同步上網。")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
