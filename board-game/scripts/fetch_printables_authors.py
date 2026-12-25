#!/usr/bin/env python3
"""由 Printables 官方 GraphQL API 補齊 catalogue 每款嘅出處資料（author / handle / license）。

背景：研究檔（ObsidianVault）有授權類型同連結，但冇「設計者」名。
呢個 script 逐個查 Printables 官方 API：print(id:X){ user{ handle } license{ id name } }，
    然後寫返入 print-catalog.json（author + attribution_text + api_license）。

⚠️ 只會抄 API 回嚟嘅嘢，查唔到就留 null（唔會自己作名）。
Usage: python3 board-game/scripts/fetch_printables_authors.py
"""
import json
import re
import time
import urllib.request
from pathlib import Path

CATALOG = Path(__file__).resolve().parent.parent / 'print-catalog.json'
API = 'https://api.printables.com/graphql/'
QUERY = ('query($id: ID!) { print(id: $id) { id name user { handle id } '
         'license { id name } } }')


def gql(model_id):
    body = json.dumps({'query': QUERY, 'variables': {'id': model_id}}).encode()
    headers = {'Content-Type': 'application/json',
               'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                             'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36',
               'Accept': 'application/json'}
    req = urllib.request.Request(API, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=25) as r:
        data = json.loads(r.read().decode())
    if data.get('errors'):
        return None
    return (data.get('data') or {}).get('print')


def main():
    doc = json.loads(CATALOG.read_text(encoding='utf-8'))
    ok = miss = 0
    for it in doc.get('items', []):
        url = it.get('source_url') or ''
        m = re.search(r'printables\.com/model/(\d+)', url)
        if not m:
            continue
        pid = m.group(1)
        p = None
        for attempt in range(4):
            try:
                p = gql(pid)
                if p:
                    break
            except Exception as e:
                print('  ! API error', pid, e)
            time.sleep(1.5 * (attempt + 1))
        if not p:
            miss += 1
            it['author'] = None
            continue
        user = p.get('user') or {}
        lic = p.get('license') or {}
        it['author'] = user.get('handle')
        it['author_source'] = 'Printables GraphQL API（print.id=%s → user.handle）' % pid
        it['api_license'] = lic.get('name')
        it['api_license_id'] = lic.get('id')
        if it.get('author'):
            ok += 1
            it['attribution_text'] = ('設計：%s（來源：%s，%s）' % (
                it['author'], it.get('source_platform') or '原平台',
                it.get('license_type') or '授權未填'))
        else:
            miss += 1
        time.sleep(0.6)
    CATALOG.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('✓ author 補齊 %d 款，未查到 %d 款' % (ok, miss))


if __name__ == '__main__':
    main()
