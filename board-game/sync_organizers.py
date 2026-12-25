#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""UNITARY 桌遊收納產品線 — 狀態台帳同步器

用途
----
1. 由 ObsidianVault「桌遊資料庫」24 款「3D 打印／收納備註」→ board-game/organizers.json
2. **保留** 每款嘅 workflow 狀態（stage / 已量度尺寸 / 需求次數 / 價 / 進度紀錄）
   → 重跑唔會洗走手工更新嘅進度
3. 新增嘅遊戲自動用預設 stage 初始化

Stage 定義（由細到熟）
----------------------
候選     → 已列入名單，未排上做
待量度   → 已知痛點同設計方向，**下一步係量實盒尺寸**
已量度   → 盒內尺寸已量實（box_mm 有值）
設計中   → 建模／改緊
已打印   → 印咗，等組裝測試
已上架   → 已賣／已公開下載
暫停     → 唔做（例如原筆記寫明收納需求極低）

CLI
---
  python3 board-game/sync_organizers.py                # 同步（保留 workflow）
  python3 board-game/sync_organizers.py --status       # 印台帳摘要
  python3 board-game/sync_organizers.py --set splendor.stage=已量度 --set splendor.box_mm=270x270x70
  python3 board-game/sync_organizers.py --add-log splendor "2026-12-24 V3 一體成型設計完成"
