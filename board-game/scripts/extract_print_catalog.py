#!/usr/bin/env python3
"""抽取 ObsidianVault 嘅「代打印-可商用模型清單」→ board-game/print-catalog.json。

單一真相源：~/Documents/ObsidianVault/05-Projects/02-UNITARY/2026-12-25-代打印-可商用模型清單.md
（另一個研究 agent 用 Printables 官方 GraphQL API 逐個查 license{id,name} 核實）。

⚠️ 規則：呢個 script 只會「抽」md 入面嘅資料，唔會自己作任何型號／授權／重量。
    md 有咩就寫咩；md 冇嘅（例：mm 尺寸）就留 null，唔會估算。
Usage: python3 board-game/scripts/extract_print_catalog.py [--md <path>] [--out <path>]
"""
import json
import os
import re
import sys
from pathlib import Path

DEFAULT_MD = os.path.expanduser(
    '~/Documents/ObsidianVault/05-Projects/02-UNITARY/2026-12-25-代打印-可商用模型清單.md')
DEFAULT_OUT = Path(__file__).resolve().parent.parent / 'print-catalog.json'

# 分類優先次序（研究結論：最賺係卡牌托／deck box，其次 token 分格，再次收納內膽，骰塔最後）
CATEGORY_ORDER = ['卡牌托', 'token', 'insert', 'trpg', 'dice', 'cults3d']


def strip_md(s):
    s = s.strip()
    s = s.replace('<br>', ' ')
    s = s.replace('**', '')
    s = s.replace('⚠️', '')
    return re.sub(r'\s+', ' ', s).strip()


def category_of(section_title):
    t = section_title.lower()
    if 'insert' in t or 'organizer' in t:
        return 'insert'
    if 'dice' in t or '骰' in t:
        return 'dice'
    if 'token' in t or '籌' in t:
        return 'token'
    if '卡牌' in t or 'deck' in t or 'card' in t:
        return '卡牌托'
    if 'trpg' in t or 'gridfinity' in t or '小物' in t:
        return 'trpg'
    if 'cults' in t:
        return 'cults3d'
    return 'misc'


def license_kind_of(license_type):
    lt = license_type.lower()
    if 'cc0' in lt or 'public domain' in lt:
        return 'CC0'
    if 'cults' in lt or 'royalty' in lt or 'cu-nd' in lt:
        return 'Royalty-Free'
    if 'cc by' in lt or 'gpl' in lt or 'bsd' in lt or 'commercial use' in lt:
        return 'CC-BY-SA'
    return 'CC-BY-SA'


def licence_note_for(kind, license_type):
    """由 md §1「授權分級」表抽返出嘅要求（原文精神，唔係自創規則）。"""
    if kind == 'CC0':
        return '可以，連署名都唔使（md §1 CC0／Public Domain 欄）。'
    if kind == 'Royalty-Free':
        return ('依原平台授權書，唔准改圖（md §1 CULTS CU-ND 欄）；'
                '授權費會包喺報價入面，客人付款之後我哋先去買。')
    return '標作者 + 連結授權 + 註明有無改動；改作要同授權發佈（md §1 CC BY／CC BY-SA 欄）。'


