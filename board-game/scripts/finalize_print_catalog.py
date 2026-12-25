#!/usr/bin/env python3
"""finalize：為 catalogue 每款補齊 kind / author 出處 / attribution_text（可重跑）。

出處來源（全部係可追溯嘅原資料，唔會自己作名）：
  · Printables 款：author 來自 board-game/scripts/fetch_printables_authors.py（官方 GraphQL API user.handle）
  · Cults3D 款：author 來自研究檔 §2.7 Clan 設計清單 / §2 授權欄（Odd Dice Pack 則係模型頁 Design author）
  · kind：licensed = 第三方有授權模型；original = UNITARY 自己原創設計（暫時未有）

⚠️ 冇 author / source_url / license_type 嘅款 → status 轉 pending，唔會上架。
Usage: python3 board-game/scripts/finalize_print_catalog.py
"""
import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parent.parent / 'print-catalog.json'

# Cults3D 嘅設計者（出處：研究檔 §2.7 Ike's Creations Clan 設計清單 / §2 第 41 項授權欄 / 模型頁 Design author）
CULTS3D_AUTHORS = {
    'cults3d-the-quacks-of-quedlinburg-mega-box-board-game-organizer-complete-organizer':
        ("Ike's Creations", '研究檔 §2.7（Ike\'s Creations Premium Commercial Subscription Clan 設計清單）'),
    'cults3d-turn-tracker-tokens-mansions-of-madness':
        ("Ike's Creations", '研究檔 §2.7（Clan 設計清單：Turn Tracker Tokens - Mansions of Madness）'),
    'cults3d-ruby-sack-the-quacks-of-quedlinburg':
        ("Ike's Creations", '研究檔 §2.7（Clan 設計清單：Ruby Sack｜The Quacks of Quedlinburg）'),
    'cults3d-base-game-organizer-the-quacks-of-quedlinburg-complete-organizer':
        ("Ike's Creations", '研究檔 §2.7（Clan 設計清單：BASE GAME Organizer｜The Quacks of Quedlinburg）'),
    'cults3d-odd-dice-pack-royalty-free-version':
        ('SharedogMiniatures', 'Cults3D 模型頁（Design author 欄，Design number 1120651）'),
    'cults3d-board-game-toy-coins':
        ('deemoss', '研究檔 §2 第 41 項（授權欄：作者 deemoss）'),
}

ATTRIBUTION_TEMPLATE = '設計：{author}（來源：{platform}，{license}）'


def main():
    doc = json.loads(CATALOG.read_text(encoding='utf-8'))
    missing = []
    for it in doc.get('items', []):
        it['kind'] = 'licensed'
        iid = it.get('id') or ''
        if not it.get('author') and iid in CULTS3D_AUTHORS:
            author, src = CULTS3D_AUTHORS[iid]
            it['author'] = author
            it['author_source'] = src
        # 出處三項齊先可以上架：author / source_url / license_type
        gaps = [k for k in ('author', 'source_url', 'license_type') if not it.get(k)]
        if gaps:
            it['status'] = 'pending'
            missing.append({'id': iid, 'name': it.get('name'), '缺': gaps})
        else:
            it['status'] = 'verified'
            it['attribution_text'] = ATTRIBUTION_TEMPLATE.format(
                author=it['author'], platform=it.get('source_platform') or '原平台',
                license=it.get('license_type') or '授權未填')
            it['attribution_line'] = ('Design: {author} / {name} / License: {license} / {url}'.format(
                author=it['author'], name=it.get('name') or '', license=it.get('license_type') or '',
                url=it.get('source_url') or ''))
    doc['original_items'] = []
    doc['_original_note'] = ('kind=original = UNITARY 自己原創設計（零授權包袱、可以授權出去收版稅）。'
                             '暫時未有原創模型上架，所以呢一段係空嘅。')
    doc['_kinds_note'] = ('kind=licensed = 第三方有商業授權嘅模型（必須有 author / source_url / license_type '
                           '先可以上架）。')
    doc['_missing_attribution'] = missing
    CATALOG.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    on = sum(1 for i in doc['items'] if i.get('status') == 'verified')
    print('✓ 可上架 %d 款，待核實 %d 款' % (on, len(doc['items']) - on))
    for m in missing:
        print('  · 缺 %s：%s（%s）' % ('、'.join(m['缺']), m['name'], m['id']))


if __name__ == '__main__':
    main()