"""
import argparse
import json
import re
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VAULT = Path("/Users/herry/Documents/ObsidianVault/30-Resource/Game-Design/桌遊資料庫")
OUT = REPO / "board-game/organizers.json"
SKIP = {"桌遊資料庫.md", "2026-10-22-旺角店貨架盤點.md"}

STAGES = ["候選", "待量度", "已量度", "設計中", "已打印", "已上架", "暫停"]
STAGE_ORDER = {s: i for i, s in enumerate(STAGES)}

# 已知事實（2026-12-24 核實）
# 注意：Splendor 嘅 270 × 270 × 70 係由筆記「約 27 × 27 × 7 cm」推算，
# 唔係量實盒（V1 記錄嘅原盒內部係 262 × 204 × 60mm），所以唔可以標示做「已量」。
# 全機亦搵唔到任何 3D 模型檔（STL/3MF/OBJ/F3D/STEP = 0），故未建模、未打印測試。
SEED = {
    "splendor": {
        "stage": "設計中", "box_measured": False,
        "box_mm": "", "cards_mm": "",
        "price": "定價待定", "demand": 0,
        "log": ["2026-12-24 V3 設計方案已出（未建模、未打印測試）；V1 實測記錄：90 張卡入卡套未壓實 41mm"],
    },
    "carcassonne": {
        "stage": "已上架", "box_measured": True,
        "box_mm": "45 × 45", "cards_mm": "",
        "price": "€2", "demand": 0,
        "log": ["2026-12-24 卡磚保護框 V9 已上架（Cults3D），45×45mm 夾合式，PETG，已過 9 次迭代"],
    },
}


def slug_of(en):
    s = en.lower().replace("the ", "").replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "game"


def grab(txt, pats):
    for p in pats:
        m = re.search(p, txt, re.S)
        if m:
            v = re.sub(r"\s+", " ", m.group(1)).strip().strip(" 「」")
            v = re.sub(r"^：", "", v)
            if v:
                return v
    return ""


def split_notes(sec):
    d = {
        "box": grab(sec, [r"盒尺寸[：:]?\s*([^\n]+)"]),
        "contents": grab(sec, [r"內容[：:]\s*([^\n]+)"]),
        "cards": grab(sec, [r"卡牌[：:]?\s*([^\n]+)"]),
        "pain": grab(sec, [r"收納(?:痛點|機會|重點)[：:]\s*(.+?)(?=\n-\s|\Z)"]),
        "design": grab(sec, [r"3D\s?打印(?:最值做|建議)[：:]\s*(.+?)(?=\n-\s|\Z)"]),
        "tolerance": grab(sec, [r"((?:公差|預留\s*0\.3|每個坑位預留\s*0\.3)[^。\n]*[。]?)"]),
        "shop": grab(sec, [r"店鋪用途[：:]\s*(.+?)(?=\n-\s|\Z)"]),
    }
    if not d["design"] and d["pain"] and re.search(r"3D\s?打印", d["pain"]):
        m = re.search(r"(.*?)(3D\s?打印.*)$", d["pain"], re.S)
        if m:
            d["pain"] = m.group(1).strip(" 。；、")
            d["design"] = re.sub(r"^3D\s?打印", "", m.group(2)).strip(" 。；、「」")
    if d["pain"] and len(d["pain"]) < 6 and d["design"]:
        d["pain"] = (d["pain"] + " " + d["design"]).strip()
        d["design"] = ""
    return d


def default_workflow(game_id, sec, box):
    """新遊戲嘅預設 workflow"""
    low = "需求極低" in sec or "需求低" in sec
    wf = {
        "stage": "暫停" if low else "待量度",
        "box_measured": False,
        "box_mm": "",
        "cards_mm": "",
        "demand": 0,
        "price": "",
        "priority": "低" if low else "中",
        "updated": date.today().isoformat(),
        "log": [],
    }
    if wf["stage"] == "暫停":
        wf["log"].append(f"{date.today().isoformat()} 原筆記寫明收納需求極低 → 暫停，唔排產能")
    return wf


def build():
    existing = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
            existing = {g["id"]: g for g in old}
        except Exception:
            existing = {}

    games = []
    for f in sorted(VAULT.glob("*.md")):
        if f.name in SKIP:
            continue
        t = f.read_text(encoding="utf-8")
        m = re.match(r"---\n(.*?)\n---\n", t, re.S)
        meta = {}
        if m:
            for ln in m.group(1).split("\n"):
                if ":" in ln:
                    k, v = ln.split(":", 1)
                    meta[k.strip()] = v.strip()
        i = t.find("## 3D 打印／收納備註")
        if i < 0:
            continue
        j = t.find("\n## ", i + 5)
        sec = t[i: j if j > 0 else len(t)].replace("## 3D 打印／收納備註", "").strip()
        if not sec.strip():
            continue
        d = split_notes(sec)
        en = meta.get("name_en", "") or f.stem
        zh = meta.get("title", "") or f.stem
        gid = slug_of(en)
        pl, pm = meta.get("players_min", ""), meta.get("players_max", "")
        box = d["box"]

        if gid in existing and existing[gid].get("workflow"):
            wf = dict(existing[gid]["workflow"])          # 保留手工狀態
        elif gid in SEED:
            wf = dict(SEED[gid])                          # 用已知事實初始化
        else:
            wf = default_workflow(gid, sec, box)
        wf.setdefault("stage", "待量度")
        wf.setdefault("box_measured", False)
        wf.setdefault("box_mm", "")
        wf.setdefault("cards_mm", "")
        wf.setdefault("demand", 0)
        wf.setdefault("price", "")
        wf.setdefault("priority", "中")
        wf.setdefault("log", [])
        wf.setdefault("updated", date.today().isoformat())
        wf["stage"] = wf["stage"] if wf["stage"] in STAGES else "候選"

        games.append({
            "id": gid, "zh": (zh.split(" ")[0] if zh else f.stem), "zh_full": zh, "en": en,
            "players": (f"{pl}–{pm}" if pl and pm else (pl or pm or "")),
            "playtime": meta.get("playtime_min", ""), "publisher": meta.get("publisher", ""),
            "year": meta.get("year", ""), "box": box,
            "box_verified": bool(box) and "未經核對" not in box and "未確認" not in box,
            "contents": d["contents"], "cards": d["cards"], "pain": d["pain"], "design": d["design"],
            "tolerance": d["tolerance"], "shop": d["shop"],
            "workflow": wf,
        })

    games.sort(key=lambda g: (STAGE_ORDER.get(g["workflow"]["stage"], 9),
                               {"高": 0, "中": 1, "低": 2}.get(g["workflow"]["priority"], 3),
                               g["en"]))
    OUT.write_text(json.dumps(games, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return games


def status(games):
    from collections import Counter
    c = Counter(g["workflow"]["stage"] for g in games)
    print(f"══ UNITARY 收納台帳（{len(games)} 款）══")
    for s in STAGES:
        n = c.get(s, 0)
        if n:
            print(f"  {s:6s} {n:2d} 款  " + "、".join(g["zh"] for g in games if g["workflow"]["stage"] == s))
    need = [g for g in games if g["workflow"]["stage"] == "待量度"]
    print(f"\n  下一步（量實盒尺寸）：{len(need)} 款待量 → " + "、".join(g["zh"] for g in need[:10]))
    print(f"  已量度 {sum(1 for g in games if g['workflow']['box_measured'])} 款 / 共 {len(games)} 款")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--add-log", nargs=2, action="append", default=[])
    args = ap.parse_args()

    if args.set or args.add_log:
        games = json.loads(OUT.read_text(encoding="utf-8"))
        by = {g["id"]: g for g in games}
        for spec in args.set:
            k, v = spec.split("=", 1)
            gid, field = k.rsplit(".", 1)
            g = by[gid]
            if field == "box_measured":
                g["workflow"][field] = v.lower() in ("1", "true", "yes")
            elif field == "demand":
                g["workflow"][field] = int(v)
            else:
                g["workflow"][field] = v
            g["workflow"]["updated"] = date.today().isoformat()
        for gid, txt in args.add_log:
            g = by[gid]
            g["workflow"].setdefault("log", []).append(f"{date.today().isoformat()} {txt}")
            g["workflow"]["updated"] = date.today().isoformat()
        OUT.write_text(json.dumps(games, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"✅ 已更新 {len(args.set)} 個欄位 + {len(args.add_log)} 條紀錄")
        status(games)
        return

    games = build()
    print(f"✅ {OUT.name}：{len(games)} 款（workflow 狀態已保留）")
    status(games)


if __name__ == "__main__":
    main()