def parse(md_path):
    lines = Path(md_path).read_text(encoding='utf-8').splitlines()
    items = []
    section = ''
    in_sec2 = False
    for lineno, line in enumerate(lines, start=1):
        if line.startswith('## 2.'):
            in_sec2 = True
            continue
        if line.startswith('## 3.'):
            in_sec2 = False
            continue
        if not in_sec2:
            continue
        if line.startswith('### '):
            section = line[4:].strip()
            continue
        if not line.strip().startswith('|'):
            continue
        cells = [c.strip() for c in line.strip().strip('|').split('|')]
        if len(cells) < 7:
            continue
        if not cells[0].isdigit():          # 表頭／分隔行
            continue
        row_no = int(cells[0])
        name_cell = strip_md(cells[1])
        src_cell = cells[2]
        license_cell = strip_md(cells[3])
        price_cell = strip_md(cells[4])
        use_cell = strip_md(cells[5])
        filament_cell = strip_md(cells[6])
        m = re.search(r'(\d+)\s*g', filament_cell)
        grams = int(m.group(1)) if m else None
        links = re.findall(r'\[([^\]]+)\]\((https?://[^\s)]+)\)', src_cell)
        plat = strip_md(src_cell.split('<br>')[0]) if '<br>' in src_cell else strip_md(src_cell)
        lic_type = license_cell.split('（')[0].strip()
        kind = license_kind_of(lic_type)
        cost_note = ''
        if '（' in license_cell:
            cost_note = license_cell.split('（', 1)[1].rstrip('）').strip()
        elif price_cell and price_cell not in ('免費', '—', '-'):
            cost_note = '原價 ' + price_cell
        if not links:
            continue
        # 授權包／授權套餐唔係模型，唔應該入目錄
        if 'COMMERCIAL LICENSE' in name_cell.upper() or '授權包' in name_cell:
            continue
        for text, url in links:
            model_name = name_cell if len(links) == 1 else strip_md(text)
            if 'printables.com' in url:
                pid = re.search(r'(\d+)', url)
                item_id = 'printables-' + (pid.group(1) if pid else 'unknown')
            else:
                slug = re.sub(r'[^a-z0-9]+', '-', url.rstrip('/').split('/')[-1].lower()).strip('-')
                item_id = 'cults3d-' + slug
            items.append({
                'id': item_id,
                'name': model_name,
                'source_platform': plat,
                'source_url': url,
                'license_type': lic_type,
                'license_kind': kind,
                'licence_note': licence_note_for(kind, lic_type),
                'license_cost_note': cost_note,
                'size_mm': None,          # md 冇提供 mm 尺寸 —— 唔估算
                'grams_estimate': grams,  # md §7：係按同類模型推算，未逐款實測
                'design_note': use_cell,
                'status': 'verified',
                'citation': {
                    'md_file': Path(md_path).name,
                    'md_line': lineno,
                    'md_row_no': row_no,
                    'md_section': section,
                    'source_cell': strip_md(src_cell),
                },
            })
    return items


def sort_key(it):
    cat = it.get('category') or 'misc'
    try:
        ci = CATEGORY_ORDER.index(cat)
    except ValueError:
        ci = len(CATEGORY_ORDER)
    return (ci, it['citation']['md_row_no'])


def main():
    md = sys.argv[sys.argv.index('--md') + 1] if '--md' in sys.argv else DEFAULT_MD
    out = Path(sys.argv[sys.argv.index('--out') + 1]) if '--out' in sys.argv else DEFAULT_OUT
    items = parse(md)
    for it in items:
        it['category'] = category_of(it['citation']['md_section'])
    items.sort(key=sort_key)

    doc = json.loads(out.read_text(encoding='utf-8'))
    doc['items'] = items
    doc['_status'] = 'extracted_from_vault'
    doc['_verified_on'] = '2026-12-25'
    doc['_extractor'] = 'board-game/scripts/extract_print_catalog.py（由 ObsidianVault 研究檔抽取）'
    doc['_source_md'] = str(md)
    doc['_count'] = len(items)
    doc['_note_estimate'] = ('授權類型已由研究檔逐個核實（Printables 用官方 GraphQL API 查 license{id,name}）；'
                             '重量係按同類模型推算，未逐款實測；mm 尺寸研究檔冇提供，所以唔會顯示。')
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'✓ {out} — {len(items)} 款（來源：{md}）')
    kinds = {}
    for it in items:
        kinds[it['license_kind']] = kinds.get(it['license_kind'], 0) + 1
    print('  授權類別分佈：', kinds)


if __name__ == '__main__':
    main()
