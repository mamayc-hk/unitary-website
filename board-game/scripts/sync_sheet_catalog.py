#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UNITARY 後台同步：Google Sheet（商品管理）＋ Obsidian 內容資料夾 → unitaryhk.com

流程
----
1. 拉公開 CSV（商品管理 Sheet）→ merge 入 board-game/print-catalog.json
   - 上架顯示 N → item['skip_render']=True（全站唔 render）；Y／空 → 還原上架
   - 售價 override → item['price_override']（留空 = 照克重×0.6）
   - 賣點一句 → item['blurb']（覆寫預設 design_note 顯示）
   - 排序 → item['sort_order']（細前排前）
   - ⚠️ author／source_url／license_type／status／grams_estimate 等誠實標示欄位一律唔掂
2. 掃 Obsidian 內容資料夾（~/Documents/ObsidianVault/UNITARY-網站/）
   - 遊戲/<gid>.md → frontmatter published/order 入 games.json；內文 → board-game/content/<gid>.md
   - 文章/<slug>.md → 重建 post/<slug>.html；published false → 落架（刪頁＋移出 blog-posts.json）
   - 用 _sync_manifest.json 對 sha：冇改嘅檔一律唔郁；frontmatter 壞 → 跳過該檔＋記錄（網站唔爛）
3. 跑 board-game/build_pages.py 重建
4. 有改先 commit（只 add 白名單路徑）＋ push origin main ＋ force push gh-pages
5. curl 驗證 CDN（90 秒內；未生效 = PENDING 警告，唔算失敗）

