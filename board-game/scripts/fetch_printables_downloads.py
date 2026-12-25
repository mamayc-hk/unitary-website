#!/usr/bin/env python3
"""由 Printables 官方 GraphQL API 抓 catalogue 每款嘅「下載數」（downloadCount）。

背景：Printables 網頁畀 Cloudflare 擋住，直接抓頁面會 403；但官方 GraphQL API
（api.printables.com/graphql/）開放。呢個 script 用 alias batch（一次 query 帶
15 個 print(id:...) root field）逐批查 downloadCount，然後寫返入
print-catalog.json（downloads + downloads_note）+ _downloads_ranking 摘要。

⚠️ 只會抄 API 回嚟嘅數，查唔到就留 null（唔會估、唔會用 0 假冒）。
非 Printables 平台（例如 Cults3D）冇 Printables model id → downloads = null。

Usage: python3 board-game/scripts/fetch_printables_downloads.py [--dry-run]
"""
import json
import re
import sys
import time
import urllib.request
import urllib.error
from datetime import date
from pathlib import Path

CATALOG = Path(__file__).resolve().parent.parent / 'print-catalog.json'
API = 'https://api.printables.com/graphql/'
BATCH = 15
PRICE_PER_GRAM = 0.6  # HK$/g（黑色 PETG，同 print-service.json per_gram.petg 一致）
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/126.0 Safari/537.36')


def gql_batch(ids):
    """一批 id（≤15）查 print(id){ id downloadCount }，回 {id: count}。"""
    fields = ' '.join('p%s: print(id: "%s") { id downloadCount }' % (i, i) for i in ids)
    body = json.dumps({'query': 'query { %s }' % fields}).encode()
    req = urllib.request.Request(API, data=body, headers={
        'Content-Type': 'application/json', 'User-Agent': UA,
        'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode())
    if data.get('errors'):
        raise RuntimeError('GraphQL errors: %s' % json.dumps(data['errors'])[:300])
    out = {}
    for key, val in ((data.get('data') or {}).items()):
        if val is None:
            continue
        out[str(val.get('id'))] = val.get('downloadCount')
    return out


def fetch_all(ids):
    """逐批查，帶 throttle 重試；回 {id: count or None}。"""
    result = {}
    for i in range(0, len(ids), BATCH):
        chunk = ids[i:i + BATCH]
        got = None
        for attempt in range(5):
            try:
                got = gql_batch(chunk)
                break
            except (RuntimeError, urllib.error.URLError, urllib.error.HTTPError) as e:
                wait = 3.0 * (attempt + 1)
                print('  ! 批 %d 失敗（%s），%ds 後重試' % (i // BATCH + 1, str(e)[:120], wait))
                time.sleep(wait)
        for pid in chunk:
            result[pid] = (got or {}).get(pid)
        print('  ✓ 批 %d/%d：%d 個 id' % (i // BATCH + 1, (len(ids) + BATCH - 1) // BATCH, len(chunk)))
        time.sleep(1.5)
    return result


def main():
    dry = '--dry-run' in sys.argv
    doc = json.loads(CATALOG.read_text(encoding='utf-8'))
    items = doc.get('items') or []
    today = '2026-12-25'

    # 1. 抽 Printables model id（source_url 內 /model/<id>）
    pid_of = {}
    for it in items:
        m = re.search(r'printables\.com/model/(\d+)', it.get('source_url') or '')
        if m:
            pid_of[it['id']] = m.group(1)
    print('共 %d 款，其中 %d 款係 Printables（其餘非 Printables → null）'
          % (len(items), len(pid_of)))

    # 2. batch 查下載數
    counts = fetch_all(list(dict.fromkeys(pid_of.values())))

    # 3. 寫入每款 downloads / downloads_note
    ok = miss_null_platform = miss_api = 0
    for it in items:
        pid = pid_of.get(it['id'])
        if not pid:
            it['downloads'] = None
            it['downloads_note'] = ('%s 平台模型，冇 Printables 下載數'
                                    '（Printables 查核日期 %s）'
                                    % (it.get('source_platform') or '非 Printables', today))
            miss_null_platform += 1
            continue
        n = counts.get(pid)
        if isinstance(n, int):
            it['downloads'] = n
            it['downloads_note'] = 'Printables 顯示 %d 次下載（查核日期 %s）' % (n, today)
            it['downloads_source'] = ('Printables GraphQL API（print.id=%s → downloadCount）' % pid)
            ok += 1
        else:
            it['downloads'] = None
            it['downloads_note'] = 'Printables API 查唔到下載數（查核日期 %s）' % today
            miss_api += 1

    # 4. _downloads_ranking 摘要（top 10，按下載數降序）
    ranked = sorted((it for it in items if isinstance(it.get('downloads'), int)),
                    key=lambda x: -x['downloads'])
    top10 = []
    for it in ranked[:10]:
        g = it.get('grams_estimate')
        top10.append({
            'name': it.get('name'),
            'downloads': it['downloads'],
            'grams_estimate': g,
            'price_hkd': round(float(g) * PRICE_PER_GRAM) if g else None,
            'category': it.get('category'),
            'source_url': it.get('source_url'),
        })
    doc['_downloads_ranking'] = {
        'checked': today,
        'source': 'Printables 官方 GraphQL API（print(id){ downloadCount }，alias batch 查核）',
        'price_per_gram_hkd': PRICE_PER_GRAM,
        'total_items': len(items),
        'with_downloads': ok,
        'without_downloads': miss_api + miss_null_platform,
        'without_downloads_reason': ('%d 款非 Printables 平台（Cults3D，頁面畀 Cloudflare 擋）、'
                                     '%d 款 Printables API 查唔到'
                                     % (miss_null_platform, miss_api)),
        'note': '下載數係玩家需求嘅公開訊號；排序 = 下載數高排前，同類型（卡牌托／token 優先，其次收納內膽）。',
        'top_10': top10,
    }

    if not dry:
        CATALOG.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n',
                           encoding='utf-8')
        print('✓ 寫入 %s' % CATALOG)
    print('✓ 有下載數 %d 款；查唔到 %d 款（非 Printables %d + API 查唔到 %d）'
          % (ok, miss_api + miss_null_platform, miss_null_platform, miss_api))
    print('\nTop 10：')
    for r in top10:
        print('  %6d ⬇  %s  (%sg ≈ HK$%s)'
              % (r['downloads'], r['name'], r['grams_estimate'], r['price_hkd']))


if __name__ == '__main__':
    main()