退出碼：0 = 成功／冇改；3 = Sheet 拉唔到；4 = build 失敗；6 = push 失敗
狀態：~/.hermes/unitary_sync_state.json（fail_streak 俾 cron 數連續失敗，4 次先通知）
"""
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

# ===== 設定 =====
SHEET_ID = "1YhlTSQkoxypAPXfLH9ODlBsZasVwV17Vu8Ejj9E9MsY"   # UNITARY 商品管理（公開檢視）
CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid=0"
SITE = "https://unitaryhk.com"
VAULT = Path.home() / "Documents" / "ObsidianVault" / "UNITARY-網站"
STATE = Path.home() / ".hermes" / "unitary_sync_state.json"
REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO / "board-game" / "print-catalog.json"
GAMES_JSON = REPO / "board-game" / "games.json"
BLOG_JSON = REPO / "board-game" / "blog-posts.json"
BUILD = REPO / "board-game" / "build_pages.py"
# 只准 add 呢啲路徑（數據＋生成物）—— source（build_pages.py 等）由人手/agent 任務自己 commit
ALLOW = ["board-game/print-catalog.json", "board-game/games.json", "board-game/blog-posts.json",
         "board-game/content", "board-game/print-images.json",
         "board-game/index.html", "print", "products", "downloads", "post", "blog"]
ALLOW += [str(p) for p in (REPO / "board-game").glob("*.html")]
TRUE_NO = {"N", "0", "FALSE", "NO", "否", "唔好", "OFF"}
TRUE_YES = {"Y", "1", "TRUE", "YES", "是", "OK", "ON", ""}

def out(msg):
    print(msg, flush=True)

def load_state():
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except Exception:
        return {"fail_streak": 0}

def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")

def sha(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:16]

def fail(st, code, why):
    st["fail_streak"] = int(st.get("fail_streak") or 0) + 1
    st["last_fail"] = {"at": datetime.now().isoformat(timespec="seconds"), "why": why, "exit": code}
    save_state(st)
    out(f"❌ {why}（連續失敗 {st['fail_streak']} 次）")
    sys.exit(code)

# ===== 1. Sheet CSV =====
def fetch_rows(st):
    try:
        req = urllib.request.Request(CSV_URL, headers={"User-Agent": "unitary-sync/1.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(raw)))
        rows = [[c.strip() for c in row] + [""] * (6 - len(row)) for row in rows if any(c.strip() for c in row)]
        if not rows or "model" not in rows[0][0]:
            raise ValueError(f"CSV 表頭唔對：{rows[0] if rows else '空'}")
        return raw, rows[1:]
    except Exception as e:
        fail(st, 3, f"Sheet CSV 拉唔到：{e}")

def _num(cell):
    c = re.sub(r"[hk$＄,\s，]", "", str(cell), flags=re.I)
    return float(c) if re.fullmatch(r"\d+(\.\d+)?", c) else None

def merge_catalog(rows, st):
    """Sheet 行 → print-catalog.json items。回傳 (改動摘要, 驗證 markers)。"""
    doc = json.loads(CATALOG.read_text(encoding="utf-8"))
    items = doc.get("items") or []
    by_name = {}
    for it in items:
        by_name[str(it.get("name") or "").strip()] = it
        by_name.setdefault(str(it.get("name") or "").strip().casefold(), it)
        by_name.setdefault(str(it.get("id") or "").strip(), it)
    changes, unmatched = [], []
    blurbs, gone = [], []
    seen = set()
    for row in rows:
        name, display, price, blurb, sortc, _memo = (row + [""] * 6)[:6]
        if not name:
            continue
        it = by_name.get(name) or by_name.get(name.casefold())
        if it is None or it.get("id") in seen:
            unmatched.append(name)
            continue
        seen.add(it.get("id"))
        disp = display.upper()
        if disp in TRUE_NO:
            if not it.get("skip_render"):
                it["skip_render"] = True
                changes.append(f"{name} 下架（顯示 N）")
                gone.append(name)
        elif disp in TRUE_YES:
            if it.pop("skip_render", None) is not None:
                changes.append(f"{name} 重新上架")
            it.pop("hidden", None)
        if price:
            v = _num(price)
            if v is None:
                unmatched.append(f"{name}（售價 override 唔識讀：「{price}」）")
            else:
                newv = int(v) if float(v).is_integer() else v
                if it.get("price_override") != newv:
                    old = it.get("price_override")
                    it["price_override"] = newv
                    changes.append(f"{name} 售價 override {old}→{newv}")
        elif it.pop("price_override", None) is not None:
            changes.append(f"{name} 售價 override 清除（照克重計）")
        if blurb:
            if it.get("blurb") != blurb:
                it["blurb"] = blurb
                changes.append(f"{name} 賣點更新")
                blurbs.append(blurb)
        elif it.pop("blurb", None) is not None:
            changes.append(f"{name} 賣點清除")
        if sortc:
            v = _num(sortc)
            if v is None:
                unmatched.append(f"{name}（排序唔識讀：「{sortc}」）")
            elif it.get("sort_order") != int(v):
                old = it.get("sort_order")
                it["sort_order"] = int(v)
                changes.append(f"{name} 排序 {old}→{int(v)}")
        elif it.pop("sort_order", None) is not None:
            changes.append(f"{name} 排序清除")
    if unmatched:
        st["unmatched"] = unmatched
    doc["_sheet_synced_at"] = datetime.now().isoformat(timespec="seconds")
    if changes:
        CATALOG.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return changes, {"blurbs": blurbs, "gone": gone}

# ===== 2. Obsidian 內容 =====
FM_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?(.*)\Z", re.S)

def parse_fm(text):
    m = FM_RE.match(text)
    if not m:
        raise ValueError("frontmatter 唔見咗（檔頂要有 --- ... ---）")
    meta = {}
    for ln in m.group(1).split("\n"):
        if not ln.strip() or ln.strip().startswith("#"):
            continue
        if ":" not in ln:
            raise ValueError(f"frontmatter 行唔識讀：「{ln}」")
        k, v = ln.split(":", 1)
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        meta[k.strip()] = v
    for req in ("published",):
        if req not in meta:
            raise ValueError(f"frontmatter 缺 {req}")
    if str(meta["published"]).lower() not in ("true", "false"):
        raise ValueError(f"published 要 true/false，而家係「{meta['published']}」")
    meta["published"] = str(meta["published"]).lower() == "true"
    return meta, m.group(2).strip("\n")

def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

def _md_inline(t):
    t = _esc(t)
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", t)
    t = re.sub(r"!\[([^\]]*)\]\(([^)]+)\)", r'<img src="\2" alt="\1" loading="lazy">', t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', t)
    return t

def md_body_to_html(body):
    """blog 文章用：一行 = 一段（同現有 post 頁一致）；<table> 等 HTML block 原樣保留。"""
    outl, buf, in_list = [], [], None
    def flush_para():
        nonlocal buf
        if buf:
            outl.append("<p>" + "<br>".join(_md_inline(x) for x in buf) + "</p>")
            buf = []
    def flush_list():
        nonlocal in_list
        if in_list:
            outl.append(f"</{in_list}>")
            in_list = None
    raw_buf = []
    for ln in body.split("\n"):
        s = ln.strip()
        if raw_buf:
            if not s:  # 空行 = raw HTML block 結束
                outl.append("\n".join(raw_buf))
                raw_buf = []
                continue
            raw_buf.append(ln)
            continue
        if s.startswith("<"):
            flush_para(); flush_list()
            raw_buf = [ln]
            continue
        if not s:
            flush_para(); flush_list()
            continue
        m = re.match(r"(#{2,4})\s+(.*)", s)
        if m:
            flush_para(); flush_list()
            n = len(m.group(1))
            outl.append(f"<h{n}>{_md_inline(m.group(2))}</h{n}>")
            continue
        if s.startswith("- "):
            flush_para()
            if in_list != "ul":
                flush_list(); outl.append("<ul>"); in_list = "ul"
            outl.append("<li>" + _md_inline(s[2:]) + "</li>")
            continue
        m = re.match(r"\d+\.\s+(.*)", s)
        if m:
            flush_para()
            if in_list != "ol":
                flush_list(); outl.append("<ol>"); in_list = "ol"
            outl.append("<li>" + _md_inline(m.group(1)) + "</li>")
            continue
        if s == "---":
            flush_para(); flush_list(); outl.append("<hr>")
            continue
        if s.startswith("> "):
            flush_para(); flush_list(); outl.append("<blockquote><p>" + _md_inline(s[2:]) + "</p></blockquote>")
            continue
        buf.append(s)  # 一行 = 一段
    if raw_buf:
        outl.append("\n".join(raw_buf))
    flush_para(); flush_list()
    return "\n".join(outl)

POST_TMPL = """<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>__TITLE__</title>
    <meta name="description" content="__DESC__">
    <meta property="og:title" content="__TITLE__">
    <meta property="og:description" content="__DESC__">
    <meta property="og:url" content="__URL__">
    <meta property="og:type" content="article">
    <meta name="twitter:card" content="summary">
    <link rel="canonical" href="__URL__">
    <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-5188483655597414" crossorigin="anonymous"></script>
    <link rel="stylesheet" href="../blog.css">
</head>
<body>
<div class="nav">
    <div class="nav-inner">
        <a href="../index.html"><img src="../logo.png" alt="UNITARY"></a>
    </div>
</div>
<div class="layout">
    <div class="main-content">
        <a href="../index.html" class="back">← 回網誌</a>
        <div class="date">__DATE__</div>
        <h1>__TITLE__</h1>
__BODY__
    </div>
    <div class="side-menu">
        <div class="side-box"><h3>關於</h3>
            <div class="about-text">
                <p><strong>Herry</strong> — 鍾意桌遊、鍾意 3D 打印、鍾意將諗法變成實體 game。</p>
                <p style="margin-top:8px;">UNITARY 係一個人一部 printer 開始嘅 project。將香港元素融入桌遊設計，STL 開放俾大家自己印自己玩。</p>
                <p style="margin-top:8px;">
                    <a href="https://instagram.com/unitary.hk" target="_blank">Instagram →</a>
                    &nbsp;·&nbsp;
                    <a href="https://cults3d.com/zh/y%C3%B2ngh%C3%B9/mamayc/s%C4%81nw%C3%A8i-m%C3%B3-x%C3%ADng" target="_blank">Cults3D →</a>
                </p>
            </div>
        </div>
        <div class="side-box">
            <h3>搜尋</h3>
            <input type="text" placeholder="搜尋文章..." onkeyup="if(event.key==='Enter'){let q=this.value.trim();if(q)window.location.href='https://www.google.com/search?q=site:unitaryhk.com+'+encodeURIComponent(q);}">
        </div>
        <div class="side-box">
            <h3>分類</h3>
            <div class="tag-list">
                <a href="?cat=product" onclick="alert('分類功能即將推出')">產品</a>
                <a href="?cat=review" onclick="alert('分類功能即將推出')">桌遊介紹</a>
                <a href="?cat=guide" onclick="alert('分類功能即將推出')">學習</a>
                <a href="?cat=unitary" onclick="alert('分類功能即將推出')">UNITARY</a>
            </div>
        </div>
        <div class="side-box"><h3>熱門文章</h3>
            <div class="side-rec">
                <a href="board-game-organizer-comparison.html">桌遊收納方案終極比較</a>
                <a href="start-3d-printing.html">新手 3D 打印懶人包</a>
                <a href="carcassonne-frame.html">卡卡頌保護框 v9 完成</a>
                <a href="splendor-organizer-design.html">Splendor 收納盒 V3 開發中</a>
            </div>
        </div>
    </div>
</div>

<div class="blog-footer">
    <p>© 2026 UNITARY &nbsp;·&nbsp; Design once. Print &amp; play forever. &nbsp;·&nbsp;
    <a href="../board-game/">← 開枱指南</a> &nbsp;·&nbsp;
    <a href="../print/">🖨️ 代打印服務</a> &nbsp;·&nbsp;
    <a href="../products/">🛒 產品</a> &nbsp;·&nbsp;
    <a href="../blog/">📖 部落格</a> &nbsp;·&nbsp;
    <a href="https://instagram.com/unitary.hk">Instagram</a> &nbsp;·&nbsp;
    <a href="../sitemap.xml">Sitemap</a></p>
</div>

</body>
</html>
"""

def _date_hk(iso):
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})", str(iso or ""))
    return f"{m.group(1)} 年 {int(m.group(2))} 月 {int(m.group(3))} 日" if m else str(iso or "")

def merge_content(st):
    """Obsidian md → content/*.md／games.json／post/*.html／blog-posts.json。回傳改動摘要。"""
    manifest_p = VAULT / "_sync_manifest.json"
    try:
        manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
    except Exception:
        manifest = {}
    changes, skipped = [], []
    games_doc = json.loads(GAMES_JSON.read_text(encoding="utf-8"))
    games = games_doc.get("games") or []
    blog_doc = json.loads(BLOG_JSON.read_text(encoding="utf-8"))
    posts = blog_doc.setdefault("posts", [])

    for sub, kind in (("遊戲", "game"), ("文章", "post")):
        d = VAULT / sub
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.md")):
            key = f"{sub}/{f.name}"
            cur = sha(f.read_text(encoding="utf-8"))
            if manifest.get(key, {}).get("sha") == cur:
                continue  # 冇改 → 唔郁
            stem = f.stem
            try:
                meta, body = parse_fm(f.read_text(encoding="utf-8"))
            except Exception as e:
                skipped.append(f"{key}：{e}")
                continue
            if kind == "game":
                g = next((x for x in games if x.get("id") == stem), None)
                if g is None:
                    skipped.append(f"{key}：games.json 冇 {stem} 呢款")
                    continue
                old_pub = g.get("published", True)
                g["published"] = meta["published"]
                if old_pub != meta["published"]:
                    changes.append(f"遊戲 {stem} {'上架' if meta['published'] else '落架'}")
                if "order" in meta:
                    try:
                        v = int(float(meta["order"]))
                        if g.get("order") != v:
                            changes.append(f"遊戲 {stem} 排序 {g.get('order')}→{v}")
                            g["order"] = v
                    except ValueError:
                        skipped.append(f"{key}：order 唔識讀「{meta['order']}」")
                (REPO / "board-game" / "content" / f"{stem}.md").write_text(body + "\n", encoding="utf-8")
                changes.append(f"遊戲 {stem} 內文更新")
            else:
                slug = re.fullmatch(r"[a-z0-9-]+", str(meta.get("slug") or "")) and meta["slug"] or stem
                p = next((x for x in posts if x.get("slug") == slug), None)
                if not meta["published"]:
                    pg = REPO / "post" / f"{slug}.html"
                    if pg.exists():
                        pg.unlink()
                        changes.append(f"文章 {slug} 落架（頁面移除）")
                    if p:
                        posts.remove(p)
                        changes.append(f"文章 {slug} 移出 blog 列表")
                else:
                    html = (POST_TMPL.replace("__TITLE__", _esc(str(meta.get("title") or stem)))
                            .replace("__DESC__", _esc(str(meta.get("desc") or "")))
                            .replace("__URL__", f"{SITE}/post/{slug}.html")
                            .replace("__DATE__", _date_hk(meta.get("date")))
                            .replace("__BODY__", md_body_to_html(body)))
                    (REPO / "post" / f"{slug}.html").write_text(html, encoding="utf-8")
                    entry = {"slug": slug, "title": str(meta.get("title") or stem),
                             "date": str(meta.get("date") or ""), "category": str(meta.get("category") or ""),
                             "desc": str(meta.get("desc") or ""),
                             "related_games": (p or {}).get("related_games", "[]")}
                    if p:
                        p.update(entry)
                    else:
                        posts.append(entry)
                    changes.append(f"文章 {slug} 更新／上架")
            manifest[key] = {"sha": cur, "applied_at": datetime.now().isoformat(timespec="seconds")}
    # games.json／blog-posts.json 有變先寫
    for path, doc in ((GAMES_JSON, games_doc), (BLOG_JSON, blog_doc)):
        cur_disk = path.read_text(encoding="utf-8")
        new = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
        if cur_disk != new and any(c.startswith(("遊戲", "文章")) for c in changes):
            path.write_text(new, encoding="utf-8")
    manifest_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    if skipped:
        st["skipped"] = skipped
    return changes, skipped

# ===== 3-5. build / git / verify =====
def run(cmd, cwd=None, timeout=180):
    return subprocess.run(cmd, cwd=cwd or REPO, capture_output=True, text=True, timeout=timeout)

def git_retry(args, tries=4):
    for i in range(tries):
        r = run(["git"] + args)
        if r.returncode == 0:
            return r
        if "index.lock" in (r.stderr or "") and i < tries - 1:
            time.sleep(4)
            continue
        return r
    return r

def main():
    st = load_state()
    csv_raw, rows = fetch_rows(st)
    # 冇改 → 靜默退出（唔好出空 commit）
    md_shas = []
    if VAULT.is_dir():
        for d in ("遊戲", "文章"):
            md_shas += [sha(p.read_text(encoding="utf-8")) for p in sorted((VAULT / d).glob("*.md"))]
    sig = sha(csv_raw + "|" + "|".join(md_shas))
    if st.get("last_inputs_sha") == sig:
        st["fail_streak"] = 0
        save_state(st)
        return  # 完全靜默

    cat_changes, markers = merge_catalog(rows, st)
    con_changes, skipped = merge_content(st)
    changes = cat_changes + con_changes

    b = run([sys.executable, str(BUILD)], timeout=240)
    if b.returncode != 0:
        st["last_build_tail"] = (b.stdout + b.stderr)[-1500:]
        fail(st, 4, "build_pages.py 失敗")

    staged = []
    r = run(["git", "status", "--porcelain", "--"] + ALLOW)
    for ln in (r.stdout or "").split("\n"):
        if ln.strip():
            staged.append(ln[3:].strip().strip('"'))
    if not staged and not changes:
        st["last_inputs_sha"] = sig
        st["fail_streak"] = 0
        save_state(st)
        return
    msg = "商品／內容同步（Sheet＋Obsidian 後台）：" + "；".join(changes[:4]) + ("…" if len(changes) > 4 else "")
    r = git_retry(["add", "--"] + ALLOW)
    if r.returncode != 0:
        fail(st, 6, f"git add 失敗：{r.stderr[-300:]}")
    r = git_retry(["commit", "-m", msg])
    if r.returncode != 0:
        if "nothing to commit" in (r.stdout or ""):
            st["last_inputs_sha"] = sig
            save_state(st)
            return
        fail(st, 6, f"git commit 失敗：{(r.stderr or r.stdout)[-300:]}")
    sha_h = run(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()
    r1 = git_retry(["push", "origin", "main"])
    if r1.returncode != 0:
        fail(st, 6, f"push main 失敗：{r1.stderr[-300:]}")
    r2 = git_retry(["push", "--force", "origin", "main:gh-pages"])
    if r2.returncode != 0:
        fail(st, 6, f"push gh-pages 失敗：{r2.stderr[-300:]}")

    # 驗證（90 秒預算；未生效 = PENDING 警告，唔算失敗）
    verify = "PENDING"
    page_urls = [f"{SITE}/print/"]
    for slug in re.findall(r"文章 (\S+) 更新", "；".join(changes)):
        page_urls.append(f"{SITE}/post/{slug}.html")
    for gid in re.findall(r"遊戲 (\S+) 內文更新", "；".join(changes)):
        page_urls.append(f"{SITE}/board-game/{gid}.html")
    gone_names = [n for n in markers.get("gone", []) if n]
    blurb_marks = [_esc(b) for b in markers.get("blurbs", []) if b]
    gone_marks = [_esc(n) for n in gone_names]
    for _ in range(4):
        time.sleep(22)
        try:
            ok_all = True
            pages = {}
            for u in page_urls:
                with urllib.request.urlopen(u, timeout=20) as resp:
                    pages[u] = resp.read().decode("utf-8", "replace")
            m_ = re.search(r'可印模型目錄(.|\n)*?授權類別點睇', pages.get(page_urls[0], ""), re.S)
            cat_html = m_.group(0) if m_ else pages.get(page_urls[0], "")
            for mk in blurb_marks:
                if mk not in cat_html:
                    ok_all = False
            for nm in gone_marks:
                if nm in cat_html:
                    ok_all = False
            if ok_all:
                verify = "OK"
                break
        except Exception:
            pass
    st.update({"fail_streak": 0, "last_ok": datetime.now().isoformat(timespec="seconds"),
               "last_inputs_sha": sig, "last_commit": sha_h, "verify": verify,
               "last_changes": changes})
    save_state(st)
    out(f"✅ 同步完成 {sha_h}（{len(changes)} 項）：{'；'.join(changes[:5])}{'…' if len(changes) > 5 else ''}")
    out(f"{'✅ CDN 已生效' if verify == 'OK' else '⚠️ CDN 驗證 PENDING（push 已完成，通常 1-2 分鐘內生效）'}")

if __name__ == "__main__":
    main()
