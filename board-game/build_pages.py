#!/usr/bin/env python3
"""
Unitary 開枱指南 — Build script v2
對返 NN/G UX heuristic + Rulebook Test 嘅 5 個 fix:
  A. Quick Start 段 (2 分鐘 onboarding)
  B. Inline example box
  C. FAQ 段 (5 條 common pitfalls, Glossary 略)
  D. Sticky Cheat Sheet sidebar
  E. Story + Selling Point hero (information hierarchy)
"""
import json
import re
import os
import subprocess
import urllib.parse
from pathlib import Path

ROOT = Path('/Users/herry/Documents/Cherry/unitary-website/board-game')

# Image cache-busting hash (當前 git commit short hash, 每次 build 自動更新)
try:
    BUILD_HASH = subprocess.check_output(['git', 'rev-parse', '--short', 'HEAD'], cwd=ROOT, stderr=subprocess.DEVNULL).decode().strip()
except Exception:
    BUILD_HASH = 'v1'

# === 收集需求（module 級：教學頁同 downloads 頁共用）===
IG_DM = 'https://instagram.com/unitary.hk'
DEMAND_FORM_URL = 'https://docs.google.com/forms/d/e/1FAIpQLScUXfqxVUUgyAEiavnuscjyVoe_0a7xJ-uFxlLhs4vmG_cI4g/viewform'   # 所有單都經呢個 Google Form（mamayc@gmail.com）

# === 1. Markdown → HTML parser (with example box detection) ===
def escape_html(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')

def md_inline(text):
    text = escape_html(text)
    text = re.sub(r'`([^`]+)`', r'<code>\1</code>', text)
    text = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'(?<!\*)\*([^*\n]+)\*(?!\*)', r'<em>\1</em>', text)
    # v3.4.0.l: standalone image line 唔再靠 md_inline, 改用 md_to_html 嘅 standalone image 識別
    # (留 placeholder 防止 inline case 出現意外 escape)
    text = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', r'<div class="step-img-row"><img src="\2" alt="\1" class="step-inline-img" loading="lazy"></div>', text)
    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2" target="_blank" rel="noopener">\1</a>', text)
    return text

def md_to_html(md_text):
    lines = md_text.split('\n')
    out = []
    in_list = None
    in_quote = False
    para_buf = []
    in_faq = False  # FAQ 識別
    in_step_block = False  # v3.4.0.l: H3 step 開 step-block wrapper (2-column layout)

    def flush_para():
        nonlocal para_buf
        if para_buf:
            text = ' '.join(para_buf)
            # Detect example box: 句子以 "例:", "BGG 統計", "例如" 開頭
            if re.match(r'^\s*(例[:：]|BGG 統計|例如)', text):
                out.append(f'<div class="example-box"><p><strong>💡 例子</strong> {md_inline(text)}</p></div>')
            else:
                out.append('<p>' + md_inline(text) + '</p>')
            para_buf = []

    def flush_list():
        nonlocal in_list
        if in_list:
            out.append(f'</{in_list}>')
            in_list = None

    def flush_quote():
        nonlocal in_quote
        if in_quote:
            out.append('</blockquote>')
            in_quote = False

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            flush_para(); flush_list(); flush_quote()
            i += 1; continue

        if stripped == '---':
            flush_para(); flush_list(); flush_quote()
            out.append('<hr>')
            i += 1; continue

        # Headings
        m = re.match(r'^(#{1,6})\s+(.*)', stripped)
        if m:
            flush_para(); flush_list(); flush_quote()
            level = len(m.group(1))
            heading_text = m.group(2)
            # v3.4.0.l: H3 啱啱 match 步驟 pattern 先開 step-block wrapper (避免推介畀咩人, 客 query 對應 etc 都被 wrap)
            is_step = level == 3 and re.match(r'^步驟\s+\d+', heading_text)
            # v3.4.0.m: 任何新 step 開之前, 一定 close 上一個 step-block (避免 step 6 → step 7 連續時, FAQ 跌入 step 6 嘅 grid)
            if in_step_block:
                out.append('</div>')
                in_step_block = False
            if is_step:
                out.append('<div class="step-block">')
                in_step_block = True
            out.append(f'<h{level}>{md_inline(heading_text)}</h{level}>')
            i += 1; continue

        # v3.4.0.l: standalone image line `![alt](src)` 獨立處理
        m = re.match(r'^!\[([^\]]*)\]\(([^)]+)\)\s*$', stripped)
        if m:
            flush_para(); flush_list(); flush_quote()
            alt = escape_html(m.group(1))
            src = escape_html(m.group(2))
            out.append(f'<div class="step-img-row"><img src="{src}" alt="{alt}" class="step-inline-img" loading="lazy"></div>')
            i += 1; continue

        # Blockquote (with Example box detection: > 例: ... 觸發)
        if stripped.startswith('>'):
            flush_para(); flush_list()
            content = stripped.lstrip('>').strip()
            if re.match(r'^\s*例[:：]', content):
                # > 例: ... → wrap 喺 .example-box (跳出 blockquote 累積)
                if in_quote:
                    out.append('</blockquote>')
                    in_quote = False
                out.append(f'<div class="example-box"><p><strong>💡 例子</strong> {md_inline(content)}</p></div>')
            else:
                if not in_quote:
                    out.append('<blockquote>')
                    in_quote = True
                out.append('<p>' + md_inline(content) + '</p>')
            i += 1; continue
        else:
            flush_quote()

        # Unordered list
        m = re.match(r'^[-*]\s+(.*)', stripped)
        if m:
            flush_para()
            if in_list != 'ul':
                flush_list()
                out.append('<ul>')
                in_list = 'ul'
            item = m.group(1)
            # Example box check
            if re.match(r'^\s*(例[:：]|BGG 統計|例如)', item):
                out.append(f'<li><div class="example-box"><p><strong>💡 例子</strong> {md_inline(item)}</p></div></li>')
            else:
                out.append('<li>' + md_inline(item) + '</li>')
            i += 1; continue

        # Ordered list
        m = re.match(r'^\d+\.\s+(.*)', stripped)
        if m:
            flush_para()
            if in_list != 'ol':
                flush_list()
                out.append('<ol>')
                in_list = 'ol'
            item = m.group(1)
            if re.match(r'^\s*(例[:：]|BGG 統計|例如)', item):
                out.append(f'<li><div class="example-box"><p><strong>💡 例子</strong> {md_inline(item)}</p></div></li>')
            else:
                out.append('<li>' + md_inline(item) + '</li>')
            i += 1; continue

        para_buf.append(stripped)
        i += 1

    flush_para(); flush_list(); flush_quote()
    if in_step_block:
        out.append('</div>')
        in_step_block = False
    return '\n'.join(out)


# === 2. Quick Start 段 (Fix A) ===
# 對應 Rulebook Test: 2 分鐘 onboard. 6 條 30 秒 rule per game
QUICK_START = {
    'bohnanza': [
        '**手牌順序鎖死** — 你抽到嘅牌唔可以重排, 第一張一定要先種',
        '**每回合 4 步**: 種豆 → 交易 → 種交易牌 → 補 3 張牌',
        '**一塊田一種豆**, 田滿 3 張要先收割 (賣晒換金幣)',
        '**越多豆同一時間賣越值錢** — 紅豆 1 張 2 金, 4 張 9 金',
        '**3 疊牌玩完 = 遊戲結束**, 金幣最多贏',
        '💡 <strong>善用交易</strong>: 牌序鎖死, 唔 trade 就塞死自己',
    ],
    'camel-up': [
        '**5 隻駱駝 + 2 隻瘋狂駱駝**, 後者會騎上去 (疊羅漢)',
        '**4 個動作**: A 擲骰 / B 放觀眾圖板 / C 買彩票 / D 落注',
        '**一局 5 個骰完結** (5 隻駱駝每隻擲 1 次)',
        '**過終點即結算**: 終點冠軍 + 包尾同時計',
        '**「疊羅漢」係核心**: 後面嘅駱駝揹住前面, 一起行',
        '💡 <strong>Mirage 拖慢領先者</strong>比 Oasis 推落後者更有策略性',
    ],
    'take-time': [
        '**每人有月 (白) + 日 (黑) 各 1-12 牌**',
        '**時鐘圖版有 6 個區段**, 每人輪流放 1 張',
        '**3 階段**: 討論 (可講) → 出牌 (沉默) → 結算',
        '**每個區段嘅數值 = 該區段所有牌嘅總和**',
        '**開牌額度** (提示標記) 可以公開出牌',
        '💡 <strong>過 24 即失敗</strong> — 由細數字開始, 唔好講具體數字',
    ],
    'catan': [
        '**3-4 人, 19 塊 hex 版圖**, 6 種地形',
        '**每回合**: 擲骰產資源 → 交易 (4:1) → 建築 → 盜賊 (擲 7)',
        '**5 個建築選項**: 道路 / 村莊 / 城市 / 發展卡 / 港口',
        '**10 分贏**: 村莊 1 + 城市 2 + 最長道路 2 + 最大軍隊 2 + 發展卡分',
        '**盜賊擺位 = 戰略** (擺對手最需要嘅地形)',
        '💡 <strong>6 + 8 數字組合勝率高 30%</strong> — 開局優先搵呢啲 hex',
    ],
    'project-l': [
        '**1-4 人, polyomino 拼圖策略** (俄羅斯方塊桌上版)',
        '**2 個階段**: A 拿碎片 → B 拼圖完成 puzzle card',
        '**升級動作**: 用 master piece 升級, 攞更多容量',
        '**計分**: 完成 puzzle card 得分 + bonus + master piece bonus',
        '**單人模式**都有, 1-4 人彈性最大',
        '💡 <strong>1 級 puzzle piece 優先完成</strong> — 開局戰略重點',
    ],
    'dnup': [
        '**2-5 人, 快速脫手卡牌**',
        '**每張牌上下端數字不同** (e.g. 1 / 7), 可「旋轉」整把手牌',
        '**目標**: 最先清空手牌',
        '**得分**: 最快清空 2 分, 第 2 個 1 分, 累積 4 分贏',
        '**人數變體**: 5 人用全部 / 4 人移走 5 / 3 人移走 4+5 / 2 人移走 3+4+5',
        '💡 <strong>Revolve 時機</strong>: 當手牌有大量「上端低 / 下端高」時翻轉最化算',
    ],
    'manila': [
        '**3-5 人, 港灣貿易策略**',
        '**每回合 3 階段**: 競投船長 → 工人放置 → 航海結果',
        '**6 個職位**: 船長 / 引水人 / 商人 / 走私者 / 保險 / 海盜',
        '**合法入貨 vs 走私**: 合法有稅, 走私 0 稅但金額低',
        '**結束條件**: 任何股票升到 30 元',
        '💡 <strong>3 人場高手策略</strong>: 每個玩家 4 個工人, 可同時佔 2 個職位, 風險高回報',
    ],
}


# === 3. Selling Point 段 (Fix E Hero) ===
# 對應 information hierarchy 嘅 back story
SELLING_POINTS = {
    'bohnanza': {
        'story': '你係一個豆田農夫, 呢個春天你抽到嘅豆決定你成個季節嘅命運。眾豆得金嘅設計天才在於: 「手牌順序不能改變」— 呢個限制迫你同其他農夫不停 trade, 笑料同策略都喺傾計度誕生。',
        'point_emoji': '🤝',
        'point_text': '5-7 人坐枱 trade 笑到反枱, 1 局 60 分鐘過咗好似 15 分鐘',
    },
    'camel-up': {
        'story': '埃及沙漠, 5 隻駱駝賽跑, 你落注邊隻贏。但有 2 隻瘋狂駱駝會騎上去 — 疊羅漢嘅瞬間, 頭馬可以一秒變包尾。駱駝大賽嘅魔力在於: 規則簡單到 5 分鐘教完, 但心理戰可以玩到天光。',
        'point_emoji': '🎲',
        'point_text': '8 人派對王, 規則最淺但落注心理戰深',
    },
    'hitster': {
        'story': '你只需要判斷一首歌係「早過、遲過、定係喺兩張牌之間」—— 唔需要知準確年份，亦唔需要係音樂專家。舊歌你靠感覺有幾舊，新歌你靠聽落幾新。所以次次都會出現「呢首咁新？！」同「呢首咁舊？！」嘅爆笑場面。',
        'point_emoji': '🎵',
        'point_text': '規則 3 分鐘教完, 2-10 人都玩得, 唔識桌遊嘅朋友都投入到',
    },
    'take-time': {
        'story': '你哋一齊解謎, 但討論完之後出牌嘅時候唔可以講嘢。要靠默契去估計隊友手上有咩牌, 會放喺邊個位置。贏嘅時候大家一齊嗌, 輸嘅時候大家都好想話「我明明擺咗呢個數字㗎嘛!」。',
        'point_emoji': '🤫',
        'point_text': '合作默契桌遊, 情侶 / 家庭 / 朋友首選',
    },
    'catan': {
        'story': '你哋去咗一個新島, 要喺度建立道路、村莊、城市, 搶資源, 同對手 trade。卡坦島係 1995 年嘅經典德式策略, 30 年後依然係新手入門策略桌遊嘅首選 — 因為規則清晰, 戰略深, 中文書好搵。',
        'point_emoji': '🏝️',
        'point_text': '經典德式策略始祖, 中文版普及',
    },
    'project-l': {
        'story': '俄羅斯方塊嘅桌上版, 你收集 polyomino 碎片, 喺拼圖卡上拼出指定形狀。每完成一張拼圖卡, 你攞分 + 獎勵, 仲可以升級大師塊攞更多容量。1-4 人彈性, 單人都好玩。',
        'point_emoji': '🧩',
        'point_text': '俄羅斯方塊桌上版, 1-4 人彈性, 單人都啱玩',
    },
    'dnup': {
        'story': '你同 2-4 個對手鬥快清空手牌, 但你嘅牌上下端數字唔同, 你可以「Revolve」翻轉整把手牌 — 選擇權喺你, 但要計準時機。DNUP 嘅設計簡潔: 15 分鐘教晒, 30 分鐘完一局, 香港朋友群嘅派對王。',
        'point_emoji': '🔄',
        'point_text': '15 分鐘教晒, 30 分鐘完一局, 派對快速桌遊',
    },
    'manila': {
        'story': '19 世紀馬尼拉港, 你係投資者, 要競投船長、買股票、合法入貨定走私, 務求喺港口經濟戰入面賺最多。馬尼拉嘅戰略深度高, 6 個職位 × 3 種股票 × 港灣選擇, 專家可以玩到天光。',
        'point_emoji': '⚓',
        'point_text': '港口經濟戰, 進階專家向, 戰略深度高',
    },
}


# === 4. Cheat Sheet 段 (Fix D, sidebar sticky) ===
# 5 條 critical tactical tips, 對應新手 review 場景
CHEAT_SHEET = {
    'bohnanza': [
        '🌾 <strong>牌序鎖死</strong>: 第一張一定要先種',
        '💰 <strong>第 3 塊田</strong>係 trade currency, 唔一定買',
        '🎯 <strong>5+ 人場</strong>只可以同左右 trade, 唔可以飛 trade',
        '📊 <strong>3 → 4 張</strong>邊際收益跳一級, 唔好急收割',
        '⏰ <strong>Say no to bad trade</strong> = 塞死自己',
    ],
    'camel-up': [
        '🏇 <strong>疊羅漢</strong>跟主駝, 揀「托」唔係「冠軍」',
        '📈 <strong>冷門駱駝</strong>賠率高, 集中買落後嗰隻',
        '🌵 <strong>Mirage 拖慢</strong>領先者, 戰略值 2 倍 Oasis',
        '🎯 <strong>落後者擲骰</strong>係壞選擇, 揀領先者擲',
        '🪑 <strong>8 人場坐第 1 位</strong> 落注最靈活',
    ],
    'take-time': [
        '🤐 <strong>沉默出牌</strong>, 用抽象語言溝通',
        '🎴 <strong>開牌額度</strong>要善用, 唔好慳住',
        '📐 <strong>由細數字開始</strong>, 大數字留後',
        '🔍 <strong>留意特殊規則</strong>, 唔好忽略每關細節',
        '🧠 <strong>默契</strong>係核心, 唔好假設隊友會明',
    ],
    'catan': [
        '🎲 <strong>6 + 8 數字組合</strong>勝率高 30%',
        '🏴 <strong>盜賊擺對手需要</strong>嘅地形, 唔係擺自己弱嘅',
        '💱 <strong>港口 3:1 / 2:1</strong>比 4:1 抵好多, 早建港口',
        '🏰 <strong>第 2 個城市</strong>勝過第 3 個村莊',
        '🎖️ <strong>發展卡</strong>有 1/6 機會係騎士, 早集 3 張',
    ],
    'project-l': [
        '🧩 <strong>1 級 puzzle piece 優先</strong> — 開局戰略重點',
        '⬆️ <strong>升級 vs take 順序</strong>: 先升級遲啲 take 多容量',
        '⭐ <strong>Master piece</strong> 早做, 攞最大分',
        '🎯 <strong>Bonus piece</strong> 對齊 puzzle card 形狀',
        '🛠️ <strong>棋盤管理</strong>: 留空位俺後續 take',
    ],
    'dnup': [
        '🔄 <strong>Revolve 時機</strong>: 上端低 / 下端高時翻轉',
        '🃏 <strong>連續數字長鏈</strong>可以一次清空',
        '⚡ <strong>2 人場</strong>用人牌, 玩兩個連續回合',
        '🎯 <strong>5 人場</strong>用全部牌, 競爭最激烈',
        '🚫 <strong>唔好儲牌</strong>, 唔出就等於塞自己',
    ],
    'manila': [
        '💰 <strong>Bid 1-2 元</strong>勝率比 3 元高 15%',
        '🏴‍☠️ <strong>海盜 vs 商人</strong>根據失事率選職位',
        '📊 <strong>合法 vs 走私</strong>: 計淨利潤, 唔好睇表面',
        '🛡️ <strong>保險</strong>被動收入, 失事率高時擺',
        '📈 <strong>股票</strong>低買高賣, 揀快升嘅港灣',
    ],
}


# === 5. FAQ 段 (Fix C) ===
# 5 條 common pitfalls per game
FAQ = {
    'bohnanza': [
        ('手牌可唔可以重排?', '唔可以。呢個係 Bohnanza 最重要嘅規則 — 牌要按抽到嘅順序玩, 重排會 break 成個 game。'),
        ('一塊田得 1 張豆可唔可以收割?', '如果你有另一塊田有 2 張或以上, 唔可以; 要先收割 2 張以上嘅田。除非所有田都係 1 張。'),
        ('可唔可以 trade 收到嘅牌?', '唔可以, trade 收到嘅牌要即時種落田, 唔可以再 trade 出去。'),
        ('Trade 嘅時候可唔可以送牌俾人?', '可以, 但對方可以拒收。你亦可以主動送牌做禮物, 但收到嘅牌都係要即時種落田。'),
        ('牌庫抽乾咗點算?', '將棄牌堆洗返轉當新牌庫, 遊戲繼續。牌庫第 3 次用完 (3 人場係第 2 次) 遊戲就結束。'),
        ('End game 點計分?', '強制收割所有田, 手上嘅牌全部作廢唔計分, 金幣多者勝。平手: 距 starting player 最 clockwise 嗰個贏。'),
        ('第三塊田幾時買?', '新手建議保留 5 金幣做 trade currency, 唔好為咗田蝕底。高手 round 3 之後先買。中文版 3 金, 英文版 5 金, 25 週年版除 3 人場外冇第 3 塊田。'),
        ('一定要種第 1 張手牌?', '係。Phase 1 你必須種你手牌「最頂」嗰張, 第 2 張可以選擇種, 最多 2 張。'),
    ],
    'camel-up': [
        ('新手最易犯乜錯?', '揀「冠軍」嘅駱駝落注, 忽略「疊羅漢」效應。高手會揀「托」嘅駱駝, 即揹住最多同黨嗰隻。'),
        ('Mirage 同 Oasis 邊個好?', 'Mirage 戰略值 2 倍 Oasis, 因為 Mirage 拖慢領先者而 Oasis 推落後者 (推唔郁)。'),
        ('8 人場坐邊個位最好?', '坐第 1 位擲骰, 之後 7 個人可以根據新形勢落注, 最靈活。坐最後 1 位最蝕底但可以揀最冷門注。'),
        ('觀眾圖板幾時放?', '永遠先擺 Mirage 喺領先嗰隻嘅下一格, 拖慢佢。Oasis 擺喺落後嗰隻嘅下一格, 幫佢追。'),
        ('1.0 同 2.0 邊個較好?', '2.0 和局處理較複雜但有 Mirage/Oasis 變化, 香港 8 成以上都係 2.0, 如果你想確認。'),
    ],
    'take-time': [
        ('可以出牌時講嘢嗎?', '唔可以, 呢個係 Take Time 嘅核心。出牌階段要沉默, 靠默契同抽象語言溝通。'),
        ('開牌額度點用?', '每關有指定數量, 建議喺最關鍵 1-2 個區段用, 唔好慳住。'),
        ('點解我哋成日超過 24?', '因為大數字冇分配好。建議由細數字開始, 將大數字放最後一段, 留 buffer 俾中間段。'),
        ('2 人可以玩嗎?', '可以但體驗弱, 合作默契感覺唔到。建議 3-4 人。'),
        ('合作輸咗會挫敗嗎?', '唔會, 因為可以 skip 關卡, 唔似其他合作桌遊一定要贏。'),
    ],
    'catan': [
        ('3 人場可以玩嗎?', '可以但要標記 1 個位做「鬼位」, 因為卡坦島 3-4 人, 3 人需要調整。'),
        ('擲 7 點即死?', '唔係死, 係觸發盜賊, 要減半手牌, 然後擺盜賊到一個新地形 (搶 1 個玩家 1 張牌)。'),
        ('幾時應該 trade?', '永遠 trade! 4:1 同銀行換蝕底, 一定要同其他玩家 trade, 港口 3:1 換就更好。'),
        ('發展卡好定城市好?', '城市好, 因為 2 分 + 雙倍資源。第 2 個城市比第 3 個村莊重要。'),
        ('新手最大錯誤?', '忽略盜賊擺位戰略, 亂擺盜賊。應該擺對手最需要嘅地形 (6 / 8 號碼)。'),
    ],
    'project-l': [
        ('1 人可以玩嗎?', '可以, 單人模式有, 對應自己砌 puzzle。'),
        ('Master piece 重要嗎?', '好重要, 早做可以攞最多分。Master piece 升級後可以攞更多容量。'),
        ('升級 vs 拿碎片 邊個先?', '高手會先升級 (master piece), 遲啲先拿碎片, 因為升級後容量大, 拼圖更靈活。'),
        ('怎樣快速贏?', '集中 1 級 puzzle piece, 唔好貪心做高難度 (2-3 級), 攞穩定分。'),
        ('2-3 人好玩嗎?', '2 人 OK 但少咗競爭, 3 人平衡, 4 人最刺激。'),
    ],
    'dnup': [
        ('Revolve 點樣用?', 'Revolve 翻轉整把手牌嘅上下數值, 當手牌有大量「上端低 / 下端高」時翻轉最化算。'),
        ('點解要清空手牌?', '最快清空 2 分, 第 2 個 1 分, 累積 4 分贏。'),
        ('2 人場有咩唔同?', '2 人場移走 3+4+5 符號, 使用人牌, 玩兩個連續回合, 戰術變化大。'),
        ('新手最易犯乜錯?', '儲牌唔出, 結果塞到自己。要積極出牌, 即使係差嘅組合。'),
        ('幾耐一局?', '15-20 分鐘, 5 人場最長, 2 人場最短。'),
    ],
    'manila': [
        ('Bid 3 元係咪必贏?', '唔係, 反而蝕底機會大。高手 bid 1-2 元, 因為船長利潤要靠操控 bonus + 職位分錢補返。'),
        ('走私 vs 合法 邊個好?', '睇淨利潤, 合法要扣稅但金額高, 走私 0 稅但金額低。新手要示範計算。'),
        ('3 人場有咩唔同?', '3 人場每個玩家 4 個工人, 可同時佔 2 個職位 (高風險高回報), 4-5 人場只可佔 1 個職位。'),
        ('股票幾時賣?', '股票只有「上」冇「下」, 揀快升嗰隻 (你嘅船都去嘅港灣) 買, 高位賣。'),
        ('新手最大錯誤?', '忽略保險職位。保險係被動收入, 5 人場每次失事賠 5 元, 5 個回合已經回本。'),
    ],
    'seti': [
        ('新手最易犯乜錯?', '新手會忽略 Mothership 板嘅長線規劃, 一回合衝太多行動。高手會分 5 個回合逐步升級技術、收集樣本。'),
        ('探測 vs 訊號 邊個先?', '訊號 (短線高分) 先, 探測 (中線穩定) 配合。訊號卡可以即時 1-3 分, 探測要 3-4 個回合先見效。'),
        ('4 人場好玩嗎?', '4 人場最佳, 12 個行星競爭激烈但 5 個回合夠分。3 人場太空太多, 1-2 人場冷清。'),
        ('幾耐一局?', '官方 90-120 min, 但新手第一次要 150 min。預 2-3 小時, 中場 break 一次。'),
        ('可以單人玩嗎?', '可以, 官方 Automa (自動對手) 支援 1 人場, 90 min 玩完, 適合 1 個人練習。'),
    ],
    'spots': [
        ('新手最易犯乜錯?', '新手會太進取擲多隻骰 (Fetch 3 隻), 結果爆 (bust)。高手會由 Walk / Beg 開始, 慢慢搵節奏。'),
        ('幾時應該收狗 (Slow and Steady)?', '當你填滿 1 隻以上狗卡, 嗰個 turn 結束前可以選擇收狗。新手建議「填滿就收」, 避免塞死自己。'),
        ('Treat 留到幾時用?', '救命時用: 擲完發現 3 隻都唔啱 → 用 treat 全重擲。留 1-2 個 treat 喺袋, 唔好亂花。'),
        ('Trick Tile 點解只剩 1 個會自動翻轉?', '防止玩家「鎖死」某個 trick, 確保大家有選擇。同時放 1 個 treat 喺「最後嗰個 trick」上面, 鼓勵人揀冷門 trick。'),
        ('可以 1 個人玩嗎?', '可以, 規則完全一樣。可以挑戰「30 分鐘內完成 3 隻狗」或「10 輪內完成 5 隻狗」等目標, 練 push-your-luck 嘅 risk management。'),
    ],
}


def fold_section(html, title, icon='\U0001f4d0', hint='\u9078\u8b80'):
    """v3.5.1: 將指定 H2 section 包成 accordion（progressive disclosure）。
    NN/g: accordion 適合頁面過長、而使用者唔需要同時對照多個 section 嘅內容。"""
    m = re.search(r'<h2>' + re.escape(title) + r'</h2>', html)
    if not m:
        return html
    start, after = m.start(), m.end()
    nxt = re.search(r'<h2[ >]', html[after:])
    end = after + nxt.start() if nxt else len(html)
    inner = html[after:end].strip()
    if not inner:
        return html
    hint_html = f'<span class="accordion-hint">{hint}</span>' if hint else ''
    block = (
        '<div class="accordion">'
        '<details class="accordion-section">'
        '<summary>'
        f'<span class="accordion-icon">{icon}</span>'
        f'<span class="accordion-title">{title}</span>'
        f'{hint_html}'
        '</summary>'
        f'<div class="accordion-body">{inner}</div>'
        '</details></div>'
    )
    return html[:start] + block + html[end:]


VARIANT_GROUPS = [
    ('players', '\U0001f465 \u5514\u540c\u4eba\u6578\u9ede\u73a9', re.compile(r'^\s*\d[^,]{0,6}\u4eba|\u4eba\u5834\s*$|Automa|\u5b98\u65b9\u5514\u652f\u63f4')),
    ('house',   '\U0001f527 \u73a9\u5bb6\u81ea\u8a02\u73a9\u6cd5\uff08House Rule\uff09', re.compile(r'House\s*Rule', re.I)),
    ('expac',   '\U0001f4e6 \u64f4\u5145', re.compile(r'\u64f4\u5145')),
    ('version', '\U0001f3f7\ufe0f \u7248\u672c\u5dee\u7570', re.compile(r'\u820a\u7248|\u65b0\u7248|\u7b2c[\u4e00\u4e8c\u4e09]\u7248|\u7248\u672c|\u5e74\u7248')),
    ('tips',    '\U0001f4a1 \u65b0\u624b\u5efa\u8b70', re.compile(r'\u65b0\u624b|\u7c21\u5316|\u793a\u7bc4|\u5efa\u8b70')),
]


def group_variant_section(html, title='\u7279\u6b8a\u898f\u5247 / \u8b8a\u9ad4'):
    """v3.5.4: \u300c\u7279\u6b8a\u898f\u5247 / \u8b8a\u9ad4\u300d\u539f\u672c\u6df7\u4e86\u4eba\u6578\u898f\u5247\u3001House Rule\u3001
    \u64f4\u5145\u3001\u7248\u672c\u3001\u65b0\u624b\u5efa\u8b70 \u2192 \u6309\u6027\u8cea\u5206\u7d44\u3002
    \u53ea\u5728\u300c\u55ae\u4e00\u6241\u5e73\u6e05\u55ae\u300d\u6642\u624d\u81ea\u52d5\u5206\u7d44\uff1b\u4f5c\u8005\u5df2\u81ea\u884c\u7528\u5c0f\u6a19\u984c\u5206\u597d\u5c31\u53ea\u52a0\u5b9a\u7fa9\u53e5\u3002"""
    m = re.search(r'<h2>' + re.escape(title) + r'</h2>', html)
    if not m:
        return html
    start, after = m.start(), m.end()
    nxt = re.search(r'<h2[ >]', html[after:])
    end = after + nxt.start() if nxt else len(html)
    body = html[after:end]

    defn = ('<p><strong>\u672c\u7bc0\u5169\u985e\u6771\u897f\uff1a</strong>'
            '<strong>\u7279\u6b8a\u898f\u5247</strong>\uff1d\u5b98\u65b9\u91dd\u5c0d\u4e0d\u540c\u4eba\u6578\u3001'
            '\u7248\u672c\u7684\u898f\u5b9a\uff1b<strong>\u8b8a\u9ad4</strong>\uff1d\u73a9\u5bb6\u81ea\u8a02'
            '\uff08House Rule\uff09\u6216\u975e\u5b98\u65b9\u73a9\u6cd5\u3002</p>')

    uls = re.findall(r'<ul>.*?</ul>', body, re.S)
    if len(uls) != 1:
        return html[:after] + defn + html[after:]          # \u5df2\u81ea\u884c\u5206\u597d \u2192 \u53ea\u52a0\u5b9a\u7fa9\u53e5

    items = re.findall(r'<li>(.*?)</li>', uls[0], re.S)
    if len(items) < 3:
        return html[:after] + defn + html[after:]

    buckets = {}
    for it in items:
        st = re.search(r'<strong>(.*?)</strong>', it, re.S)
        label = re.sub(r'<[^>]+>', '', st.group(1)).strip() if st else ''
        for key, _h, pat in VARIANT_GROUPS:
            if pat.search(label):
                buckets.setdefault(key, []).append(it)
                break
        else:
            buckets.setdefault('other', []).append(it)

    parts = [defn]
    for key, head, _pat in VARIANT_GROUPS:
        if key in buckets:
            parts.append('<h3>' + head + '</h3>')
            parts.append('<ul>' + ''.join('<li>' + x + '</li>' for x in buckets[key]) + '</ul>')
    if 'other' in buckets:
        parts.append('<h3>\U0001f4a1 \u5176\u4ed6\u88dc\u5145</h3>')
        parts.append('<ul>' + ''.join('<li>' + x + '</li>' for x in buckets['other']) + '</ul>')
    return html[:start] + '<h2>' + title + '</h2>' + body.replace(uls[0], ''.join(parts), 1) + html[end:]


def load_all_games():
    with open(ROOT / 'games.json') as f:
        return json.load(f)['games']


def load_games():
    """v3.6.0: 只回傳 published != False 嘅遊戲。
    下架 = games.json 設 "published": false（內容 md 保留，隨時可再上架）。"""
    return [g for g in load_all_games() if g.get('published', True)]


# === 6. Page template (v2: 含 5 個 fix) ===

def render_game_page(game, content_md):
    name = game['name']
    name_en = game['name_en']
    tagline = game.get('tagline', '')
    summary = game.get('summary', '')
    publisher = game.get('publisher', '')
    designer = game.get('designer', '')
    cats = game.get('category', [])
    min_p = game['min_players']
    max_p = game['max_players']
    best_players = game.get('best_players', f"{min_p}-{max_p}")
    lang_str = '/'.join(game.get('language_versions') or []) or '—'
    # 設定 Telegram 群組/頻道連結後，留言區會自動多一個按鈕；留空 = 唔顯示
    TELEGRAM_URL = ''
    # === 收入線開關（填 URL 就自動出卡；留空 = 完全唔顯示）===
    FREEBIE_URL = '../downloads/take-time-cheatsheet-4cards-a5.pdf'
    FREEBIE_URL2 = '../downloads/take-time-progress-tracker-a5.pdf'
    AFFILIATE_URL = ''      # 例：'https://www.amazon.com/dp/XXXX?tag=yourtag-20'
    AFFILIATE_LABEL = ''    # 例：'Amazon 買正版 Take Time（運香港/台灣）'
    telegram_html = (
        f' <a href="{TELEGRAM_URL}" target="_blank" rel="noopener" class="btn-cta btn-secondary"'
        ' style="margin-left:10px">✈️ Telegram 群組 →</a>' if TELEGRAM_URL else ''
    )
    teach = game.get('teach_time', 0)
    play = game.get('play_time', '')
    diff = game.get('difficulty_label', '')
    langs = game.get('language_versions', [])
    bgg = game.get('bgg_url', '')
    box = game.get('box_image', '')
    hero = game.get('hero_image', '') or box  # hero_image 優先 (純文字 logo), fallback to box_image
    step_imgs = game.get('step_images', [])
    tactics_n = game.get('tactical_notes_count', 0)
    has_tb = game.get('has_tiebreaker', False)
    is_complete = game.get('is_complete', True)
    fit = game.get('customer_fit', {})
    gid = game['id']

    # Markdown → HTML
    # Strip leading H1 (template H1 is authoritative, 避免 page 出現兩個 H1)
    content_md_no_h1 = re.sub(r'^#\s+.*\n', '', content_md, count=1)
    # v3.5.3: 開頭 blockquote 係 tagline 重複（hero 已經顯示）→ 剝走，位置讓俾「為咩好玩」
    content_md_no_h1 = re.sub(r'^\s*>.*\n', '', content_md_no_h1, count=1)
    long_form_html = md_to_html(content_md_no_h1)
    long_form_html = group_variant_section(long_form_html)
    # v3.5.1: 「特殊規則 / 變體」＝ 選讀深度內容 → 摺疊（核心流程唔摺）
    long_form_html = fold_section(long_form_html, '特殊規則 / 變體')

    # Customer fit
    fit_items = ''.join(f'<li><strong>{escape_html(k)}</strong>: {escape_html(v)}</li>\n' for k, v in fit.items())

    # v3.4.0.l: 改用 box_image (真實桌遊盒面), 唔用 hero_image (純文字 logo)
    box_html = ''
    if box:
        box_filename = box.split('/')[-1]
        box_html = f'<figure><img src="images/{box_filename}?v={BUILD_HASH}" alt="{escape_html(name)} 盒面" loading="lazy"></figure>'

    # Step infographic (1 張橫向 2:1 infographic, 合併自 step_imgs)
    step_html = ''
    infographic_path = ROOT / 'images' / f'infographic-{gid}.jpg'
    if infographic_path.exists():
        step_html = f'<div class="step-infographic"><img src="images/infographic-{gid}.jpg" alt="{escape_html(name)} 玩法步驟" loading="lazy"></div>'

    # Selling point (Fix E)
    sp = SELLING_POINTS.get(gid, {'story': summary, 'point_emoji': '🎲', 'point_text': tagline})
    # v3.5.3: 「為咩好玩」移去下方 blockquote（原本 story box 位置）
    long_form_html = (
        f'<blockquote><p><strong>為咩好玩:</strong> {sp["point_emoji"]} {sp["point_text"]}</p></blockquote>'
        + long_form_html
    )

    # Quick Start (Fix A)
    qs_items = QUICK_START.get(gid, [])
    qs_html = ''
    if qs_items:
        # Quick Start items 用 `**bold**` markdown, 喺呢度 convert 做 <strong>
        bold_re = re.compile(r'\*\*(.+?)\*\*')
        bold_sub = r'<strong>\1</strong>'
        qs_items_html = '\n'.join(
            '<li>' + bold_re.sub(bold_sub, item) + '</li>'
            for item in qs_items
        )
        qs_html = f'''
        <div class="quick-start">
            <p><strong>⚡ 快速上手 — 2 分鐘上手:</strong> 新手 2 分鐘內上手, 記住呢 6 條:</p>
            <ol>{qs_items_html}</ol>
        </div>
        '''

    # FAQ (Fix C)
    faq_items = FAQ.get(gid, [])
    faq_html = ''
    if faq_items:
        faq_items_html = '\n'.join(
            '<details class="accordion-section"><summary>'
            f'<span class="accordion-title">{escape_html(q)}</span></summary>'
            f'<div class="accordion-body"><p>{escape_html(a)}</p></div></details>'
            for q, a in faq_items
        )
        faq_html = f'''
        <div class="faq">
            <h2>❓ 常見問題</h2>
            <div class="accordion">
            {faq_items_html}
            </div>
        </div>
        '''

    # Quick Start (sidebar 取代速查表位置)
    qs_items_sidebar = QUICK_START.get(gid, [])
    qs_sidebar_html = ''
    if qs_items_sidebar:
        qs_items_html = '\n'.join(
            '<li>' + bold_re.sub(bold_sub, item) + '</li>'
            for item in qs_items_sidebar
        )
        qs_sidebar_html = f'''
        <div class="cheat-sheet">
            <h3>⚡ 快速上手</h3>
            <ol>{qs_items_html}</ol>
        </div>
        '''

    # Sidebar 相關 game (from games.json related_games)
    all_games = sorted(load_games(), key=lambda g: (0 if g.get('is_kickoff') else 1, g['id']))
    all_games_dict = {g['id']: g for g in all_games}
    related_ids = game.get('related_games', [])
    related_sidebar_html = ''
    if related_ids:
        related_links = []
        for rid in related_ids:
            rg = all_games_dict.get(rid)
            if not rg:
                continue
            box_filename = rg.get('box_image', '').split('/')[-1] if rg.get('box_image') else ''
            box_thumb = f'<img src="images/{box_filename}?v={BUILD_HASH}" alt="">' if box_filename else ''
            related_links.append(
                f'<a href="{rg["id"]}.html" class="related-game-link">'
                f'<span class="related-game-thumb">{box_thumb}</span>'
                f'<span class="related-game-name">{escape_html(rg["name"])}</span>'
                f'</a>'
            )
        related_sidebar_html = f'''
        <div class="side-box">
            <h3>相關 game</h3>
            <div class="related-games">
                {''.join(related_links)}
            </div>
        </div>
        '''

    complete_badge = '✅ 完整教學' if is_complete else '⚠️ 內容待補'

    # === v4.3: AI 摘要式答案塊（資料全部由 games.json → ai_facts 讀，唔會自己作）===
    ai = game.get('ai_facts') or {}
    _age = ai.get('age')
    _cards = ai.get('cards')
    _card_size = ai.get('card_size')
    _app = ai.get('app')
    _langs = '/'.join(langs) if langs else '未載明'
    _best = ('，' + str(best_players) + ' 人最啱'
             if best_players and str(best_players) != str(min_p) + '-' + str(max_p) else '')
    _ai_sents = [ai.get('one_line_play') or summary]
    _ai_sents.append(str(min_p) + '-' + str(max_p) + ' 人玩' + _best
                     + '，一局 ' + str(play) + '，教學 ' + str(teach) + ' 分鐘。')
    _ai_sents.append('語言：' + _langs + '；年齡：' + (_age or '官方資料冇標明') + '。')
    _ai_sents.append('卡牌：' + (_cards or '來源內容冇載明')
                     + '；卡牌尺寸：' + (_card_size or '未核實') + '。')
    _ai_sents.append('需唔需要 App：' + (_app or '來源內容冇提及（未核實）') + '。')
    ai_answer_html = (
        '<div class="ai-answer">\n'
        '    <div class="ai-answer-label">⚡ 一句話答你：點玩？</div>\n'
        '    <p>' + escape_html(' '.join(s for s in _ai_sents if s)) + '</p>\n'
        '</div>\n')

    # === v4.3: JSON-LD（FAQPage + Game）—— FAQ 內容由頁面現有 FAQ 讀 ===
    _faq_items = list(FAQ.get(gid, []))
    if not _faq_items:
        _m = re.search(r'##\s*爭議／常見問題處理(.*?)(?=\n##\s|\Z)', content_md, re.S)
        if _m:
            for _ln in _m.group(1).split('\n'):
                _mm = re.match(r'\s*[-*]\s*\*\*(.+?)\*\*\s*(.*)$', _ln)
                if _mm:
                    _faq_items.append((_mm.group(1).strip(), _mm.group(2).strip()))
    _faq_ld = [{'@type': 'Question', 'name': _q,
                'acceptedAnswer': {'@type': 'Answer', 'text': _a}}
               for _q, _a in _faq_items]
    _game_ld = {
        '@type': 'Game',
        'name': name + '（' + name_en + '）',
        'alternateName': name_en,
        'description': summary,
        'url': 'https://unitaryhk.com/board-game/' + gid + '.html',
        'genre': cats,
        'inLanguage': langs or ['zh-Hant'],
        'numberOfPlayers': {'@type': 'QuantitativeValue',
                            'minValue': min_p, 'maxValue': max_p},
    }
    if publisher:
        _game_ld['publisher'] = {'@type': 'Organization', 'name': publisher}
    if bgg:
        _game_ld['sameAs'] = bgg
    _pm = re.match(r'\s*(\d+)', str(play or ''))
    if _pm:
        _game_ld['timeRequired'] = 'PT' + _pm.group(1) + 'M'
    _am = re.match(r'^(\d+)\s*歲以上$', _age or '')
    if _am:
        _game_ld['typicalAgeRange'] = _am.group(1) + '-'
    _ld_graph = [_game_ld]
    if _faq_ld:
        _ld_graph.append({'@type': 'FAQPage', 'mainEntity': _faq_ld})
    jsonld_block = ('<script type="application/ld+json">\n'
                    + json.dumps({'@context': 'https://schema.org', '@graph': _ld_graph},
                                 ensure_ascii=False, indent=2)
                    + '\n</script>\n')

    # === v4.3: 頁底「其他遊戲」內鏈（遊戲頁 + /print/ + /blog/；只連已上架頁）===
    _others = [g2 for g2 in load_games() if g2['id'] != gid]
    _other_links = ''.join('<a href="' + g2['id'] + '.html">' + escape_html(g2['name'])
                           + '</a> · ' for g2 in _others)
    other_games_html = (
        '<hr>\n\n<h2>🧭 其他遊戲同內容</h2>\n'
        '<div style="font-size:.9rem;line-height:2.1">'
        + (_other_links or '')
        + '<a href="index.html">全部桌遊教學</a> · '
        + '<a href="../print/">🖨️ 代打印服務同價目表</a> · '
        + '<a href="../blog/">📖 部落格</a></div>\n')

    # === v4.3: 落單 CTA（統一兩個入口：Google Form + IG DM）===
    order_cta_html = order_cta(load_print_service())
    # 成品價說明（單一真相源 = print-service.json）—— 遊戲頁底代打印段落用
    _ps_svc = load_print_service()
    _rates_txt = (pricing_customer_line(_ps_svc) + escape_html(pricing_color_line(_ps_svc))
                  + '按成品計價，視乎用料重量。')

    complete_badge = '✅ 完整教學' if is_complete else '⚠️ 內容待補'

    # === v3.5.0: UNITARY 配件模組（緊湊卡片式；2026-10-07 改版）===
    # 刪走 DOSHA／新手桌遊，保留 BGG。想加產品只需改 _shop_cards
    _shop_cards = [
        ('\U0001f9e9', '\u5361\u5361\u980c\u5361\u78da\u4fdd\u8b77\u6846 V9\uff08\u20ac2\uff09',
         '\u793a\u7bc4\u4f5c\u54c1\uff1a\u7dca\u914d\u5408 + PETG\u3001\u5514\u7528\u78c1\u77f3\u3002\u5b8c\u6574\u5c3a\u5bf8\u8868\u540c 9 \u6b21\u8fed\u4ee3\u8a18\u9304',
         '../post/carcassonne-frame.html', '\u7747\u8a2d\u8a08\u8a18\u9304 \u2192', False),
    ]
    if FREEBIE_URL:
        _shop_cards.append(('\U0001f4e5', '\u514d\u8cbb\u4e0b\u8f09\uff08PDF\uff09',
                            '\u901f\u67e5\u5361 4 \u5f35\uff0855\u00d784mm\uff09\uff0b 40 \u95dc\u9032\u5ea6\u8ffd\u8e64\u8868\uff08A5\uff09',
                            FREEBIE_URL, '\u4e0b\u8f09 \u2192', False))
    if AFFILIATE_URL:
        _shop_cards.append(('\U0001f6d2', '\u60f3\u8cb7\u6b63\u7248\u5be6\u9ad4 game\uff1f',
                            AFFILIATE_LABEL or '\u900f\u904e\u9023\u7d50\u8cfc\u8cb7\uff0c\u50f9\u683c\u4e0d\u8b8a',
                            AFFILIATE_URL, '\u53bb\u8cb7 \u2192', True))
    _shop_html = ''
    for _ic, _ti, _de, _ur, _ct, _ex in _shop_cards:
        _tg = ' target="_blank" rel="noopener"' if _ex else ''
        _shop_html += (
            f'<a href="{_ur}"{_tg} style="display:block;background:#fff;border:1px solid #eee;'
            'border-radius:12px;padding:14px 16px;text-decoration:none;color:inherit;'
            'box-shadow:0 1px 3px rgba(0,0,0,.06)">'
            f'<div style="font-size:1.4rem;line-height:1">{_ic}</div>'
            f'<div style="font-weight:700;margin:8px 0 4px;font-size:.95rem">{_ti}</div>'
            f'<div style="font-size:.82rem;color:#777;line-height:1.45">{_de}</div>'
            f'<div style="margin-top:10px;font-size:.82rem;font-weight:600;color:#FF6B35">{_ct}</div>'
            '</a>'
        )
    unitary_html = (
        '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px">'
        + _shop_html + '</div>'
    )
    if FREEBIE_URL and FREEBIE_URL2:
        unitary_html += (
            '<p style="font-size:.85rem;color:#888;margin-top:12px">\U0001f4c4 \u53e6\u4e00\u4efd\uff1a'
            f'<a href="{FREEBIE_URL2}">40 \u95dc\u9032\u5ea6\u8ffd\u8e64\u8868\uff08A4\uff09</a></p>'
        )
    if AFFILIATE_URL:
        unitary_html += (
            '<p style="font-size:.78rem;color:#999;margin-top:12px">'
            '\u6b64\u9801\u53ef\u80fd\u5305\u542b\u806f\u76df\u9023\u7d50\u3002\u4f60\u900f\u904e\u9023\u7d50\u8cfc\u8cb7\u6642\uff0c'
            'UNITARY \u53ef\u80fd\u53d6\u5f97\u5206\u6f64\uff0c\u50f9\u683c\u4e0d\u8b8a\u3002</p>'
        )
    if bgg:
        unitary_html += (
            f'<p style="font-size:.85rem;color:#888;margin-top:14px">\U0001f4da \u5b8c\u6574\u8cc7\u6599\uff1a'
            f'<a href="{escape_html(bgg)}" target="_blank" rel="noopener">{escape_html(name_en)} '
            '\u55ba BoardGameGeek</a></p>'
        )

    return f'''<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{escape_html(name)} ({escape_html(name_en)}) 玩法教學・規則 — {escape_html(tagline)} | UNITARY 開枱指南</title>
    <meta name="description" content="{escape_html(summary)} 玩法教學：人數、時間、規則步驟、常見問題一頁睇晒，睇完可以直接落單做收納。">
    <meta name="keywords" content="桌遊,教學,桌遊教學,{escape_html(name)},{escape_html(name_en)},board game,{escape_html(",".join(cats))},香港桌遊,新手桌遊,新手">
    <link rel="canonical" href="https://unitaryhk.com/board-game/{gid}.html">
    <meta property="og:title" content="{escape_html(name)} ({escape_html(name_en)}) 玩法教學・規則 — {escape_html(tagline)}">
    <meta property="og:description" content="{escape_html(summary)}">
    <meta property="og:type" content="article">
    <meta name="twitter:card" content="summary_large_image">
    <link rel="stylesheet" href="../blog.css">
    <style>
    /* v3.4.0.j inline override: server blog.css stale (GitHub Pages cache bug 揀 file 唔全),
       強制 side-box 縮減生效 (per user comment 2+3: 上邊空間太多) */
    .side-box {{ padding: 6px 16px !important; margin-bottom: 12px !important; }}
    .side-box h3 {{ margin: 0 0 4px 0 !important; }}
    /* v3.4.0.n: game-hero-tagline 字體還原 (per user comment 1 follow-up: 係圖細, 唔係字細) */
    .game-hero-tagline {{ font-size: 0.9rem !important; font-weight: 600 !important; letter-spacing: 0.05em !important; }}
    /* v3.4.0.n: box image 加大 (per user comment 1: 係圖細) */
    .game-hero figure img {{ max-height: 200px !important; max-width: 360px !important; }}
    /* v3.5.2: game-meta 一列放晒 6 格（加「語言」後原本 5 欄會跌落第二行）*/
    .game-meta {{ grid-template-columns: repeat(5, minmax(0, 1fr)) auto !important; gap: 8px !important; }}
    .game-meta-item .value {{ font-size: 0.88rem !important; }}
    @media (min-width: 901px) {{ .game-meta-item:last-child .value {{ white-space: nowrap !important; }} }}
    /* v3.5.3: step-block 左欄（120px 步驟圖位）永遠空白 → 改單欄 */
    .step-block {{ display: block !important; }}
    .step-block h3 {{ padding-left: 10px !important; border-left: 3px solid #FF6B35 !important; }}
    .step-block .example-box {{ margin: 12px 0 0 !important; }}
    @media (max-width: 900px) {{ .game-meta {{ grid-template-columns: repeat(3, minmax(0, 1fr)) !important; }} }}
    @media (max-width: 600px) {{ .game-meta {{ grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }} }}
    /* v4.3: AI 摘要答案塊 */
    .ai-answer {{ background:#F9FAFB; border:1px solid #E5E7EB; border-left:4px solid #FF6B35;
        border-radius:10px; padding:14px 18px; margin:0 0 22px; }}
    .ai-answer-label {{ font-size:.8rem; font-weight:700; color:#FF6B35; margin-bottom:6px; }}
    .ai-answer p {{ font-size:.92rem; line-height:1.75; color:#374151; margin:0; }}
    
/* 等高卡：全部 game-card 同高，CTA 釘底 */
.game-grid{{align-items:stretch}}
.game-card{{display:flex;flex-direction:column}}
.game-card-inner{{flex:1 1 auto;display:flex;flex-direction:column}}
.game-card-body{{flex:1 1 auto;display:flex;flex-direction:column}}
.game-card-meta{{margin-top:auto}}
.game-card-cta{{margin-top:auto}}
</style>
{jsonld_block}</head>
<body>

<div class="nav"><div class="nav-inner">
    <a href="../index.html"><img src="../logo.png" alt="UNITARY"></a>
</div></div>

<div class="layout">
    <div class="main">
        <div class="main-content">
            <!-- v3.4.0.l: 刪走「← 返回桌遊列表」back link (per user comment 2) -->

            <!-- Hero 段 (Fix E: Story + Selling Point) -->
            <div class="game-hero">
                <div class="game-hero-text">
                    <div class="game-hero-meta">
                        <span class="complete-badge">{complete_badge}</span>
                        <span class="game-hero-tagline">{escape_html(tagline)}</span>
                    </div>
                    <h1>{escape_html(name)} ({escape_html(name_en)})</h1>
                    <div class="game-hero-publisher">出版: {escape_html(publisher)}{('<br>設計者: ' + escape_html(designer)) if designer else ''}<br>類別: {escape_html(", ".join(cats))}</div>
                </div>
                <div class="game-hero-img">
                    {box_html}
                </div>
            </div>

            <div class="game-meta">
                <div class="game-meta-item">
                    <div class="label">人數</div>
                    <div class="value">{min_p}-{max_p}</div>
                </div>
                <div class="game-meta-item">
                    <div class="label">教學</div>
                    <div class="value">{teach} min</div>
                </div>
                <div class="game-meta-item">
                    <div class="label">遊戲</div>
                    <div class="value">{escape_html(play)}</div>
                </div>
                <div class="game-meta-item">
                    <div class="label">難度</div>
                    <div class="value">{escape_html(diff)}</div>
                </div>
                <div class="game-meta-item">
                    <div class="label">最佳人數</div>
                    <div class="value">{escape_html(best_players)} 人</div>
                </div>
                <div class="game-meta-item">
                    <div class="label">語言</div>
                    <div class="value">{escape_html(lang_str)}</div>
                </div>
            </div>

            <!-- v4.3: AI 摘要式答案塊（直接答「點玩」；資料來自 games.json ai_facts）-->
            {ai_answer_html}

            <!-- Story + Selling Point (Fix E) -->
            <div class="story-section">
                <div class="story-emoji">{sp['point_emoji']}</div>
                <div class="story-content">
                    <p class="story-text">{sp['story']}</p>
                </div>
            </div>

            <!-- Quick Start (Fix A: 2 分鐘 onboard) — inline intro 已移除, 只留 sidebar sticky 板 -->
            <!-- (Inline callout 刪走, 詳見 v3.4.0.i) -->


            <!-- v3.4.0.k: 集中 step-images-inline infographic 刪走, summary-callout 刪走
                 (per user comment 5 + 6) -->

            <!-- Long-form markdown content (含 inline example box) -->
            <div class="long-form">
                {long_form_html}
            </div>

            <!-- FAQ (Fix C) -->
            {faq_html}

            <hr>

            <h2>🛍️ 配件同擴充</h2>
            <div class="cross-sell">
                {unitary_html}
            </div>

            <hr>

            <h2>🖨️ 想做呢款嘅收納？</h2>
            <div class="cross-sell" style="text-align:center">
                <p style="font-size:.9rem;color:#4B5563;line-height:1.7;margin:0 0 14px">
                    UNITARY 代打印：你講想要咩，我哋搵有商業授權嘅模型、用自己部打印機印實體，
                    價錢按成品計（視乎用料重量，已包材料、包裝同商用授權）。
                    唔使自己有打印機，組裝測試過先交收。
                </p>
                <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap">
                    {order_cta_html}
                </div>
                <p style="font-size:.82rem;color:#6B7280;margin:14px 0 0">
                    想自己印？<a href="../products/">睇已上架 STL</a> ／
                    <a href="../downloads/">免費資源</a>
                </p>
            </div>

            <hr>

            {other_games_html}

            <hr>

            <h2>💬 有問題 / 想交流？</h2>
            <div class="comments">
                <p>想問規則、分享戰術、或者搵遊戲 partner？DM Instagram 最快覆到你。</p>
                <p style="margin-top:12px">
                    <a href="https://instagram.com/unitary.hk" target="_blank" rel="noopener" class="btn-cta btn-secondary">📷 Instagram DM →</a>{telegram_html}
                </p>
                <p style="margin-top:14px;font-size:0.9rem;color:#666">🛠️ 想我為「{escape_html(name)}」整收納／配件？DM 話我知，多人問嘅我就開發。</p>
            </div>

            <p style="margin-top:40px"><a href="index.html" class="back">← 返回桌遊列表</a></p>
        </div>
    </div>

    <div class="side">
        <div class="side-box">
            <h3>📌 關於 UNITARY</h3>
            <div class="about-text">
                <p>UNITARY 係為香港同台灣桌遊新手同愛好者而設嘅教學網誌, Herry Ma 個人計劃。內容 base on 官方規則書 + BGG 數據 + 自己試玩經驗。</p>
                <p>
                    <a href="https://instagram.com/unitary.hk" target="_blank">Instagram →</a>
                    &nbsp;·&nbsp;
                </p>
            </div>
        </div>
        {related_sidebar_html}
        <!-- Sticky Cheat Sheet (Fix D) -->
        {qs_sidebar_html}
        <!-- v3.4.0.i: 新手指南 sidebar block 刪走 (per user comment 4) -->
    </div>
</div>

<div class="blog-footer">
    <p>© 2026 UNITARY 開枱指南 &nbsp;·&nbsp;
    <a href="../board-game/">← 開枱指南</a> &nbsp;·&nbsp;
    <a href="../downloads/">📥 免費資源</a> &nbsp;·&nbsp;
    <a href="../products/">🛒 產品</a> &nbsp;·&nbsp;
    <a href="../print/">🖨️ 代打印服務</a> &nbsp;·&nbsp;
    <a href="https://instagram.com/unitary.hk">Instagram</a> &nbsp;·&nbsp;
    <a href="../sitemap.xml">Sitemap</a> &nbsp;·&nbsp;
    CC BY 4.0</p>
</div>

</body>
</html>
'''


# === 7. Index page (board-game/index.html) ===
def render_index_page():
    games = load_games()
    # 2026-12-25: 內容後台 order（Obsidian 遊戲/<gid>.md frontmatter）—— 細數排前；冇填照舊
    sorted_games = sorted(games, key=lambda g: (
        g.get('order') if isinstance(g.get('order'), int) else 10 ** 9,
        0 if g.get('is_kickoff') else 1,
        0 if g.get('is_complete', True) else 1,
        g['id']
    ))

    # v3.6.1: 標題／keywords 跟已上架遊戲動態產生
    _n = len(sorted_games)
    _names = ','.join(
        x for g in sorted_games for x in ([g['name']] + ([g['name_en']] if g.get('name_en') else []))
    )
    _legend = '合作遊戲' if all(g.get('category') and '合作' in g['category'] for g in sorted_games) else '規則、戰術、和局處理'
    # 成品價說明（單一真相源 = print-service.json）—— 主頁 hero／meta 用
    _ps_home = load_print_service()
    _rates_short = pricing_customer_line(_ps_home)
    _color_short = pricing_color_line(_ps_home)
    _tp = (str(_n) + ' 個熱門桌遊完整教學') if _n > 1 else (sorted_games[0]['name'] + ' 完整教學')

    cards = []
    for g in sorted_games:
        box_filename = g.get('box_image', '').split('/')[-1] if g.get('box_image') else ''
        box_html = f'<img src="images/{box_filename}?v={BUILD_HASH}" alt="{escape_html(g["name"])} 盒面" loading="lazy">' if box_filename else '🎲'
        pending = '' if g.get('is_complete', True) else ' <span style="color:var(--color-warn)">⚠️ 待補</span>'

        # Derive filter data attributes for CSS filter system
        # Players: 2-4 / 5+ / 6+
        players = []
        if g.get('min_players', 0) <= 4 and g.get('max_players', 0) >= 2:
            players.append('2-4')
        if g.get('max_players', 0) >= 5:
            players.append('5+')
        if g.get('max_players', 0) >= 6:
            players.append('6+')
        data_players = ' '.join(players)

        # Time: 30 / 31-60 / 60+ (parse first number from play_time)
        time_str = g.get('play_time', '60 min')
        time_match = re.search(r'(\d+)', time_str)
        time_max = int(time_match.group(1)) if time_match else 60
        if time_max <= 30:
            data_time = '30'
        elif time_max <= 60:
            data_time = '31-60'
        else:
            data_time = '60+'

        # Difficulty: easy / mid / hard
        diff = g.get('difficulty_label', '中等')
        if '簡單' in diff and '進階' in diff:
            data_diff = 'easy'  # 簡單至中等
        elif '簡單' in diff:
            data_diff = 'easy'
        elif '進階' in diff:
            data_diff = 'hard'  # 中等至進階 or 進階
        else:
            data_diff = 'mid'

        # Type: coop / party / vs (derive from category)
        category = g.get('category', [])
        if '合作' in category:
            data_type = 'coop'
        elif '派對' in category:
            data_type = 'party'
        else:
            data_type = 'vs'

        # Chinese: 繁中 / 簡中 / eng
        langs = g.get('language_versions', [])
        cn = []
        if '繁中' in langs: cn.append('繁中')
        if '簡中' in langs: cn.append('簡中')
        if not cn and any(x in langs for x in ('ENG', 'EN', 'DE', 'FR')):
            cn.append('eng')
        data_cn = ' '.join(cn) if cn else 'eng'

        _ai = g.get('ai_facts') or {}
        _play_line = escape_html(_ai.get('one_line_play') or g.get('tagline', ''))
        cards.append(f'''        <div class="game-card" data-players="{data_players}" data-time="{data_time}" data-diff="{data_diff}" data-type="{data_type}" data-cn="{data_cn}">
            <a class="game-card-inner" href="{g['id']}.html">
                <div class="game-card-box">{box_html}</div>
                <div class="game-card-body">
                    <h3 class="game-card-name-zh">{escape_html(g['name'])}</h3>
                    <p class="game-card-name-en">{escape_html(g['name_en'])}</p>
                    <p class="game-card-play">{_play_line}</p>
                    <div class="game-card-meta">
                        <span>👥 {g['min_players']}-{g['max_players']}人</span>
                        <span>⏱️ {escape_html(g['play_time'])}</span>
                        <span>📚 {escape_html(g['difficulty_label'])}</span>{pending}
                    </div>
                </div>
            </a>
            <a class="game-card-cta" href="../print/upload/">🖨️ 想做呢款嘅收納？→ 落單</a>
        </div>''')

    order_cta_html = order_cta(cls='cb-btn', form_label='📝 填表落單')
    cards_html = '\n'.join(cards)

    # === Sidebar: 5 個 quick query (blog-style, 每個都係 blog 文章 link) ===
    QUICK_QUERY = [
        {
            'id': 'q5', 'icon': '👥', 'title': '5 個人玩咩桌遊',
            'slug': '5-person-games',
            'games': ['camel-up', 'bohnanza', 'catan', 'manila', 'seti'],
        },
        {
            'id': 'q30', 'icon': '⏱️', 'title': '30 min 內完一局',
            'slug': '30-min-games',
            'games': ['camel-up', 'dnup'],
        },
        {
            'id': 'qnew', 'icon': '🆕', 'title': '新手第一次玩',
            'slug': 'newbie-games',
            'games': ['camel-up', 'dnup', 'take-time'],
        },
        {
            'id': 'qcoop', 'icon': '🤝', 'title': '合作桌遊',
            'slug': 'coop-games',
            'games': ['take-time'],
        },
        {
            'id': 'qcn', 'icon': '🇭🇰', 'title': '中文版',
            'slug': 'chinese-edition',
            'games': ['bohnanza', 'catan', 'take-time', 'project-l'],
        },
    ]

    # Build game lookup
    games_by_id = {g['id']: g for g in games}

    # Build sidebar quick-query HTML: 每個 query 都係 blog article link
    _pub_ids = {g['id'] for g in games}
    query_items = []
    for q in QUICK_QUERY:
        qgames = [x for x in q['games'] if x in _pub_ids]
        if len(qgames) != len(q['games']):
            continue                      # v3.6.0: 有遊戲下架 → 該速查頁唔顯示（避免文案對唔上）
        query_items.append(f'''        <a class="query-item" href="{q['slug']}.html">
            <span class="query-icon">{q['icon']}</span>
            <span class="query-title">{escape_html(q['title'])}</span>
            <span class="query-count">{len(qgames)} 個桌遊</span>
        </a>''')
    query_html = '\n'.join(query_items)
    query_sidebar_html = ('        <!-- 搵桌遊速查 -->\n        <div class="side-box">\n'
                          '            <h3>📝 搵桌遊速查</h3>\n' + query_html +
                          '\n        </div>') if len(query_items) >= 2 else ''

    # Build sidebar audience HTML (REMOVED in v3.0.6: user dropped 對應唔同角色 section)
    audience_html = ''

    # === Filter system HTML (核心功效, sticky top) ===
    # 2x2 grid; 人數/時間 為 radio (single-select), 難度/類型 為 checkbox (multi-select)
    filter_html = '''        <div class="filter-bar">
            <div class="filter-group">
                <span class="filter-group-label">👥 人數</span>
                <input type="radio" name="f-players" id="f-players-2-4" class="filter-input">
                <label for="f-players-2-4" class="filter-chip">2-4 人</label>
                <input type="radio" name="f-players" id="f-players-5+" class="filter-input">
                <label for="f-players-5+" class="filter-chip">5+ 人</label>
                <input type="radio" name="f-players" id="f-players-6+" class="filter-input">
                <label for="f-players-6+" class="filter-chip">6+ 人</label>
            </div>
            <div class="filter-group">
                <span class="filter-group-label">⏱️ 時間</span>
                <input type="radio" name="f-time" id="f-time-30" class="filter-input">
                <label for="f-time-30" class="filter-chip">≤30 min</label>
                <input type="radio" name="f-time" id="f-time-31-60" class="filter-input">
                <label for="f-time-31-60" class="filter-chip">31-60 min</label>
                <input type="radio" name="f-time" id="f-time-60+" class="filter-input">
                <label for="f-time-60+" class="filter-chip">60+ min</label>
            </div>
            <div class="filter-group">
                <span class="filter-group-label">🌶️ 難度</span>
                <input type="radio" name="f-diff" id="f-diff-easy" class="filter-input">
                <label for="f-diff-easy" class="filter-chip">簡單</label>
                <input type="radio" name="f-diff" id="f-diff-mid" class="filter-input">
                <label for="f-diff-mid" class="filter-chip">中等</label>
                <input type="radio" name="f-diff" id="f-diff-hard" class="filter-input">
                <label for="f-diff-hard" class="filter-chip">進階</label>
            </div>
            <div class="filter-group">
                <span class="filter-group-label">🎭 類型</span>
                <input type="checkbox" id="f-type-coop" class="filter-input">
                <label for="f-type-coop" class="filter-chip">合作</label>
                <input type="checkbox" id="f-type-party" class="filter-input">
                <label for="f-type-party" class="filter-chip">派對</label>
                <input type="checkbox" id="f-type-vs" class="filter-input">
                <label for="f-type-vs" class="filter-chip">對抗</label>
            </div>
        </div>'''

    return f'''<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>代打印服務 ＋ 桌遊教學 — {_tp}, {_legend}規則一站通 | UNITARY</title>
    <meta name="description" content="UNITARY 代打印服務：香港本地 3D 打印，價錢按成品計（已包材料、包裝同商用授權）。加 {_tp} 桌遊教學（規則、戰術、常見問題），睇完可以直接落單做收納。">
    <meta name="keywords" content="桌遊,教學,board game,香港桌遊,台灣桌遊,新手桌遊,繁體中文,{_names},UNITARY">
    <link rel="canonical" href="https://unitaryhk.com/board-game/">
    <meta property="og:title" content="桌遊教學網誌 — UNITARY">
    <meta property="og:description" content="為香港同台灣桌遊新手同愛好者而設。{_tp}, 用篩選即時搵啱你嘅桌遊。">
    <meta property="og:type" content="website">
    <meta name="twitter:card" content="summary_large_image">
    <link rel="stylesheet" href="../blog.css">
    <style>
    /* v3.6.3 inline: 收集需求 CTA */
    .collect-band {{ display:flex; gap:16px; align-items:center; justify-content:space-between; flex-wrap:wrap;
        background:linear-gradient(135deg,#FFF8F3 0%,#FFF1E6 100%); border:1px solid #FFE0CC;
        border-radius:12px; padding:16px 20px; margin:22px 0 8px; }}
    .collect-band .cb-text {{ flex:1 1 320px; font-size:.9rem; color:#4B5563; line-height:1.55; }}
    .collect-band .cb-text strong {{ color:#1F2937; display:block; margin-bottom:4px; font-size:1rem; }}
    .collect-band .cb-actions {{ display:flex; gap:10px; flex-wrap:wrap; }}
    .cb-btn {{ display:inline-block; background:#FF6B35; color:#fff; padding:9px 18px; border-radius:8px;
        font-size:.88rem; font-weight:600; text-decoration:none; white-space:nowrap; }}
    .cb-btn:hover {{ background:#E85A26; }}
    .cb-btn.alt {{ background:#1F2937; }}
    /* v4.3: 遊戲卡結構（div 包住 inner link + 落單 CTA；filter 仍用 .game-card 嘅 data-*）*/
    .game-grid .game-card {{ display:block; }}
.game-grid{{align-items:stretch}}
.game-card{{display:flex;flex-direction:column}}
.game-card-inner{{flex:1 1 auto;display:flex;flex-direction:column}}
.game-card-body{{flex:1 1 auto;display:flex;flex-direction:column}}
.game-card-meta{{margin-top:auto}}
.game-card-cta{{margin-top:auto}}
/* 等高卡 */
    .game-card-inner {{ display:flex; align-items:stretch; color:inherit; text-decoration:none; }}
    .game-card-play {{ font-size:.82rem; color:#4B5563; line-height:1.55; margin:0 0 8px; }}
    .game-card-cta {{ display:block; text-align:center; background:#FF6B35; color:#fff;
        padding:10px 14px; font-size:.85rem; font-weight:600; text-decoration:none;
        border-top:1px solid #eee; }}
    .game-card-cta:hover {{ background:#E85A26; color:#fff; }}
    </style>
</head>
<body>

<div class="nav"><div class="nav-inner">
    <a href="../index.html"><img src="../logo.png" alt="UNITARY"></a>
</div></div>

<div class="layout">
    <div class="main">
        <!-- v4.3: 主頁 hero = 代打印服務（商業目標：教學 → 收納/代打印 CTA → 落單）-->
        <div class="hero">
            <div class="hero-eyebrow">🖨️ UNITARY 代打印服務 ＋ 桌遊教學</div>
            <h1>你出需求，我印實體</h1>
            <p>我哋揀有商業授權嘅模型，用自己部打印機印出嚟，組裝測試過先交收。價錢按成品計（視乎用料重量）：已包材料、包裝，同該款模型嘅商用授權。{_color_short}下面嘅桌遊教學係免費內容，睇完可以直接落單做收納。</p>
            <p style="margin-top:10px">
                <a class="cb-btn" href="../print/">📋 價目表 ＋ 服務流程</a>
                <a class="cb-btn alt" href="../print/upload/">📝 落單表</a>
            </p>
        </div>

        <!-- Filter system (核心功效, sticky top) -->
{filter_html}

        <!-- Game list (純標題, 唔加 annotation) -->
        <h2 id="game-list">合選你的桌遊</h2>
        <p class="game-list-intro">每個桌遊點圖 click 入完整教學。</p>

        <div class="game-grid" id="game-grid">
{cards_html}
        </div>

        <!-- v4.3: 落單 CTA（統一：Google Form 單一入口；IG DM 問價已移除）-->
        <div class="collect-band">
            <div class="cb-text">
                <strong>🖨️ 想印嘢？填表落單</strong>
                <span>填表講需求 → 報價 → 付款 → 打印 → 組裝測試 → 交付。1–2 個工作天回覆報價。</span>
            </div>
            <div class="cb-actions">
                {order_cta_html}
            </div>
        </div>

    </div>

    <div class="side">

        <div style="background:#FFF8F3;border-left:4px solid #FF6B35;border-radius:0 8px 8px 0;padding:16px 20px;margin:0 0 24px">
            <h3 style="margin:0 0 6px;font-size:1.05rem;color:#1F2937">📥 免費下載</h3>
            <p style="margin:0 0 8px;font-size:.88rem;color:#6B7280">速查卡、進度追蹤表 —— 直接打印就得，完全免費。</p>
            <a href="../downloads/" style="display:inline-block;background:#FF6B35;color:#fff;padding:8px 16px;border-radius:6px;font-size:.88rem;font-weight:600;text-decoration:none">去下載 →</a>
        </div>
        <!-- 關於 UNITARY (置頂) -->
        <div class="side-box">
            <h3>📌 關於 UNITARY</h3>
            <div class="about-text">
                <p>UNITARY 係為香港同台灣桌遊新手同愛好者而設嘅教學網誌, Herry Ma 個人計劃。內容 base on 官方規則書 + BGG 數據 + 自己試玩經驗。</p>
                <p>
                    <a href="https://instagram.com/unitary.hk" target="_blank" rel="noopener">Instagram →</a>
                </p>
            </div>
        </div>

        {query_sidebar_html}
    </div>
</div>

<div class="blog-footer">
    <p>© 2026 UNITARY &nbsp;·&nbsp;
    <a href="../board-game/">← 開枱指南</a> &nbsp;·&nbsp;
    <a href="../downloads/">📥 免費資源</a> &nbsp;·&nbsp;
    <a href="../products/">🛒 產品</a> &nbsp;·&nbsp;
    <a href="../print/">🖨️ 代打印服務</a> &nbsp;·&nbsp;
    <a href="https://instagram.com/unitary.hk">Instagram</a> &nbsp;·&nbsp;
    <a href="../sitemap.xml">Sitemap</a> &nbsp;·&nbsp;
    CC BY 4.0</p>
</div>

{FILTER_JS}
</body>
</html>
'''


# === 7.5 Filter JS fallback (in-app browser 對 :has() chain timing 唔 reliable) ===
FILTER_JS = '''
<script>
// Filter JS fallback (因為 in-app browser 對 :has() chain timing 唔 reliable, 0% fetch / 純 DOM)
(function() {
  var gameGrid = document.getElementById('game-grid');
  if (!gameGrid) return;
  var inputs = document.querySelectorAll('.filter-input');
  var cards = Array.prototype.slice.call(gameGrid.querySelectorAll('.game-card'));
  var cardData = cards.map(function(c) {
    return {
      el: c,
      players: (c.getAttribute('data-players') || '').split(' '),
      time: (c.getAttribute('data-time') || '').split(' '),
      diff: (c.getAttribute('data-diff') || '').split(' '),
      type: (c.getAttribute('data-type') || '').split(' '),
    };
  });
  function getChecked(groupPrefix) {
    var vals = [];
    inputs.forEach(function(inp) {
      if (inp.id.indexOf(groupPrefix) === 0 && inp.checked) {
        vals.push(inp.id.substring(groupPrefix.length));
      }
    });
    return vals;
  }
  function updateFilter() {
    var pVals = getChecked('f-players-');
    var tVals = getChecked('f-time-');
    var dVals = getChecked('f-diff-');
    var tyVals = getChecked('f-type-');
    cardData.forEach(function(c) {
      var show = true;
      if (pVals.length && !pVals.some(function(v) { return c.players.indexOf(v) >= 0; })) show = false;
      else if (tVals.length && !tVals.some(function(v) { return c.time.indexOf(v) >= 0; })) show = false;
      else if (dVals.length && !dVals.some(function(v) { return c.diff.indexOf(v) >= 0; })) show = false;
      else if (tyVals.length && !tyVals.some(function(v) { return c.type.indexOf(v) >= 0; })) show = false;
      c.el.style.display = show ? '' : 'none';
    });
  }
  inputs.forEach(function(inp) { inp.addEventListener('change', updateFilter); });
  updateFilter();
})();
</script>
'''


# === 8. Main build ===
# === 8.5 Blog article page (5 query 嘅 link 目標) ===
def render_blog_article(query):
    games = load_games()
    games_by_id = {g['id']: g for g in games}

    # Build game cards for the article body
    article_cards = []
    for gid in query['games']:
        if gid not in games_by_id:
            continue
        g = games_by_id[gid]
        box_filename = g.get('box_image', '').split('/')[-1] if g.get('box_image') else ''
        box_html = f'<img src="images/{box_filename}?v={BUILD_HASH}" alt="{escape_html(g["name"])} 盒面" loading="lazy">' if box_filename else '🎲'
        article_cards.append(f'''        <a class="article-game-card" href="{g['id']}.html">
            <div class="article-game-card-box">{box_html}</div>
            <div class="article-game-card-body">
                <h3 class="article-game-card-name-zh">{escape_html(g['name'])}</h3>
                <p class="article-game-card-name-en">{escape_html(g['name_en'])}</p>
                <p class="article-game-card-tagline">{escape_html(g.get('tagline', ''))}</p>
                <p class="article-game-card-summary">{escape_html(g.get('summary', ''))}</p>
                <div class="article-game-card-meta">
                    <span>👥 {g['min_players']}-{g['max_players']}人</span>
                    <span>⏱️ {escape_html(g['play_time'])}</span>
                    <span>📚 {escape_html(g['difficulty_label'])}</span>
                </div>
            </div>
        </a>''')
    article_cards_html = '\n'.join(article_cards)

    return f'''<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{escape_html(query['title'])} — UNITARY 開枱指南</title>
    <meta name="description" content="{escape_html(query['intro'])}">
    <link rel="canonical" href="https://unitaryhk.com/board-game/{query['slug']}.html">
    <meta property="og:title" content="{escape_html(query['title'])} — UNITARY 開枱指南">
    <meta property="og:description" content="{escape_html(query['intro'])}">
    <meta property="og:type" content="article">
    <link rel="stylesheet" href="../blog.css">
</head>
<body>

<div class="nav"><div class="nav-inner">
    <a href="../index.html"><img src="../logo.png" alt="UNITARY"></a>
    <a href="index.html" style="margin-left:auto;color:#999;font-size:0.95rem">← 桌遊列表</a>
</div></div>

<div class="article-layout">
    <article class="article-main">
        <a href="index.html" class="back">← 返回桌遊列表</a>
        <div class="article-hero">
            <div class="hero-eyebrow">{escape_html(query['icon'])} {escape_html(query['best_for'])}</div>
            <h1>{escape_html(query['title'])}</h1>
            <p class="article-summary">{escape_html(query['intro'])}</p>
        </div>

        <div class="article-games">
{article_cards_html}
        </div>

        <hr>
        <p style="margin-top:40px"><a href="index.html" class="back">← 返回桌遊列表</a></p>
    </article>
</div>

<div class="blog-footer">
    <p>© 2026 UNITARY &nbsp;·&nbsp;
    <a href="../board-game/">← 開枱指南</a> &nbsp;·&nbsp;
    <a href="../downloads/">📥 免費資源</a> &nbsp;·&nbsp;
    <a href="../products/">🛒 產品</a> &nbsp;·&nbsp;
    <a href="../print/">🖨️ 代打印服務</a> &nbsp;·&nbsp;
    <a href="https://instagram.com/unitary.hk">Instagram</a> &nbsp;·&nbsp;
    <a href="../sitemap.xml">Sitemap</a> &nbsp;·&nbsp;
    CC BY 4.0</p>
</div>

</body>
</html>
'''


def render_downloads_page():
    """v3.6.2: /downloads/ 免費資源庫 —— 每個遊戲一節，之後可集結成「一本書」。"""
    games = [g for g in load_games() if g.get('downloads')]
    sections = []
    total = 0
    for g in games:
        cards = []
        for it in g['downloads']:
            total += 1
            cards.append(f'''            <a class="dl-card" href="{it['url']}">
                <div class="dl-icon">📄</div>
                <div class="dl-body">
                    <div class="dl-label">{escape_html(it['label'])}</div>
                    <div class="dl-desc">{escape_html(it.get('desc',''))}</div>
                    <div class="dl-meta">{escape_html(it.get('meta',''))}{(' ｜ <a href="' + it['alt_url'] + '">' + it.get('alt_label','') + '</a>') if it.get('alt_url') else ''}</div>
                </div>
                <div class="dl-cta">下載 →</div>
            </a>''')
        sections.append(f'''        <section class="dl-game">
            <h2>{escape_html(g['name'])} <span class="dl-en">{escape_html(g.get('name_en',''))}</span></h2>
            <p class="dl-game-desc">{escape_html(g.get('summary',''))}</p>
            <div class="dl-list">
{chr(10).join(cards)}
            </div>
            <p class="dl-back">← <a href="../board-game/{g['id']}.html">{escape_html(g['name'])} 完整教學</a></p>
        </section>''')

    form_btn = (f'<a class="dl-btn alt" href="{DEMAND_FORM_URL}" target="_blank" rel="noopener">📝 填表話我知 →</a>'
                if DEMAND_FORM_URL else '')
    body = chr(10).join(sections) if sections else '<section class="dl-game"><h2>陸續加入</h2><p class="dl-game-desc">其他桌遊嘅免費資源正在製作同審核中。</p></section>'

    return f'''<!DOCTYPE html>
<html lang="zh-Hant">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>免費下載 — 桌遊教學資源庫 | UNITARY</title>
    <meta name="description" content="免費打印嘅桌遊資源：速查卡、進度追蹤表。可自由打印分享，A4 直接印就得。">
    <link rel="canonical" href="https://unitaryhk.com/downloads/">
    <link rel="stylesheet" href="../blog.css">
    <style>
    .dl-wrap {{ max-width: 760px; margin: 0 auto; padding: 32px 20px 60px; }}
    .dl-hero {{ border-left: 4px solid #FF6B35; background: #FFF8F3; padding: 16px 20px; border-radius: 0 8px 8px 0; margin-bottom: 28px; }}
    .dl-hero h1 {{ margin: 0 0 6px; font-size: 1.5rem; color: #1F2937; }}
    .dl-hero p {{ margin: 0; color: #6B7280; font-size: .9rem; }}
    .dl-game {{ margin-bottom: 34px; }}
    .dl-game h2 {{ font-size: 1.15rem; margin: 0 0 6px; border-bottom: 2px solid #FF6B35; padding-bottom: 6px; }}
    .dl-en {{ font-size: .8rem; color: #9CA3AF; font-weight: 400; }}
    .dl-game-desc {{ color: #6B7280; font-size: .87rem; margin: 8px 0 14px; }}
    .dl-list {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; }}
    .dl-card {{ display: flex; align-items: flex-start; gap: 12px; background: #fff; border: 1px solid #E5E7EB;
                border-radius: 12px; padding: 14px 16px; text-decoration: none; color: inherit;
                box-shadow: 0 1px 3px rgba(0,0,0,.05); transition: border-color .15s, box-shadow .15s; }}
    .dl-card:hover {{ border-color: #FF6B35; box-shadow: 0 2px 8px rgba(255,107,53,.15); }}
    .dl-icon {{ font-size: 1.3rem; }}
    .dl-body {{ flex: 1; min-width: 0; }}
    .dl-label {{ font-weight: 700; font-size: .95rem; color: #1F2937; }}
    .dl-desc {{ font-size: .82rem; color: #6B7280; margin: 4px 0; line-height: 1.5; }}
    .dl-meta {{ font-size: .76rem; color: #9CA3AF; }}
    .dl-cta {{ color: #FF6B35; font-weight: 600; font-size: .82rem; white-space: nowrap; }}
    .dl-back {{ font-size: .85rem; margin-top: 12px; }}
    .dl-collect {{ background: linear-gradient(135deg,#FFF8F3 0%,#FFF1E6 100%); border: 1px solid #FFE0CC;
                   border-radius: 12px; padding: 18px 20px; margin: 30px 0 18px; }}
    .dl-collect h3 {{ margin: 0 0 8px; font-size: 1.05rem; color: #1F2937; }}
    .dl-collect p {{ margin: 0 0 12px; font-size: .9rem; color: #4B5563; line-height: 1.6; }}
    .dl-actions {{ display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }}
    .dl-btn {{ display: inline-block; background: #FF6B35; color: #fff; padding: 9px 18px;
               border-radius: 8px; font-size: .9rem; font-weight: 600; text-decoration: none; }}
    .dl-btn:hover {{ background: #E85A26; }}
    .dl-btn.alt {{ background: #1F2937; }}
    .dl-note {{ font-size: .8rem; color: #9CA3AF; margin: 12px 0 0 !important; }}
    .dl-tips {{ background: #FAFAFA; border: 1px solid #EEE; border-radius: 8px; padding: 14px 18px; font-size: .85rem; color: #4B5563; }}
    .dl-tips strong {{ color: #1F2937; }}
    .dl-tips li {{ margin-bottom: 4px; }}
    </style>
</head>
<body>
<div class="nav"><div class="nav-inner">
    <a href="../index.html"><img src="../logo.png" alt="UNITARY"></a>
</div></div>

<div class="dl-wrap">
    <div class="dl-hero">
        <h1>📥 免費下載 — 桌遊教學資源庫</h1>
        <p>全部可自由打印、分享（請勿修改內容或移除出處）。每隻遊戲一節，會陸續增加。</p>
    </div>

{body}

    <div class="dl-collect">
        <h3>🎯 想要咩？話我知</h3>
        <p>邊隻遊戲想要<strong>速查表</strong>／<strong>配件</strong>？或者玩嘅時候覺得邊度唔順？
        <strong>DM 我 —— 多人問嘅我就優先做。</strong></p>
        <div class="dl-actions">
            <a class="dl-btn" href="{IG_DM}" target="_blank" rel="noopener">📷 Instagram DM →</a>
            {form_btn}
        </div>
        <p class="dl-note">📌 新遊戲、新速查表、新配件 —— 會優先通知 DM 過我嘅人。</p>
    </div>

    <div class="dl-tips">
        <strong>🖨️ 打印建議</strong>
        <ul>
            <li>用 <strong>A4</strong>、紙張設定揀「<strong>實際大小 / 100%</strong>」（唔好揀「fit to page」，否則尺寸唔準）</li>
            <li>速查卡印完沿裁切線剪開，可套 66×91mm 卡套（標準撲克尺寸）</li>
            <li>黑白打印都睇得清（彩色更易分辨）</li>
            <li>想耐用啲：用 200g 卡紙，或者印完過膠</li>
        </ul>
    </div>

    <p style="font-size:.8rem;color:#9CA3AF;margin-top:22px">
        資源庫持續更新 ｜ <a href="../board-game/">回教學首頁</a> ｜
        規則內容以官方規則書為準，並附官方來源連結。
    </p>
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
'''


# ═══════════════════════════════════════════════════════════════
# v3.7.0: 產品層（/products/）—— 三層階梯 + 訂製流程
# ═══════════════════════════════════════════════════════════════
PRODUCTS_CSS = """
.p-wrap { max-width: 900px; margin: 0 auto; padding: 30px 20px 60px; }
.p-hero { border-left: 4px solid #FF6B35; background: linear-gradient(135deg,#FFF8F3 0%,#FFF1E6 100%);
  padding: 20px 22px; border-radius: 0 10px 10px 0; margin-bottom: 30px; }
.p-hero h1 { margin: 0 0 8px; font-size: 1.55rem; color: #1F2937; }
.p-hero .quote { margin: 10px 0 0; font-size: .9rem; color: #B45309; font-style: italic; }
.p-hero p { margin: 6px 0 0; color: #6B7280; font-size: .92rem; line-height: 1.6; }
.p-h2 { font-size: 1.15rem; margin: 34px 0 14px; border-bottom: 2px solid #FF6B35; padding-bottom: 6px; }
.tiers { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px,1fr)); gap: 14px; }
.tier { background:#fff; border:1px solid #E5E7EB; border-radius:12px; padding:18px;
  display:flex; flex-direction:column; box-shadow:0 1px 3px rgba(0,0,0,.05); }
.tier.hi { border-color:#FF6B35; box-shadow:0 2px 10px rgba(255,107,53,.15); }
.tier .ic { font-size:1.6rem; }
.tier h3 { margin:6px 0 2px; font-size:1.05rem; color:#1F2937; }
.tier .tag { font-size:.78rem; color:#9CA3AF; margin-bottom:8px; }
.tier .price { font-size:1.1rem; font-weight:700; color:#FF6B35; margin:8px 0; }
.tier .desc { font-size:.85rem; color:#6B7280; line-height:1.55; flex:1; }
.tier ul { margin:10px 0 14px; padding-left:18px; font-size:.83rem; color:#4B5563; }
.tier li { margin-bottom:3px; }
.p-btn { display:block; text-align:center; background:#FF6B35; color:#fff; padding:10px 16px;
  border-radius:8px; font-size:.88rem; font-weight:600; text-decoration:none; }
.p-btn:hover { background:#E85A26; }
.items { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:14px; }
.item { background:#fff; border:1px solid #E5E7EB; border-radius:12px; padding:16px; }
.item h3 { margin:0 0 6px; font-size:1rem; color:#1F2937; }
.item .meta { font-size:.78rem; color:#9CA3AF; margin-bottom:8px; }
.item .badge { display:inline-block; padding:2px 8px; border-radius:10px; font-size:.72rem;
  background:#DCFCE7; color:#166534; margin-right:6px; }
.item .badge.dev { background:#FEF3C7; color:#92400E; }
.item p { font-size:.85rem; color:#6B7280; line-height:1.55; margin:8px 0; }
.item a { font-size:.85rem; color:#FF6B35; font-weight:600; text-decoration:none; }
.band { background:linear-gradient(135deg,#FFF8F3 0%,#FFF1E6 100%); border:1px solid #FFE0CC;
  border-radius:12px; padding:20px; margin:30px 0; text-align:center; }
.band h3 { margin:0 0 8px; font-size:1.05rem; color:#1F2937; }
.band p { margin:0 0 14px; font-size:.9rem; color:#6B7280; }
.band .row { display:flex; gap:10px; justify-content:center; flex-wrap:wrap; }
.band .row a { display:inline-block; padding:10px 20px; border-radius:8px; font-size:.9rem;
  font-weight:600; text-decoration:none; background:#FF6B35; color:#fff; }
.band .row a.alt { background:#1F2937; }
.story { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:14px; }
.story div { background:#FAFAFA; border:1px solid #EEE; border-radius:10px; padding:16px; }
.story h4 { margin:0 0 6px; font-size:.95rem; color:#1F2937; }
.story p { margin:0; font-size:.83rem; color:#6B7280; line-height:1.55; }
.step { display:flex; gap:14px; padding:14px 0; border-bottom:1px solid #F0F0F0; }
.step .n { flex:0 0 34px; height:34px; border-radius:50%; background:#FF6B35; color:#fff;
  display:flex; align-items:center; justify-content:center; font-weight:700; font-size:.9rem; }
.step h4 { margin:0 0 4px; font-size:.95rem; color:#1F2937; }
.step p { margin:0; font-size:.85rem; color:#6B7280; line-height:1.55; }
.faq { border:1px solid #EEE; border-radius:10px; padding:14px 18px; margin-bottom:10px; background:#fff; }
.faq h4 { margin:0 0 6px; font-size:.92rem; color:#1F2937; }
.faq p { margin:0; font-size:.85rem; color:#6B7280; line-height:1.55; }
.need { background:#FAFAFA; border:1px solid #EEE; border-radius:10px; padding:16px 20px; }
.need li { font-size:.86rem; color:#4B5563; margin-bottom:5px; }
/* ── v4.0: /print/ 代打印服務頁 ── */
.tier-row { display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:14px; }
.tier-row .tier .spec { font-size:.8rem; color:#6B7280; line-height:1.6; margin:2px 0 6px; }
.tier-row .tier .price { font-size:1.35rem; }
.addons { display:grid; grid-template-columns:repeat(auto-fit,minmax(240px,1fr)); gap:12px; }
.addon { background:#fff; border:1px solid #E5E7EB; border-left:4px solid #FF6B35;
  border-radius:10px; padding:14px 16px; }
.addon h4 { margin:0 0 4px; font-size:.95rem; color:#1F2937; }
.addon .price { font-size:.9rem; font-weight:700; color:#FF6B35; margin:0 0 5px; }
.addon p { margin:0; font-size:.83rem; color:#6B7280; line-height:1.6; }
.mat { background:#fff; border:1px solid #E5E7EB; border-radius:12px; padding:18px; }
.mat .swatch { display:inline-block; width:22px; height:22px; border-radius:5px;
  border:1px solid #D1D5DB; vertical-align:-4px; margin-right:6px; }
.mat h3 { margin:0 0 2px; font-size:1.02rem; color:#1F2937; }
.mat .role { font-size:.8rem; color:#B45309; font-weight:600; margin-bottom:8px; }
.mat p { font-size:.86rem; color:#6B7280; line-height:1.65; margin:0 0 8px; }
.mat .warn { font-size:.8rem; color:#B45309; background:#FFFBEB; border:1px solid #FDE68A;
  border-radius:8px; padding:8px 10px; line-height:1.6; }
.discl { background:#fff; border:1px solid #E5E7EB; border-left:4px solid #991B1B;
  border-radius:12px; padding:16px 20px; margin-bottom:12px; }
.discl h3 { margin:0 0 6px; font-size:.98rem; color:#1F2937; }
.discl p { margin:0; font-size:.87rem; color:#4B5563; line-height:1.7; }
.paybox { background:#F9FAFB; border:1px dashed #D1D5DB; border-radius:12px; padding:18px 20px; }
.paybox .pending { font-size:.85rem; color:#B45309; background:#FFFBEB; border:1px solid #FDE68A;
  border-radius:8px; padding:10px 12px; line-height:1.65; margin-top:12px; }
.paybox .pending code { background:#fff; border:1px solid #E5E7EB; border-radius:4px;
  padding:1px 5px; font-size:.8rem; color:#6B7280; }
.pay-methods { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:12px;
  margin-bottom:14px; }
.pay-method { background:#fff; border:1px solid #E5E7EB; border-radius:10px; padding:14px 16px; }
.pay-method h4 { margin:0 0 4px; font-size:.92rem; color:#1F2937; }
.pay-method p { margin:0; font-size:.82rem; color:#6B7280; line-height:1.6; }
.pcta { display:inline-block; background:#FF6B35; color:#fff; padding:12px 24px; border-radius:8px;
  font-size:.95rem; font-weight:600; text-decoration:none; }
.pcta:hover { background:#E85A26; }
.pcta.off { background:#9CA3AF; cursor:not-allowed; }
.pbtn { display:inline-block; background:#1F2937; color:#fff; padding:10px 20px; border-radius:8px;
  font-size:.88rem; font-weight:600; text-decoration:none; }
.pbtn:hover { background:#374151; }
/* ── v4.1: /print/ 成品價計價區塊 + 可商用模型目錄 ── */
.pg-box { background:#fff; border:1px solid #E5E7EB; border-left:4px solid #FF6B35;
  border-radius:12px; padding:18px 20px; margin-bottom:14px; }
.pg-rates { display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:12px; margin-bottom:14px; }
.pg-rate { background:#FFF8F3; border:1px solid #FFE0CC; border-radius:10px; padding:14px 16px; }
.pg-rate .k { font-size:.85rem; font-weight:600; color:#4B5563; }
.pg-rate .v { font-size:1.45rem; font-weight:700; color:#FF6B35; margin:4px 0 2px; }
.pg-rate .v .u { font-size:.9rem; color:#6B7280; font-weight:600; }
.pg-rate .h { font-size:.78rem; color:#9CA3AF; }
.pg-cols { display:grid; grid-template-columns:repeat(auto-fit,minmax(250px,1fr)); gap:12px; margin-bottom:12px; }
.pg-list { background:#FAFAFA; border:1px solid #EEE; border-radius:10px; padding:12px 16px; }
.pg-list h4 { margin:0 0 6px; font-size:.9rem; color:#1F2937; }
.pg-list li { font-size:.83rem; color:#4B5563; line-height:1.65; margin-bottom:4px; }
.pg-list.excl { background:#FFF7ED; border-color:#FED7AA; }
.pg-min { font-size:.87rem; color:#92400E; background:#FFFBEB; border:1px solid #FDE68A;
  border-radius:8px; padding:10px 12px; line-height:1.65; margin:0 0 14px; }
.pg-ex h4 { margin:16px 0 6px; font-size:.9rem; color:#1F2937; }
.pg-table { width:100%; border-collapse:collapse; font-size:.86rem; }
.pg-table th, .pg-table td { border:1px solid #E5E7EB; padding:8px 10px; text-align:left; }
.pg-table th { background:#F9FAFB; font-size:.8rem; color:#4B5563; }
.pg-table td.num { font-weight:700; color:#FF6B35; }
.pg-note { font-size:.85rem; color:#4B5563; background:#F9FAFB; border:1px solid #E5E7EB;
  border-left:4px solid #9CA3AF; border-radius:10px; padding:12px 14px; line-height:1.7; margin:0 0 14px; }
.pg-scope { background:#fff; border:1px solid #E5E7EB; border-radius:12px; padding:16px 20px; }
.pg-scope h4 { margin:0 0 8px; font-size:.95rem; color:#1F2937; }
.pg-scope li { font-size:.86rem; color:#4B5563; line-height:1.7; margin-bottom:6px; }
.mat .dry { font-size:.8rem; color:#4B5563; background:#F9FAFB; border:1px solid #E5E7EB;
  border-radius:8px; padding:8px 10px; line-height:1.6; margin:0 0 8px; }
/* 可商用模型目錄 */
.cat-box { background:#fff; border:1px solid #E5E7EB; border-left:4px solid #991B1B;
  border-radius:12px; padding:18px 20px; }
.cat-intro { font-size:.87rem; color:#4B5563; line-height:1.7; margin:0 0 12px; }
.cat-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(250px,1fr)); gap:12px; margin-bottom:12px; }
.cat-item { background:#FAFAFA; border:1px dashed #D1D5DB; border-radius:10px; padding:12px 14px; }
.cat-item h4 { margin:0 0 6px; font-size:.95rem; color:#1F2937; }
.cat-item .f { font-size:.78rem; color:#9CA3AF; margin-bottom:2px; }
.cat-item .v { font-size:.85rem; color:#B45309; font-weight:600; line-height:1.6; }
.cat-item .v.ok { color:#166534; }
.cat-item .v.warn { color:#B45309; background:#FFFBEB; border:1px solid #FDE68A; border-radius:6px; padding:2px 6px; }
.cat-item .src { font-size:.8rem; margin-top:6px; }
.cat-item .src a { color:#FF6B35; font-weight:600; text-decoration:none; }
.cat-h3 { margin:18px 0 8px; font-size:.92rem; color:#1F2937; font-weight:700; }
.cat-h3:first-child { margin-top:0; }
.cat-h4 { margin:14px 0 6px; font-size:.86rem; color:#4B5563; font-weight:600; }
.cat-note { font-size:.83rem; color:#B45309; background:#FFFBEB; border:1px solid #FDE68A;
  border-radius:8px; padding:10px 12px; line-height:1.65; margin:0 0 12px; }
.cat-scope { font-size:.85rem; color:#4B5563; line-height:1.7; margin:0; }
/* ── v4.4: 網店格式產品卡（shop spec：Folded Space／TowerRex／烏鴉盒子／MonsterGeek）── */
.shop-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(232px,1fr)); gap:14px; margin-bottom:16px; }
.shop-grid.feat { grid-template-columns:repeat(auto-fill,minmax(258px,1fr)); }
.feat-intro { font-size:.87rem; color:#4B5563; line-height:1.7; margin:-6px 0 12px; }
.shop-card { display:flex; flex-direction:column; background:#fff; border:1px solid #E5E7EB;
  border-radius:12px; overflow:hidden; transition:box-shadow .15s ease, transform .15s ease; }
.shop-card:hover { box-shadow:0 4px 14px rgba(0,0,0,.12); transform:translateY(-2px); }
.shop-card .ph { position:relative; display:block; aspect-ratio:4/3; background:#F3F4F6; }
.shop-card .ph img { width:100%; height:100%; object-fit:cover; display:block; }
.shop-card .ph .noimg { width:100%; height:100%; display:flex; flex-direction:column;
  align-items:center; justify-content:center; gap:6px; color:#9CA3AF; font-size:.8rem;
  background:repeating-linear-gradient(45deg,#FAFAFA,#FAFAFA 12px,#F3F4F6 12px,#F3F4F6 24px); }
.shop-card .ph .noimg .ic { font-size:2rem; }
.shop-card .credit { position:absolute; left:0; right:0; bottom:0; font-size:.68rem; color:#fff;
  background:rgba(17,24,39,.55); padding:3px 8px; }
.shop-card a.credit:hover { background:rgba(17,24,39,.8); }
.shop-card .bd { display:flex; flex-direction:column; gap:8px; flex:1; padding:12px 14px 14px; }
.shop-card h4 { margin:0; font-size:.98rem; line-height:1.4; color:#1F2937; }
.shop-card .note { margin:0; font-size:.8rem; color:#6B7280; line-height:1.6; }
.shop-card .badges { display:flex; flex-wrap:wrap; gap:6px; }
.shop-card .b { font-size:.72rem; font-weight:600; border-radius:999px; padding:3px 9px;
  background:#F3F4F6; color:#4B5563; white-space:nowrap; }
.shop-card .b.fire { background:#FFF7ED; color:#C2410C; border:1px solid #FED7AA; }
.shop-card .b.ok { background:#F0FDF4; color:#166534; border:1px solid #BBF7D0; }
.shop-card .b.dl { background:#EFF6FF; color:#1D4ED8; border:1px solid #BFDBFE; }
.shop-card .b.warn { background:#FFFBEB; color:#92400E; border:1px solid #FDE68A; }
.shop-card .spec { margin:0; font-size:.78rem; color:#6B7280; line-height:1.7; }
.shop-card .spec a { color:#FF6B35; font-weight:600; text-decoration:none; }
.shop-card .price-row { margin-top:auto; display:flex; align-items:center;
  justify-content:space-between; gap:8px; border-top:1px dashed #E5E7EB; padding-top:10px; }
.shop-card .price .n { font-size:1.18rem; font-weight:700; color:#FF6B35; }
.shop-card .price .h { display:block; font-size:.66rem; color:#9CA3AF; }
.shop-card .obtn { background:#1F2937; color:#fff; font-size:.8rem; font-weight:600;
  padding:8px 12px; border-radius:8px; text-decoration:none; white-space:nowrap; }
.shop-card .obtn:hover { background:#FF6B35; }
.shop-card .meta { margin:0; font-size:.74rem; color:#9CA3AF; line-height:1.6; }
.shop-card .meta a { color:#FF6B35; font-weight:600; text-decoration:none; }
/* v4.5 網店卡（Herry 逐字修訂版）：中主英細命名＋tag＋短 badge */
.shop-card h4 a { color:#1F2937; text-decoration:none; }
.shop-card h4 a:hover { color:#FF6B35; }
.shop-card h4 .en { display:block; font-size:.74rem; font-weight:400; color:#9CA3AF; margin-top:2px; }
.shop-card .tag-chip, .item-title .tag-chip { align-self:flex-start; font-size:.7rem; font-weight:700;
  letter-spacing:.4px; color:#7C3AED; background:#F5F3FF; border:1px solid #DDD6FE;
  border-radius:6px; padding:2px 8px; }
/* v4.5 badge 樣式通用化（shop-card 同詳情頁共用） */
.badges { display:flex; flex-wrap:wrap; gap:6px; }
.item-title + .badges { margin:0 0 14px; }
.badges .b { font-size:.74rem; font-weight:600; border-radius:999px; padding:3px 10px;
  background:#F3F4F6; color:#4B5563; white-space:nowrap; }
.badges .b.fire { background:#FFF7ED; color:#C2410C; border:1px solid #FED7AA; }
.badges .b.ok { background:#F0FDF4; color:#166534; border:1px solid #BBF7D0; }
.badges .b.dl { background:#EFF6FF; color:#1D4ED8; border:1px solid #BFDBFE; }
.badges .b.warn { background:#FFFBEB; color:#92400E; border:1px solid #FDE68A; }
/* v4.5 詳情頁 print/item/<id>.html */
.crumb { font-size:.86rem; margin:0 0 14px; }
.crumb a { color:#FF6B35; font-weight:600; text-decoration:none; }
.item-gal { display:grid; grid-template-columns:1fr 1fr; gap:12px; margin:0 0 18px; }
.item-gal figure { margin:0; background:#F9FAFB; border:1px solid #E5E7EB; border-radius:12px; overflow:hidden; }
.item-gal .gal-main { grid-column:1 / -1; }
.item-gal img { width:100%; aspect-ratio:4/3; object-fit:cover; display:block; }
.item-gal figcaption { font-size:.72rem; color:#9CA3AF; padding:6px 10px; line-height:1.5; }
.item-gal figcaption a { color:#FF6B35; }
.item-title { margin:0 0 10px; }
.item-title h1 { margin:6px 0 4px; font-size:1.5rem; line-height:1.35; color:#111827; }
.item-title .en { font-size:.95rem; color:#9CA3AF; font-weight:400; }
.cn-note { font-size:.78rem; color:#6B7280; line-height:1.7; margin:4px 0 0; }
.item-buyrow { display:flex; align-items:center; justify-content:space-between; gap:12px;
  flex-wrap:wrap; background:#fff; border:1px dashed #E5E7EB; border-radius:10px;
  padding:12px 16px; margin:0 0 18px; }
.item-buyrow .price .n { font-size:1.35rem; font-weight:700; color:#FF6B35; }
.item-buyrow .price .h { display:block; font-size:.68rem; color:#9CA3AF; }
.item-buyrow .obtn { background:#FF6B35; color:#fff; font-weight:700; font-size:.95rem;
  padding:12px 20px; border-radius:9px; text-decoration:none; white-space:nowrap; }
.item-buyrow .obtn:hover { background:#E85A26; }
.item-sec { background:#fff; border:1px solid #E5E7EB; border-radius:12px; padding:16px 18px; margin:0 0 16px; }
.item-sec h3 { margin:0 0 10px; font-size:1rem; color:#111827; }
.item-sec ul { margin:0; padding-left:18px; font-size:.88rem; color:#4B5563; line-height:1.8; }
.item-sec ul li { margin-bottom:4px; }
.item-sec p { font-size:.88rem; color:#4B5563; line-height:1.8; margin:0 0 8px; }
.item-sec .lic-line { font-size:.84rem; color:#6B7280; line-height:1.8; margin:6px 0; }
.item-sec .lic-line strong { color:#374151; }
.item-sec code { font-size:.78rem; background:#F9FAFB; border:1px solid #E5E7EB;
  border-radius:4px; padding:1px 6px; word-break:break-all; }
"""

P_NAV = ('<div class="nav"><div class="nav-inner">'
         '<a href="../board-game/"><img src="../logo.png" alt="UNITARY"></a>'
         '</div></div>')

# v4.0: footer 加「🖨️ 代打印服務」入口（全部生成頁共用同一份連結清單）
# depth = 由網站根目錄起計嘅層數（/print/ = 1、/print/upload/ = 2）
FOOT_LINKS = [
    ('board-game/', '← 開枱指南'),
    ('print/', '🖨️ 代打印服務'),
    ('downloads/', '📥 免費資源'),
    ('blog/', '📖 部落格'),
    ('products/', '🛒 產品'),
]

def _p_nav(depth=1):
    up = '../' * depth
    return ('<div class="nav"><div class="nav-inner">'
            '<a href="' + up + 'board-game/"><img src="' + up + 'logo.png" alt="UNITARY"></a>'
            '</div></div>')

def _p_foot(depth=1):
    up = '../' * depth
    links = ' &nbsp;·&nbsp; '.join(
        '<a href="' + up + href + '">' + label + '</a>' for href, label in FOOT_LINKS)
    return ('<div class="blog-footer"><p>© 2026 UNITARY &nbsp;·&nbsp; ' + links
            + ' &nbsp;·&nbsp; <a href="https://instagram.com/unitary.hk">Instagram</a>'
            + ' &nbsp;·&nbsp; <a href="' + up + 'sitemap.xml">Sitemap</a>'
            + '</p></div></body></html>')

P_FOOT = _p_foot(1)
P_EXT = ' target="_blank" rel="noopener"'

def _p_head(title, desc, canonical, depth=1, jsonld=''):
    up = '../' * depth
    ld = ('<script type="application/ld+json">\n' + jsonld + '\n</script>\n') if jsonld else ''
    return ('<!DOCTYPE html>\n<html lang="zh-Hant">\n<head>\n<meta charset="UTF-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
            '<title>' + title + '</title>\n<meta name="description" content="' + desc + '">\n'
            '<link rel="canonical" href="' + canonical + '">\n'
            '<link rel="stylesheet" href="' + up + 'blog.css">\n'
            '<style>' + PRODUCTS_CSS + '</style>\n' + ld
            + '</head>\n<body>\n' + _p_nav(depth))

def render_products_page():
    d = json.loads((ROOT / 'products.json').read_text(encoding='utf-8'))
    tiers = ''
    for i, t in enumerate(d['tiers']):
        pts = ''.join('<li>' + escape_html(x) + '</li>' for x in t['points'])
        tgt = P_EXT if t['cta_url'].startswith('http') else ''
        tiers += ('<div class="tier' + (' hi' if i == 2 else '') + '">'
                  + '<div class="ic">' + t['icon'] + '</div>'
                  + '<h3>' + escape_html(t['name']) + '</h3>'
                  + '<div class="tag">' + escape_html(t['tag']) + '</div>'
                  + '<div class="price">' + escape_html(t['price']) + '</div>'
                  + '<div class="desc">' + escape_html(t['desc']) + '</div>'
                  + '<ul>' + pts + '</ul>'
                  + '<a class="p-btn" href="' + t['cta_url'] + '"' + tgt + '>'
                  + escape_html(t['cta_label']) + '</a></div>')
    items = ''
    for it in d['items']:
        badge = 'badge' if it['status'] == '已上架' else 'badge dev'
        items += ('<div class="item"><h3>' + escape_html(it['name']) + '</h3>'
                  + '<div class="meta"><span class="' + badge + '">' + escape_html(it['status'])
                  + '</span>' + escape_html(it['tier']) + ' ｜ ' + escape_html(it['price']) + '</div>'
                  + '<p>' + escape_html(it['desc']) + '</p>'
                  + '<a href="' + it['url'] + '">' + escape_html(it['url_label']) + '</a></div>')
    demand = ('<a class="alt" href="' + DEMAND_FORM_URL + '"' + P_EXT + '>📝 填表查詢</a>'
              if DEMAND_FORM_URL else '')
    body = ('<div class="p-wrap">\n'
            '<div class="p-hero"><h1>🛒 UNITARY 產品</h1>\n'
            '<p>' + escape_html(d['intro']) + '</p>\n'
            '<p class="quote">「' + escape_html(d['tagline']) + '」</p></div>\n\n'
            '<div class="band" style="text-align:left"><h3>🖨️ 想印嘢？直接用代打印服務</h3>\n'
            '<p>你交 STL，我用 PETG 或者 PLA 印出嚟，組裝測試過先交收。'
            '價錢按成品計（視乎用料重量，已包材料、包裝同商用授權）—— '
            '<a href="../print/" style="color:#FF6B35;font-weight:600">睇完整價目表同流程 →</a></p></div>\n\n'
            '<h2 class="p-h2">三種買法</h2>\n<div class="tiers">' + tiers + '</div>\n\n'
            '<h2 class="p-h2">產品</h2>\n<div class="items">' + items + '</div>\n\n'
            '<div class="band"><h3>✏️ 想訂製你嘅個人特色棋子？</h3>\n'
            '<p>話我知係邊隻遊戲，我幫你設計 —— 按你嗰盒嘅實際尺寸做，一體成型、零螺絲零膠水，唔使扔原盒。</p>\n'
            '<div class="row"><a href="custom.html">睇訂製流程 →</a>'
            + demand + '</div></div>\n\n'
            '<h2 class="p-h2">設計取向</h2>\n<div class="story">\n'
            '<div><h4>🧩 一體成型（方向）</h4><p>設計方向係盡量一件過，印完拎出嚟就即用，唔使砌。未建模、未打印測試。</p></div>\n'
            '<div><h4>🎲 可拆托盤（方向）</h4><p>設計方向係整盤拎出嚟即刻上枱玩，放返入原盒唔會散。未實測。</p></div>\n'
            '<div><h4>📐 卡套適配（方向）</h4><p>卡格位要按實卡套厚度計，預留幾多要量咗先知。未實測。</p></div>\n'
            '<div><h4>📏 直立擺放（方向）</h4><p>設計成可以直立擺喺書架，唔會倒唔會散。未實測。</p></div>\n'
            '<div><h4>🎯 公差（未實測）</h4><p>公差要等第一次打印測試出嚟先定，呢個階段唔會預先寫一個數。</p></div>\n'
            '<div><h4>🇭🇰 香港製造</h4><p>本地設計同生產。</p></div>\n'
            '</div>\n'
            '<p style="font-size:.83rem;color:#6B7280;line-height:1.7;margin-top:12px">'
            '⚠️ 上面呢啲係設計方向。除咗標示「已上架・有實測打印記錄」嗰啲，其餘未量度、未建模、未打印測試，'
            '<b>不能直接落單生產</b>，亦都未有一個實體定價。</p>\n</div>')
    return _p_head('產品 — 桌遊收納系統 | UNITARY',
                   'UNITARY 桌遊收納系統：STL 檔案、訂製個人特色棋子，同代打印服務（你交 STL、我印實體，價錢按成品計，視乎用料重量）。'
                   '24 款收納設計屬設計構想・未實測、尚未可落單。所有落單經 Google Form。',
                   'https://unitaryhk.com/products/') + body + P_FOOT

def render_custom_page():
    d = json.loads((ROOT / 'products.json').read_text(encoding='utf-8'))
    steps = ''.join('<div class="step"><div class="n">' + n + '</div><div><h4>' + escape_html(t)
                    + '</h4><p>' + escape_html(x) + '</p></div></div>' for n, t, x in d['custom_steps'])
    need = ''.join('<li>' + escape_html(x) + '</li>' for x in d['custom_need'])
    faq = ''.join('<div class="faq"><h4>' + escape_html(q) + '</h4><p>' + escape_html(a) + '</p></div>'
                  for q, a in d['custom_faq'])
    demand = ('<a href="' + DEMAND_FORM_URL + '"' + P_EXT + '>📝 填表查詢 →</a>'
              if DEMAND_FORM_URL else '')
    body = ('<div class="p-wrap">\n'
            '<div class="p-hero"><h1>✏️ 訂製你嘅個人特色棋子</h1>\n'
            '<p>按你手上嗰盒嘅實際尺寸做：一體成型、零螺絲零膠水，卡套適配，可以直立擺放。唔使扔原盒。</p>\n'
            '<p class="quote">價格範圍：HKD 280 起（視乎尺寸同格數）</p></div>\n\n'
            '<h2 class="p-h2">訂製流程</h2>\n<div class="steps">' + steps + '</div>\n\n'
            '<h2 class="p-h2">要準備咩</h2>\n<div class="need"><ul>' + need + '</ul></div>\n\n'
            '<div class="band"><h3>準備好未？</h3>\n'
            '<p>填表就有齊所需資料。我通常 1–2 日內回覆報價。</p>\n'
            '<div class="row">' + demand + '</div></div>\n\n'
            '<h2 class="p-h2">常見問題</h2>\n' + faq + '\n</div>')
    return _p_head('訂製桌遊收納盒 — 流程同報價 | UNITARY',
                   'UNITARY 訂製個人特色棋子：按你嘅角色造型客製 3D 打印公仔，一體成型、零螺絲零膠水，香港製造。落單經 Google Form，回覆報價 1–2 個工作天。',
                   'https://unitaryhk.com/products/custom.html') + body + P_FOOT


# ═══════════════════════════════════════════════════════════════
# v4.0: /print/ 代打印服務（單一真相源 = board-game/print-service.json）
# ═══════════════════════════════════════════════════════════════
def load_print_service():
    return json.loads((ROOT / 'print-service.json').read_text(encoding='utf-8'))


def _unit_rate(ps):
    """內部每克價（PETG = PLA 同價）—— 淨係用嚟計每款成品售價，唔好 render 上網。"""
    pg = ps.get('per_gram') or {}
    return float(pg.get('petg') if pg.get('petg') is not None
                 else (pg.get('pla') if pg.get('pla') is not None else 0.6))


def finished_price(ps, grams):
    """成品售價 = grams_estimate × 內部每克價，四捨五入到整數 HK$。"""
    return int(float(grams) * _unit_rate(ps) + 0.5)

def item_price(ps, it):
    """price_override 優先（Herry 拍板價），否則克重 × 每克價。"""
    _ov = it.get('price_override')
    if _ov:
        return int(round(float(_ov)))
    return finished_price(ps, int(it.get('grams_estimate') or 0))
    """成品售價 = grams_estimate × 內部每克價，四捨五入到整數 HK$。"""
    return int(float(grams) * _unit_rate(ps) + 0.5)


def pricing_customer_line(ps):
    """顧客視角一句計價說明（單一真相源 = print-service.json → pricing_customer.line）。"""
    return ((ps.get('pricing_customer') or {}).get('line')
            or '價錢按成品計：已包材料、包裝，同該款模型嘅商用授權。')


def pricing_color_line(ps):
    """顏色規則一行（單一真相源 = per_gram.color_rule.display_line）。"""
    cr = (ps.get('per_gram') or {}).get('color_rule') or {}
    return cr.get('display_line') or ''


def print_order_form_url(ps=None):
    """代打印落單表 URL（單一真相源 = print-service.json → upload.form.url）。
    仍然係 HER_EDIT 佔位符 → None（頁面照現樣顯示灰色，唔會作連結）。"""
    if ps is None:
        ps = load_print_service()
    u = ((ps.get('upload') or {}).get('form') or {}).get('url', '')
    return None if _is_placeholder(u) else u


def order_cta(ps=None, cls='btn-cta', form_label='📝 填表落單（代打印）'):
    """全站統一落單 CTA：只有一個入口 —— Google Form。
    （2026-12-25 Herry 指示：IG DM 問價 CTA 全站移除，唔准作為落單／問價入口。）"""
    if ps is None:
        ps = load_print_service()
    url = print_order_form_url(ps)
    if url:
        return ('<a class="' + cls + '" href="' + escape_html(url) + '"' + P_EXT + '>'
                + escape_html(form_label) + '</a>')
    return ('<span class="' + cls + ' off">' + escape_html(form_label)
            + '（連結待設定）</span>')


def _is_placeholder(url):
    """HER_EDIT_ 佔位符未填 → True（唔會攞住個假 URL 出街）"""
    return (not url) or ('HER_EDIT' in url)


def _form_cta(ps, label, pending_label, pending_note, cls='pcta'):
    """落單 CTA：URL 仍然係 HER_EDIT 佔位符就顯示灰色待設定按鈕，唔會俾錯連結上街。"""
    url = ps['upload']['form']['url']
    if _is_placeholder(url):
        return ('<span class="' + cls + ' off">' + escape_html(pending_label) + '</span>'
                + '<div class="pending" style="margin-top:12px;font-size:.83rem;color:#B45309;'
                  'background:#FFFBEB;border:1px solid #FDE68A;border-radius:8px;padding:10px 12px;'
                  'line-height:1.65">' + escape_html(pending_note) + '</div>')
    return ('<a class="' + cls + '" href="' + escape_html(url) + '"' + P_EXT + '>'
            + escape_html(label) + '</a>')


def _payment_placeholder(ps):
    """收款資料區塊：FPS 只公開 ID（唔公開帳號）；PayMe 限時碼只喺報價 email 提供。"""
    pay = ps['payment']
    fps = next((m for m in pay['methods'] if m.get('id') == 'fps'), {})
    pm = next((m for m in pay['methods'] if m.get('id') == 'payme'), {})
    fp = fps.get('public') or {}
    pp = pm.get('public') or {}
    out = ['<div class="pending" style="font-size:.86rem;color:#4B5563;background:#F9FAFB;'
           'border:1px solid #E5E7EB;border-radius:8px;padding:12px 14px;line-height:1.7">']
    if fp.get('fps_id'):
        bits = '輸入 FPS ID <code style="background:#fff;border:1px solid #E5E7EB;border-radius:4px;'
        bits += 'padding:1px 6px">' + escape_html(fp['fps_id']) + '</code>'
        if fp.get('payee_name'):
            bits += '（收款人：' + escape_html(fp['payee_name']) + '）'
        if fp.get('bank'):
            bits += '，銀行：' + escape_html(fp['bank'])
        bits += '，再填金額同你嘅落單名備註。'
        out.append('<p style="margin:0 0 6px"><strong>⚡ FPS（轉數快）</strong>：' + bits + '</p>')
    if pp.get('code_note'):
        out.append('<p style="margin:0 0 6px"><strong>📱 PayMe</strong>：' + escape_html(pp['code_note']) + '</p>')
    if fp.get('note'):
        out.append('<p style="margin:0;color:#6B7280;font-size:.82rem">' + escape_html(fp['note']) + '</p>')
    out.append('</div>')
    return ''.join(out)


def load_print_catalog():
    """可商用模型目錄（資料來源 = board-game/print-catalog.json）"""
    return json.loads((ROOT / 'print-catalog.json').read_text(encoding='utf-8'))


def load_print_images():
    """v4.4: 產品相 manifest（board-game/print-images.json = 已抓好嘅 Printables 官方封面圖，
    每款縮 640px JPEG 存 /print/img/）。冇圖嘅款出統一 placeholder 方塊，唔會亂搵第二來源嘅圖。"""
    p = ROOT / 'print-images.json'
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding='utf-8'))


def _print_img_rel(images, it):
    """呢款有冇產品相；有就返相對 /print/ 嘅 src（要真係存在），冇就 None（placeholder）。"""
    m = images.get(str(it.get('id') or '')) or {}
    rel = m.get('img')
    if rel and (ROOT.parent / 'print' / rel).exists():
        return rel
    return None


def load_print_item_meta():
    """v4.5: 每款中英命名／tag／一句介紹／譯名來源／封面相槽（board-game/print-item-meta.json）。
    規則 4 命名：主要中文、英文細字（官方中文名／常見譯名附來源／暫譯都標明 cn_note）；
    規則 2：tag（遊戲分類）＋一句介紹；規則 1：封面相（BGG 2026-12-25 全線 Cloudflare 擋 → 全部待補，冇抄第二來源）。"""
    p = ROOT / 'print-item-meta.json'
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding='utf-8')).get('items') or {}


def _shop_card(ps, cat, images, metas, it):
    """v4.5: 網店格式產品卡（2026-12-25 Herry 逐字修訂版 8 條規則）——
    相 → 遊戲名（中主英細）→ tag（遊戲分類）→ 一句介紹 → badge（簡短）→ 售價明碼 → 購買掣。
    買前資訊（相容尺寸／唔包遊戲本身／未實測／授權全文）移入詳情頁 item/<id>.html（規則 6）；
    卡上購買掣＋卡名連去詳情頁，詳情頁先有落單掣直接開 Form（兩層都有掣，方便直接落單）。"""
    verified = (it.get('status') == 'verified')
    m_ = metas.get(str(it.get('id') or '')) or {}
    name = escape_html(str(m_.get('name_cn') or it.get('name') or '（未上架模型）'))
    name_en = escape_html(str(it.get('name') or ''))
    tag = escape_html(str(m_.get('tag') or ''))
    detail_href = 'item/' + str(it.get('id')) + '.html'

    # ① 相（產品相為主；封面相待補 —— BGG 全線擋，唔好亂抄第二來源。相連去詳情頁）
    img_src = _print_img_rel(images, it)
    if verified and img_src:
        im_ = images.get(str(it.get('id') or '')) or {}
        who = im_.get('username') or str(it.get('author') or '?')
        credit = '圖：Printables @' + who
        ph = ('<a class="ph" href="' + detail_href + '">'
              '<img src="' + img_src + '" loading="lazy" alt="' + name + ' 產品相">'
              '<span class="credit">' + escape_html(credit) + '</span></a>')
    else:
        ph = ('<a class="ph" href="' + detail_href + '"><div class="noimg"><span class="ic">📦</span>'
              '<span>' + ('相片整理中' if verified else '資料核實中') + '</span></div></a>')

    # ② 遊戲名（中主英細，規則 4）→ ③ tag 遊戲分類（規則 2）→ ④ 一句介紹（規則 2）
    bd = ('<h4><a href="' + detail_href + '">' + name + '</a>'
          '<span class="en">' + name_en + '</span></h4>')
    if tag:
        bd += '<span class="tag-chip">' + tag + '</span>'
    intro = m_.get('intro')
    if intro:
        bd += '<p class="note">' + escape_html(str(intro)) + '</p>'

    # ⑤ badges（規則 3：狀態一眼見到，全部簡短；詳細授權文字移入詳情頁）
    b = []
    if it.get('first_batch'):
        b.append('<span class="b fire">🔥 首批</span>')
    if verified:
        b.append('<span class="b ok">可商用</span>')
        lic_short = {'CC-BY-SA': 'CC BY/SA', 'CC0': 'CC0', 'Royalty-Free': '按單購買'}.get(
            str(it.get('license_kind') or ''), '')
        if lic_short:
            b.append('<span class="b ok">' + escape_html(lic_short) + '</span>')
        if isinstance(it.get('downloads'), int):
            b.append('<span class="b dl">⬇ ' + format(it['downloads'], ',') + '</span>')
        if it.get('grams_flag'):
            b.append('<span class="b warn">未實測</span>')
        if it.get('can_modify') is False:
            b.append('<span class="b warn">不可改</span>')
    else:
        b.append('<span class="b warn">核實中</span>')
        b.append('<span class="b warn">不可商用</span>')
    bd += '<div class="badges">' + ''.join(b) + '</div>'

    # ⑥ 售價（規則 2：明碼擺卡上；規則 7：卡上只出總價＋「估算」細字）
    if verified and it.get('grams_estimate'):
        price_html = ('<div class="price"><span class="n">≈ HK$' + str(item_price(ps, it))
                      + '</span><span class="h">按成品計・估算</span></div>')
    elif verified:
        price_html = '<div class="price"><span class="h">切片後報價</span></div>'
    else:
        price_html = '<div class="price"><span class="h">核實後報價</span></div>'
    # ⑦ 購買掣（連詳情頁 —— 詳情頁先有落單掣直接開 Form）
    btn_label = '詳情・落單 →' if verified else '睇詳情 →'
    obtn = ('<a class="obtn" href="' + detail_href + '">' + btn_label + '</a>')
    bd += '<div class="price-row">' + price_html + obtn + '</div>'
    return '<div class="shop-card">' + ph + '<div class="bd">' + bd + '</div></div>'


def _item_buy_info_html(it):
    """詳情頁「買前資訊」一節（規則 6：相容尺寸＋唔包遊戲本身聲明＋未實測標明，唔准收埋）。"""
    lis = []
    if it.get('box_size_mm'):
        s = '📏 <strong>相容正版盒尺寸</strong>：' + escape_html(str(it['box_size_mm']))
        if it.get('box_class'):
            s += '（' + escape_html(str(it['box_class'])) + '）'
        if it.get('box_size_source'):
            first_url = str(it['box_size_source']).split('；')[0].strip()
            s += ' <a href="' + escape_html(first_url) + '"' + P_EXT + '>來源</a>'
        lis.append('<li>' + s + '</li>')
    elif it.get('box_size_short'):
        lis.append('<li>📏 <strong>相容正版盒尺寸</strong>：' + escape_html(str(it['box_size_short']))
                   + '（未逐項核實 —— 印之前我哋會同你隻盒核對）</li>')
    elif it.get('size_mm'):
        lis.append('<li>📏 <strong>成品尺寸</strong>：' + escape_html(str(it['size_mm']))
                   + '（未逐項核實）</li>')
    else:
        lis.append('<li>📏 <strong>相容尺寸</strong>：<em>未核實</em> —— 印之前我哋會同你隻盒核對，'
                   '唔會亂寫數。落單時講明你隻盒嘅牌型／尺寸就得。</li>')
    lis.append('<li>📦 <strong>唔包遊戲本身</strong>：呢個係收納／配件打印成品，'
               '遊戲盒、卡、token 同所有原廠配件都唔包。</li>')
    if it.get('grams_estimate'):
        g = '🧱 <strong>重量</strong>：估算 ' + str(int(it['grams_estimate'])) + ' g（<strong>未實測</strong>'
        if it.get('grams_range'):
            g += '，推算範圍 ' + escape_html(str(it['grams_range'])) + ' g'
        g += '）—— 印之前會先切片稱重再報實價'
        if it.get('grams_note'):
            g += '；' + escape_html(str(it['grams_note']))
        lis.append('<li>' + g + '</li>')
    else:
        lis.append('<li>🧱 <strong>重量</strong>：未有估算 —— 會喺報價前切片稱重（未實測）。</li>')
    if it.get('can_modify') is False:
        m_ = '✋ <strong>改編限制</strong>：' + escape_html(
            str(it.get('modification_note') or '呢個授權禁止改編，唔可以為客人改尺寸；只能原樣印。'))
        lis.append('<li>' + m_ + '</li>')
    return '<ul>' + ''.join(lis) + '</ul>'


def _item_license_html(it, labels):
    """詳情頁「授權」一節（規則 6：授權全文字移入內頁，逐款誠實標示）。"""
    out = []
    if it.get('license_type'):
        out.append('<p class="lic-line"><strong>授權</strong>：' + escape_html(str(it['license_type'])) + '</p>')
    if it.get('api_license') and it.get('api_license') != it.get('license_type'):
        out.append('<p class="lic-line"><strong>平台原始標示</strong>：' + escape_html(str(it['api_license'])) + '</p>')
    kind = it.get('license_kind')
    if kind and (labels.get(kind) or {}).get('note'):
        out.append('<p class="lic-line"><strong>呢類授權點睇</strong>（' + escape_html(kind) + '）：'
                   + escape_html(str((labels.get(kind) or {}).get('note') or '')) + '</p>')
    if it.get('licence_note'):
        out.append('<p class="lic-line"><strong>合規做法</strong>：' + escape_html(str(it['licence_note'])) + '</p>')
    if it.get('attribution_line'):
        out.append('<p class="lic-line"><strong>署名行（印喺商品說明）</strong>：<code>'
                   + escape_html(str(it['attribution_line'])) + '</code></p>')
    if it.get('license_cost_note'):
        out.append('<p class="lic-line"><strong>授權費</strong>：包喺報價（'
                   + escape_html(str(it['license_cost_note'])) + '）。</p>')
    if it.get('can_modify') is not None:
        out.append('<p class="lic-line"><strong>改作</strong>：'
                   + ('可以改作（改咗要照同一類授權發佈）。' if it.get('can_modify')
                      else '唔可以改作 —— 只可以原樣印。') + '</p>')
    return ''.join(out)


def render_print_item_page(ps, cat, images, metas, it):
    """v4.5: /print/item/<id>.html 每款詳情頁（規則 6：買前資訊要齊，放內頁唔准收埋）——
    相集（產品相＋封面相如果有）→ 中英命名＋譯名來源 → tag/badge → 售價 → 買前資訊
    （相容尺寸・唔包遊戲本身・未實測）→ 授權全文字 → 設計者出處 → 落單掣（Form 預填 entry.205110882）。"""
    labels = cat.get('license_kind_labels') or {}
    form_cfg = (ps.get('upload') or {}).get('form') or {}
    furl = print_order_form_url(ps)
    prefill_key = form_cfg.get('prefill_entry') or ''
    verified = (it.get('status') == 'verified')
    iid = str(it.get('id'))
    m_ = metas.get(iid) or {}
    game = m_.get('game') or {}
    name_cn = str(m_.get('name_cn') or it.get('name') or iid)
    name_en = str(it.get('name') or '')
    tag = str(m_.get('tag') or '')
    cn_note = str(m_.get('cn_note') or '')
    intro = str(m_.get('intro') or it.get('design_note') or '')
    canonical = 'https://unitaryhk.com/print/item/' + iid + '.html'
    price_txt = str(item_price(ps, it)) if (verified and it.get('grams_estimate')) else ''

    # 相集（規則 1：產品相為主；封面相槽 —— BGG 被擋待補，冇抄第二來源）
    img_rel = _print_img_rel(images, it)
    im_ = images.get(iid) or {}
    gal = []
    if verified and img_rel:
        gal.append('<figure class="gal-main"><img src="../' + img_rel + '" alt="'
                   + escape_html(name_cn) + ' 產品相">'
                   '<figcaption>產品相：Printables @' + escape_html(str(im_.get('username') or it.get('author') or '?'))
                   + ' · <a href="' + escape_html(str(it.get('source_url') or '')) + '"' + P_EXT + '>模型原頁</a></figcaption></figure>')
    cover_rel = m_.get('cover')
    if cover_rel and (ROOT.parent / 'print' / cover_rel).exists():
        gal.append('<figure class="gal-cover"><img src="../' + escape_html(str(cover_rel)) + '" alt="'
                   + escape_html(name_cn) + ' 遊戲封面相">'
                   '<figcaption>遊戲封面相：BoardGameGeek（封面版權屬出版社，零售頁面按行業慣例標示出處）</figcaption></figure>')
    if not gal:
        gal.append('<div class="noimg"><span class="ic">📦</span><span>相片整理中</span></div>')
    gallery = '<div class="item-gal">' + ''.join(gal) + '</div>'

    # 命名（規則 4：中主英細；譯名來源／暫譯標明）＋ tag
    title_html = ('<div class="item-title"><span class="tag-chip">' + escape_html(tag) + '</span>\n'
                  '<h1>' + escape_html(name_cn) + '</h1>\n'
                  '<div class="en">' + escape_html(name_en) + '</div>\n'
                  + ('<p class="cn-note">譯名：' + escape_html(cn_note) + '</p>' if cn_note else '')
                  + ('<p class="cn-note">相容遊戲：' + escape_html(str(game.get('cn') or ''))
                     + '（' + escape_html(str(game.get('en') or '')) + '）</p>' if game else '')
                  + '</div>')

    # badge（同一組簡短 badge）
    b = []
    if it.get('first_batch'):
        b.append('<span class="b fire">🔥 首批</span>')
    if verified:
        b.append('<span class="b ok">可商用</span>')
        lic_short = {'CC-BY-SA': 'CC BY/SA', 'CC0': 'CC0', 'Royalty-Free': '按單購買'}.get(
            str(it.get('license_kind') or ''), '')
        if lic_short:
            b.append('<span class="b ok">' + escape_html(lic_short) + '</span>')
        if isinstance(it.get('downloads'), int):
            b.append('<span class="b dl">⬇ ' + format(it['downloads'], ',') + ' 下載</span>')
        if it.get('grams_flag'):
            b.append('<span class="b warn">未實測</span>')
        if it.get('can_modify') is False:
            b.append('<span class="b warn">不可改</span>')
    else:
        b.append('<span class="b warn">核實中</span>')
        b.append('<span class="b warn">不可商用</span>')
    badges_html = '<div class="badges">' + ''.join(b) + '</div>'

    # 售價＋落單掣（規則 8：詳情頁有直接開 Form 嘅落單掣；預填 entry.205110882）
    if verified and it.get('grams_estimate'):
        price_html = ('<div class="price"><span class="n">≈ HK$' + price_txt + '</span>'
                      '<span class="h">按成品計・估算（切片核實後報實價）</span></div>')
        if it.get('price_note'):
            price_html += '<p class="cn-note" style="margin:6px 0 0">' + escape_html(str(it['price_note'])) + '</p>'
    elif verified:
        price_html = '<div class="price"><span class="h">切片後報價</span></div>'
    else:
        price_html = ('<div class="price"><span class="h">授權核實中 —— 核實前唔接單，未有售價</span></div>')
    order_btn = ''
    if furl and verified:
        q = urllib.parse.quote_plus(name_cn + '（' + name_en + '）')
        href = (furl + '?' + prefill_key + '=' + q) if prefill_key else furl
        order_btn = ('<a class="obtn" href="' + escape_html(href) + '"' + P_EXT + '>'
                     '📝 落單印呢款（Google Form）</a>')
    buyrow = '<div class="item-buyrow">' + price_html + order_btn + '</div>'

    # 買前資訊＋授權＋出處（規則 6：全部內頁直出）
    buy_sec = ('<div class="item-sec"><h3>📋 買前資訊</h3>' + _item_buy_info_html(it) + '</div>')
    lic_sec = ('<div class="item-sec"><h3>🔑 授權（全文字）</h3>' + _item_license_html(it, labels) + '</div>')
    src_bits = []
    if it.get('author'):
        src_bits.append('<p class="lic-line"><strong>設計者</strong>：' + escape_html(str(it['author'])) + '</p>')
    if it.get('source_url'):
        src_bits.append('<p class="lic-line"><strong>出處</strong>：<a href="'
                        + escape_html(str(it['source_url'])) + '"' + P_EXT + '>'
                        + escape_html(str(it.get('source_platform') or '原平台')) + ' 模型頁</a></p>')
    if it.get('downloads_note'):
        src_bits.append('<p class="lic-line"><strong>需求訊號</strong>：' + escape_html(str(it['downloads_note'])) + '</p>')
    if not verified:
        src_bits.append('<p class="lic-line">⚠️ <strong>狀態</strong>：授權資料核實中（現有標示係 NC 非商用授權）'
                        '—— 核實前唔接單。</p>')
    src_sec = ('<div class="item-sec"><h3>👤 設計者同出處</h3>' + ''.join(src_bits) + '</div>') if src_bits else ''
    fb_note = ''
    if it.get('first_batch_note'):
        fb_note = ('<div class="item-sec"><h3>🔥 點解首批？</h3><p>'
                   + escape_html(str(it['first_batch_note'])) + '</p></div>')

    # JSON-LD Product（詳情頁先有價格結構化資料）
    ld_dict = {
        '@context': 'https://schema.org',
        '@type': 'Product',
        'name': name_cn + '（' + name_en + '）',
        'url': canonical,
        'sku': iid,
        'brand': {'@type': 'Brand', 'name': 'UNITARY'},
        'description': (intro + ' UNITARY 3D 打印代印，香港製作。') if intro else 'UNITARY 3D 打印代印收納配件。',
    }
    if img_rel:
        ld_dict['image'] = ['https://unitaryhk.com/print/' + img_rel]
    if verified and it.get('grams_estimate'):
        ld_dict['offers'] = {
            '@type': 'Offer', 'price': price_txt, 'priceCurrency': 'HKD',
            'availability': 'https://schema.org/InStock', 'url': canonical,
            'priceValidUntil': '2027-12-31',
        }
    ld = json.dumps(ld_dict, ensure_ascii=False, indent=2)

    body = ('<div class="p-wrap">\n'
            '<p class="crumb"><a href="../">← 返代打印目錄</a></p>\n'
            + gallery + '\n' + title_html + '\n' + badges_html + '\n' + buyrow + '\n'
            + buy_sec + '\n' + lic_sec + '\n' + src_sec + '\n' + fb_note + '\n'
            '<div class="band"><h3>呢款啱你？即刻落單</h3>\n'
            '<p>價錢按成品計（視乎用料重量），1–2 個工作天內回覆報價；'
            '落單前我哋會同你核對隻盒尺寸。</p>\n'
            '<div class="row">'
            + (order_btn if order_btn else
               '<span class="pending" style="font-size:.86rem;color:#B45309;background:#FFFBEB;'
               'border:1px solid #FDE68A;border-radius:8px;padding:10px 14px">⚠️ 授權核實中 —— 核實前唔接單</span>')
            + '<a class="pbtn" href="../">← 睇其他款</a></div></div>\n'
            '</div>')
    desc = (name_cn + '（' + name_en + '）3D 打印代印。' + intro
            + (' ≈HK$' + price_txt if price_txt else '')
            + '。按成品計估算，唔包遊戲本身；相容尺寸同授權詳情見內文。')
    return _p_head(name_cn + '｜' + name_en + ' — UNITARY 3D 打印代印', desc[:300], canonical,
                   depth=2, jsonld=ld) + body + _p_foot(2)


def render_featured_batch(ps):
    """v4.4: 🔥 首批款 featured 區 —— 網店格式：FS Featured products／TowerRex Bestseller
    前置（主打款放最前，唔再收喺目錄入面做表）。三重證據揀款說明照搬。"""
    cat = load_print_catalog()
    images = load_print_images()
    metas = load_print_item_meta()
    fb = [it for it in (cat.get('items') or [])
          if it.get('first_batch') and it.get('status') == 'verified']
    if not fb:
        return ''
    cards = ''.join(_shop_card(ps, cat, images, metas, it)
                    for it in fb)
    return ('<h2 class="p-h2" id="featured">🔥 首批 ' + str(len(fb)) + ' 款 —— 最需要收納嘅遊戲</h2>\n'
            '<p class="feat-intro">按「邊個遊戲最需要收納」用三重證據揀出：'
            'Printables 下載數（需求）＋ Reddit/BGG 痛點原文（痛點）＋ 可商用授權。'
            '收納效果未實測 —— 尺寸按官方盒標示，印之前我哋會同你隻盒核對。</p>\n'
            '<div class="shop-grid feat">' + cards + '</div>\n\n')


def render_pricing_block(ps):
    """成品價模式：唔 show 每克價、唔 show 重量例子表 —— 一句顧客視角說明＋顏色規則＋尺寸聲明＋服務範圍。
    ⚠️ per_gram（每克價、minimum_spend 等）係內部計價規則，一律唔 render。"""
    size_html = ''
    if ps.get('size_disclaimer'):
        size_html = ('<div class="pg-note">📐 <strong>尺寸說明</strong> —— '
                     + md_inline(ps['size_disclaimer']) + '</div>')
    # 顏色定價規則（單一真相源 = per_gram.color_rule）—— 黑／白 = 標準價，其他色加價 %
    color_html = ''
    cr = (ps.get('per_gram') or {}).get('color_rule') or {}
    if cr.get('standard_colors') and cr.get('other_color_surcharge_pct'):
        std = '／'.join(cr['standard_colors'])
        _cr_line = (cr.get('display_line')
                    or ('⬛⬜ ' + std + ' = 標準價；其他色 +'
                        + str(cr['other_color_surcharge_pct']) + '%'))
        color_html = ('<p class="pg-color-rule" style="font-size:.9rem;font-weight:600;'
                      'color:#111827;background:#F3F4F6;border-radius:8px;'
                      'padding:8px 14px;margin:10px 0 0;line-height:1.6">'
                      + escape_html(_cr_line) + '</p>\n')
    scope_html = ''
    scope_items = ''.join('<li>' + md_inline(x) + '</li>' for x in (ps.get('service_scope') or []))
    if scope_items:
        scope_html = ('<div class="pg-scope"><h4>🧭 服務範圍</h4><ul>'
                      + scope_items + '</ul></div>')
    return ('<h2 class="p-h2" id="pricing">💰 價目（按成品計）</h2>\n'
            '<div class="pg-box">\n'
            '<p style="font-size:.98rem;font-weight:600;color:#111827;line-height:1.8;margin:0">'
            + escape_html(pricing_customer_line(ps)) + '</p>\n'
            + color_html +
            '<p style="font-size:.85rem;color:#6B7280;line-height:1.7;margin:10px 0 0">'
            '落單後我哋切片核實用料重量先報實價；加購項目（加快、打磨上色、多件折扣等）另外計。</p>\n'
            '</div>\n\n'
            + size_html + '\n'
            + scope_html + '\n')


def render_print_catalog_block(ps):
    """v4.3: 📦 可印模型目錄 —— 分兩段：
      🧩 我哋自己設計（kind=original，暫時未有）
      📦 第三方設計（有授權，可代印）（kind=licensed，每款一定顯示設計者／出處連結）
    每款必須有 author / source_url / license_type 先可以上架；status 唔係 verified 就唔顯示實際資料。"""
    cat = load_print_catalog()
    labels = cat.get('license_kind_labels') or {}
    cat_names = cat.get('category_labels') or {}
    # 2026-12-25: Sheet 後台「UNITARY 商品管理」—— 上架顯示 N（skip_render/hidden）
    # 嘅款全站唔 render（目錄卡／首批表／Top10 表都唔出）；資料由 sync_sheet_catalog.py 寫入。
    items = [it for it in (cat.get('items') or [])
             if not (it.get('skip_render') or it.get('hidden'))]
    originals = [it for it in (cat.get('original_items') or [])
                 if not (it.get('skip_render') or it.get('hidden'))]

    # 2026-12-25: 每款「落單印呢款 →」掣 —— Google Form 預填由 _shop_card 統一處理
    images = load_print_images()
    metas = load_print_item_meta()

    # 第三方款：網店格式分組（2026-12-25 Herry 拍板組序）——
    # 🔥 首批 4 款已喺頂部獨立區塊；之後：
    #   🃏 卡牌托＆通用件（主力）→ 🎲 遊戲專用收納（遊戲名 A-Z）→ 🐉 TRPG／DnD（試驗區）→ 📦 其他
    # 通用／TRPG 組內按 Printables 下載數降序（查唔到嘅排後）—— 下載數係玩家需求嘅公開訊號。
    group_defs = [
        {'title': '🃏 卡牌托＆通用件', 'tag': '唔限邊款遊戲 —— 任何有卡嘅人都用得（主力）',
         'cats': ('卡牌托', 'token'), 'sort': 'downloads'},
        {'title': '🎲 遊戲專用收納', 'tag': '按正版盒設計嘅收納（尺寸按官方盒標示，未實測）',
         'cats': ('insert',), 'sort': 'name'},
        {'title': '🐉 TRPG／DnD', 'tag': '骰塔・骰盅・token（試驗中 —— 下載多但 DIY maker 客多，我哋想睇下代印需求）',
         'cats': ('trpg', 'dice'), 'sort': 'downloads'},
        {'title': '📦 其他', 'tag': 'Cults3D 補充款（授權需按落單購買）',
         'cats': ('cults3d',), 'sort': 'downloads'},
    ]
    group_html = ''
    for gd in group_defs:
        g = [it for it in items if it.get('category') in gd['cats']]
        if not g:
            continue
        # 2026-12-25: Sheet 後台 sort_order（細前排前）優先；冇填就照原本排序
        def _sheet_first(x_):
            _v = x_.get('sort_order')
            try:
                return (0, float(_v))
            except (TypeError, ValueError):
                return (1, 0)
        if gd['sort'] == 'name':
            g.sort(key=lambda x: _sheet_first(x) + (str(x.get('name') or '').lower(),))
        else:
            g.sort(key=lambda x: _sheet_first(x) + ((0, -x['downloads']) if isinstance(x.get('downloads'), int)
                   else (1, 0),))
        group_html += ('<h3 class="cat-h3">' + escape_html(gd['title']) + '（' + str(len(g)) + ' 款）</h3>'
                       '<p class="cat-intro" style="font-weight:600">' + escape_html(gd['tag']) + '</p>'
                       '<div class="shop-grid">' + ''.join(_shop_card(ps, cat, images, metas, it) for it in g) + '</div>')

    # 🔥 下載數排行（top 10，全域降序；資料來自 print-catalog.json _downloads_ranking）
    dl_checked = ((cat.get('_downloads_ranking') or {}).get('checked')
                  or cat.get('_verified_on') or '2026-12-25')
    ranked = sorted((it for it in items if isinstance(it.get('downloads'), int)),
                    key=lambda x: -x['downloads'])[:10]
    rank_rows = ''
    for n, it in enumerate(ranked, 1):
        g_ = it.get('grams_estimate')
        rank_rows += ('<tr><td class="num">' + str(n) + '</td>'
                      '<td>' + escape_html(str(it.get('name') or '')) + '</td>'
                      '<td class="num">⬇ ' + format(it['downloads'], ',') + '</td>'
                      '<td class="num">' + (str(g_) + ' g' if g_ else '—') + '</td>'
                      '<td class="num">' + (('≈ HK$' + str(item_price(ps, it)))
                                            if g_ else '—') + '</td></tr>')
    rank_html = ''
    if rank_rows:
        rank_html = ('<div class="pg-ex"><h4>🔥 下載數 Top 10（玩家需求訊號，按下載數排名）</h4>'
                     '<table class="pg-table"><thead><tr><th>#</th><th>模型</th>'
                     '<th>下載數</th><th>估算重量</th><th>售價（估算）</th></tr></thead>'
                     '<tbody>' + rank_rows + '</tbody></table></div>')

    # 🔥 首批款已升上頁面頂部做 featured 區（render_featured_batch，網店格式）——呢度淨返通用目錄

    body = ''
    if originals:
        body += ('<h3 class="cat-h3">🧩 我哋自己設計</h3>'
                 '<div class="shop-grid">' + ''.join(_shop_card(ps, cat, images, metas, it) for it in originals) + '</div>')
    else:
        body += ('<h3 class="cat-h3">🧩 我哋自己設計</h3>'
                 '<div class="cat-note">⚠️ <strong>暫時未有</strong> —— '
                 '我哋自己嘅原創設計仲未有可代印嘅模型上架（原創款零授權包袱，日後可以授權出去收版稅）。</div>')

    body += '<h3 class="cat-h3">📦 第三方設計（有授權，可代印）</h3>'
    body += group_html

    kinds = ''
    for kind in ('CC-BY-SA', 'CC0', 'Royalty-Free'):
        lab = labels.get(kind) or {}
        if not lab:
            continue
        kinds += ('<li><strong>' + escape_html(kind) + '</strong> —— '
                  + escape_html(lab.get('label') or '') + '：'
                  + escape_html(lab.get('note') or '') + '</li>')

    dl_note = ('卡牌托／通用件同 TRPG／DnD 組內按 Printables 下載數排序，遊戲專用收納按遊戲名 A-Z 排'
               '（下載數查核日期 ' + escape_html(dl_checked) + '）—— 下載數係玩家需求嘅公開訊號。')
    return ('<h2 class="p-h2">📦 可印模型目錄</h2>\n'
            '<div class="cat-box">\n'
            '<p class="cat-intro">' + md_inline(cat.get('intro') or '') + '</p>\n'
            '<p class="cat-intro" style="font-weight:600">' + dl_note + '</p>\n'
            + rank_html + body +
            (('<div class="pg-list" style="margin:12px 0 12px"><h4>授權類別點睇</h4><ul>'
              + kinds + '</ul></div>') if kinds else '') +
            '<p class="cat-scope">' + md_inline(cat.get('scope_note') or '') + '</p>\n'
            '</div>\n\n')


def render_print_page(ps):
    """v4.0: /print/ —— 代打印服務首頁"""
    seo = ps['seo']
    svc = ps['service']

    # 價目表（價錢來自 print-service.json）
    tiers = ''
    for t in ps['service_tiers']:
        price = escape_html(t['price_label'])
        tiers += ('<div class="tier">'
                  + '<div class="ic">' + t['icon'] + '</div>'
                  + '<h3>' + escape_html(t['name']) + '</h3>'
                  + '<div class="spec">' + escape_html(t['spec']) + '</div>'
                  + '<div class="price">' + price + '</div>'
                  + '<div class="desc">' + escape_html(t['note']) + '</div></div>')

    addons = ''.join(
        '<div class="addon"><h4>' + a['icon'] + ' ' + escape_html(a['name']) + '</h4>'
        + '<div class="price">' + escape_html(a['price_label']) + '</div>'
        + '<p>' + escape_html(a['note']) + '</p></div>' for a in ps['addons'])

    swatch = {'petg': '#111827', 'pla': '#FFFFFF'}
    mats = ''
    for m in ps['materials']:
        dry = ''
        if m.get('dry'):
            dry = '<div class="dry">🌡️ ' + escape_html(m['dry']) + '</div>'
        mats += ('<div class="mat"><h3><span class="swatch" style="background:'
                 + swatch.get(m['id'], '#fff') + '"></span>' + escape_html(m['name']) + '</h3>'
                 + '<div class="role">' + escape_html(m['role']) + '</div>'
                 + '<p>' + escape_html(m['use']) + '</p>' + dry
                 + '<div class="warn">' + escape_html(m['caveat']) + '</div></div>')

    steps = ''.join(
        '<div class="step"><div class="n">' + s['n'] + '</div><div><h4>'
        + escape_html(s['title']) + '</h4><p>' + escape_html(s['desc']) + '</p></div></div>'
        for s in ps['order_flow'])
    license_note = ''
    if ps.get('license_flow_note'):
        license_note = ('<div class="pg-note">🔑 <strong>授權</strong> —— '
                        + md_inline(ps['license_flow_note']) + '</div>')
    steps += license_note

    methods = ''.join(
        '<div class="pay-method"><h4>' + m['icon'] + ' ' + escape_html(m['name']) + '</h4>'
        + '<p>' + escape_html(m['desc']) + '</p></div>' for m in ps['payment']['methods'])

    discls = ''.join(
        '<div class="discl"><h3>' + d['icon'] + ' ' + escape_html(d['title']) + '</h3>'
        + '<p>' + escape_html(d['body']) + '</p></div>' for d in ps['disclaimers'])

    faq = ''.join(
        '<div class="faq"><h4>' + escape_html(f['q']) + '</h4><p>' + f['a'] + '</p></div>'
        for f in ps['faq'])

    pos = ''.join('<li>' + escape_html(x) + '</li>' for x in svc['positioning'])

    # JSON-LD：Service + Offer —— 成品價模式：每款一個總價（price + priceCurrency），
    # 唔再用 UnitPriceSpecification（GRM）。售價 = grams_estimate × 內部每克價（唔公開拆解）。
    cur = seo['currency']
    offers = []
    for it in (load_print_catalog().get('items') or []):
        if it.get('status') != 'verified' or not it.get('grams_estimate'):
            continue
        offers.append({
            '@type': 'Offer',
            'name': str(it.get('name') or '') + ' 代打印（成品售價，估算）',
            'price': str(item_price(ps, it)),
            'priceCurrency': cur,
            'availability': 'https://schema.org/InStock',
            'url': seo['print_canonical'],
        })
    ld = json.dumps({
        '@context': 'https://schema.org',
        '@type': 'Service',
        'name': svc['name'],
        'description': seo['print_desc'],
        'url': seo['print_canonical'],
        'provider': {'@type': 'Organization', 'name': 'UNITARY',
                     'url': 'https://unitaryhk.com/'},
        'areaServed': {'@type': 'Country', 'name': seo['area']},
        'serviceType': '3D 打印代印服務',
        'offers': offers,
    }, ensure_ascii=False, indent=2)

    form = ps['upload']['form']
    # 2026-12-25: 網店格式重排 —— Hero（標題＋起源故事＋CTA）→ 點樣運作 → 價目 → 目錄 → FAQ → 落單
    story_html = ''.join('<p>' + md_inline(p) + '</p>' for p in (svc.get('story') or []))
    body = ('<div class="p-wrap">\n'
            '<div class="p-hero" id="story"><h1>' + escape_html(svc['h1']) + '</h1>\n'
            + story_html + '\n'
            '<div class="row" style="margin-top:18px">'
            '<a class="pbtn" href="#pricing">💰 價目表</a>'
            '<a class="pbtn" href="#how">⚙️ 服務流程</a>'
            + _form_cta(ps, form['label'], form['pending_label'], form['pending_note'])
            + '</div></div>\n\n'
            '<div style="background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:14px 18px;'
            'margin-bottom:24px;font-size:.87rem;color:#4B5563;line-height:1.7">'
            '<ul style="margin:0 0 10px;padding-left:18px">' + pos + '</ul>'
            + svc['scope_note'] + '</div>\n\n'
            + render_featured_batch(ps) +
            '<h2 class="p-h2" id="how">⚙️ 點樣運作</h2>\n<div class="steps">' + steps + '</div>\n\n'
            + render_pricing_block(ps) +
            '<div class="tier-row">' + tiers + '</div>\n'
            '<p style="font-size:.83rem;color:#6B7280;line-height:1.7;margin-top:12px">'
            + md_inline(ps['tier_note']) + '</p>\n\n'
            '<h2 class="p-h2">加購項目</h2>\n<div class="addons">' + addons + '</div>\n\n'
            '<h2 class="p-h2">材質</h2>\n<div class="tier-row">' + mats + '</div>\n'
            '<p style="font-size:.85rem;color:#6B7280;margin-top:12px">'
            + escape_html(ps['materials_note']) + '</p>\n\n'
            + render_print_catalog_block(ps) +
            '<h2 class="p-h2" id="faq">常見問題</h2>\n' + faq + '\n\n'
            '<div class="band" id="order"><h3>準備好就落單</h3>\n'
            '<p>講明想印咩類型同用途，價錢按成品計（視乎用料重量），1–2 個工作天內回覆報價。</p>\n'
            '<div class="row">'
            + _form_cta(ps, form['label'], form['pending_label'], form['pending_note'])
            + '<a class="pbtn" href="upload/">📋 睇落單流程</a></div>\n\n'
            '<h2 class="p-h2" style="margin-top:26px">付款</h2>\n<div class="paybox">\n'
            '<div class="pay-methods">' + methods + '</div>\n'
            '<p style="font-size:.87rem;color:#4B5563;line-height:1.7;margin:0 0 4px">'
            + escape_html(ps['payment']['note']) + '</p>\n'
            + _payment_placeholder(ps) + '</div>\n\n'
            '<h2 class="p-h2">聲明</h2>\n' + discls + '\n</div>\n'
            '</div>')
    return _p_head(seo['print_title'], seo['print_desc'], seo['print_canonical'],
                   depth=1, jsonld=ld) + body + _p_foot(1)


def render_rates_line(ps):
    """成品價一行摘要（落單頁用）—— 唔 show 每克價，講法單一真相源 = print-service.json。"""
    out = pricing_customer_line(ps)
    color_line = pricing_color_line(ps)
    if color_line:
        out += escape_html(color_line)
    out += '唔收起機費、唔收機時費。'
    return out


def render_print_upload_page(ps):
    """v4.0: /print/upload/ —— 落單頁"""
    seo = ps['seo']
    up = ps['upload']
    need = ''.join('<li>' + escape_html(x) + '</li>' for x in up['need'])
    steps = ''.join(
        '<div class="step"><div class="n">' + s['n'] + '</div><div><h4>'
        + escape_html(s['title']) + '</h4><p>' + escape_html(s['desc']) + '</p></div></div>'
        for s in up['steps'])
    methods = ''.join(
        '<div class="pay-method"><h4>' + m['icon'] + ' ' + escape_html(m['name']) + '</h4>'
        + '<p>' + escape_html(m['desc']) + '</p></div>' for m in ps['payment']['methods'])
    form = up['form']

    ld = json.dumps({
        '@context': 'https://schema.org',
        '@type': 'Service',
        'name': ps['service']['name'] + ' — 落單',
        'description': seo['upload_desc'],
        'url': seo['upload_canonical'],
        'provider': {'@type': 'Organization', 'name': 'UNITARY',
                     'url': 'https://unitaryhk.com/'},
        'areaServed': {'@type': 'Country', 'name': seo['area']},
        'serviceType': '3D 打印代印服務落單',
    }, ensure_ascii=False, indent=2)

    body = ('<div class="p-wrap">\n'
            '<div class="p-hero"><h1>' + escape_html(up['h1']) + '</h1>\n'
            '<p>' + escape_html(up['intro']) + '</p>\n'
            '<p class="quote">「' + escape_html(up['tagline']) + '」</p></div>\n\n'
            '<p style="font-size:.87rem;color:#4B5563;line-height:1.7;margin:0 0 14px">' + render_rates_line(ps) + '</p>\n'
            '<h2 class="p-h2">要準備咩</h2>\n<div class="need"><ul>' + need + '</ul></div>\n\n'
            '<h2 class="p-h2">落單流程</h2>\n<div class="steps">' + steps + '</div>\n\n'
            '<h2 class="p-h2">付款指示</h2>\n<div class="paybox">\n'
            '<div class="pay-methods">' + methods + '</div>\n'
            '<p style="font-size:.87rem;color:#4B5563;line-height:1.7;margin:0 0 4px">'
            + escape_html(up['payment_summary']) + '</p>\n'
            + _payment_placeholder(ps) + '</div>\n\n'
            '<div class="band"><h3>填表落單</h3>\n'
            '<p>講明想印咩類型同用途（唔使上載檔案），價錢按成品計（視乎用料重量），1–2 個工作天內回覆報價。</p>\n'
            '<div class="row">'
            + _form_cta(ps, form['label'], form['pending_label'], form['pending_note'])
            + '<a class="pbtn" href="../">← 睇價目表</a></div></div>\n'
            '</div>')
    return _p_head(seo['upload_title'], seo['upload_desc'], seo['upload_canonical'],
                   depth=2, jsonld=ld) + body + _p_foot(2)


def build_print_service():
    """v4.0: 產生 /print/ 同 /print/upload/；v4.5: 加 /print/item/<id>.html 每款詳情頁"""
    ps = load_print_service()
    pdir = ROOT.parent / 'print'
    (pdir / 'upload').mkdir(parents=True, exist_ok=True)
    ph = render_print_page(ps)
    (pdir / 'index.html').write_text(ph, encoding='utf-8')
    uh = render_print_upload_page(ps)
    (pdir / 'upload' / 'index.html').write_text(uh, encoding='utf-8')
    print(f"  ✓ print/index.html ({len(ph)} chars)")
    print(f"  ✓ print/upload/index.html ({len(uh)} chars)")

    # v4.5: 每款一個詳情頁（規則 6：買前資訊／授權全文／落單掣移入內頁）
    cat = load_print_catalog()
    images = load_print_images()
    metas = load_print_item_meta()
    items = [it for it in (cat.get('items') or [])
             if not (it.get('skip_render') or it.get('hidden'))]
    idir = pdir / 'item'
    idir.mkdir(parents=True, exist_ok=True)
    for it in items:
        ih = render_print_item_page(ps, cat, images, metas, it)
        (idir / (str(it['id']) + '.html')).write_text(ih, encoding='utf-8')
    keep = {str(it['id']) + '.html' for it in items}
    stale_n = 0
    for f in idir.glob('*.html'):
        if f.name not in keep:
            f.unlink()
            stale_n += 1
            print(f"  🗑 item/{f.name} 已移除（無對應款）")
    print(f"  ✓ print/item/ 詳情頁 x {len(items)}（清走 {stale_n} 隻舊檔）")






# ===== v4.3: /blog/ 匯集頁 + 文章底部落單 CTA（資料源 = board-game/blog-posts.json）=====
# 文章本身係手寫 HTML（/post/<slug>.html），generator 只負責：① 生成匯集頁（連結用 ../post/，
# 修正舊版 blog/<slug>.html 死鏈）② 每次 build 重寫文章底部嘅 CTA marker block。
POST_CTA_START = '<!-- UNITARY:POST-CTA:START -->'
POST_CTA_END = '<!-- UNITARY:POST-CTA:END -->'


def load_blog_posts():
    p = ROOT / 'blog-posts.json'
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding='utf-8')).get('posts', [])


def render_post_cta_block(post):
    """單篇文章底部：落單 CTA ＋ 相關遊戲頁內鏈（只連已上架遊戲頁）。"""
    ps = load_print_service()
    cta = order_cta(ps, cls='btn-cta', form_label='📝 填表落單（代打印）')
    _rates_txt = (pricing_customer_line(ps) + escape_html(pricing_color_line(ps))
                  + '按成品計價，視乎用料重量。')
    pub = {g['id']: g for g in load_games()}
    games = []
    for gid in post.get('related_games', []):
        g = pub.get(gid)
        if g:
            games.append('<a href="../board-game/' + g['id'] + '.html">'
                         + escape_html(g['name']) + '</a>')
    rel_html = ' · '.join(games) if games else '<a href="../board-game/">全部桌遊教學</a>'
    return (
        POST_CTA_START + '\n'
        '<div class="post-cta" style="margin:26px 0 6px;padding:16px 18px;'
        'background:#FFF8F3;border:1px solid #FFE0CC;border-radius:10px;text-align:center">\n'
        '  <p style="font-size:.88rem;color:#4B5563;margin:0 0 12px;line-height:1.7">'
        '想用 3D 打印做呢類收納？UNITARY 代打印：你講想要咩，我哋搵有商業授權嘅模型印實體，'
        '價錢按成品計（視乎用料重量，已包材料、包裝同商用授權）。</p>\n'
        '  <div style="display:flex;gap:10px;justify-content:center;flex-wrap:wrap">'
        + cta + '</div>\n'
        '  <p style="font-size:.83rem;color:#6B7280;margin:12px 0 0">'
        '相關桌遊教學：' + rel_html + ' · '
        '<a href="../print/">🖨️ 代打印服務</a> · '
        '<a href="../downloads/">📥 免費資源</a></p>\n'
        '</div>\n' + POST_CTA_END)


def apply_post_cta_block(html, post):
    """有 marker 就重寫 marker 之間嘅內容；冇就喺 blog-footer 前插入。"""
    block = render_post_cta_block(post)
    if POST_CTA_START in html:
        pre, rest = html.split(POST_CTA_START, 1)
        _, post_ = rest.split(POST_CTA_END, 1)
        return pre + block + post_
    if '<div class="blog-footer">' in html:
        return html.replace('<div class="blog-footer">',
                            block + '\n<div class="blog-footer">', 1)
    return html + '\n' + block + '\n'


def build_blog_index():
    """v4.3: 生成 /blog/index.html（舊版係手寫，9 條文章連結全部指去 /blog/<slug>.html 死鏈）。"""
    posts = load_blog_posts()
    if not posts:
        return
    cats = []
    for p in posts:
        if p['category'] not in cats:
            cats.append(p['category'])
    sections = ''
    for c in cats:
        items = ''.join(
            '<li class="post"><a class="ttl" href="../post/' + p['slug'] + '.html">'
            + escape_html(p['title']) + '</a><span class="meta">' + escape_html(p['date'])
            + ' · ' + escape_html(c) + '</span><p class="desc">'
            + escape_html(p['desc']) + '</p></li>'
            for p in posts if p['category'] == c)
        sections += '<h2>' + escape_html(c) + '</h2><ul>' + items + '</ul>'
    body = (
        '<!DOCTYPE html><html lang="zh-HK"><head><meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        '<title>部落格 — UNITARY 桌遊網誌</title>\n'
        '<meta name="description" content="UNITARY 桌遊網誌：3D 打印桌遊收納設計記錄、'
        '實測尺寸、打印設置、開枱指南同桌遊介紹。香港原創桌遊收納設計。">\n'
        '<link rel="stylesheet" href="../blog.css">\n'
        '<style>\n'
        'body{font-family:"PingFang HK","Noto Sans CJK HK",sans-serif;margin:0;background:#faf9f7;color:#1a1a1a}\n'
        '.wrap{max-width:760px;margin:0 auto;padding:32px 20px 60px}\n'
        'h1{font-size:26px;margin:0 0 6px}\n'
        '.sub{color:#666;font-size:14px;margin-bottom:28px}\n'
        'h2{font-size:15px;letter-spacing:.5px;border-left:3px solid #1a1a1a;padding-left:9px;margin:34px 0 14px}\n'
        'ul{list-style:none;padding:0;margin:0}\n'
        'li.post{border-bottom:1px solid #e3e1dd;padding:16px 0}\n'
        'a.ttl{font-size:17px;font-weight:700;text-decoration:none;color:#1a1a1a}\n'
        'a.ttl:hover{text-decoration:underline}\n'
        '.meta{display:block;font-size:12px;color:#9a958e;margin:3px 0 6px}\n'
        '.desc{font-size:14px;color:#555;margin:0;line-height:1.6}\n'
        '.cta{margin-top:36px;padding:16px 18px;background:#fff;border:1px solid #e3e1dd;'
        'border-radius:8px;font-size:14px;line-height:1.9}\n'
        '.cta a{color:#1a1a1a}\n'
        '</style></head><body><div class="wrap">\n'
        '<h1>UNITARY 部落格</h1>\n'
        '<p class="sub">3D 打印桌遊收納嘅設計記錄、實測數據同開枱指南 —— '
        '香港原創，同一個設計師自己整、自己印、自己賣。</p>\n'
        + sections + '\n'
        '<div class="cta">\n'
        '<strong>想印嘢？</strong> 代打印服務：你講想要咩，我哋搵有商業授權嘅模型印實體，'
        '價錢按成品計（視乎用料重量，已包材料、包裝同商用授權）。<br>\n'
        '🎲 <a href="../board-game/">桌遊教學</a> · '
        '🖨️ <a href="../print/">代打印服務同價目表</a> · '
        '📝 <a href="../print/upload/">落單表</a> · '
        '🛒 <a href="../products/">產品頁</a> · '
        '📥 <a href="../downloads/">免費資源</a>\n'
        '</div>\n'
        '<p style="margin-top:26px;font-size:13px;color:#9a958e">'
        '<a href="../sitemap.xml">Sitemap</a> · '
        '<a href="../index.html">首頁</a> · CC BY 4.0</p>\n'
        '</div></body></html>\n')
    blog_dir = ROOT.parent / 'blog'
    blog_dir.mkdir(exist_ok=True)
    (blog_dir / 'index.html').write_text(body, encoding='utf-8')
    print('  ✓ blog/index.html (' + str(len(body)) + ' chars, ' + str(len(posts)) + ' 篇)')


def build_post_ctas():
    """v4.3: 每篇文章底部寫入落單 CTA ＋ 相關遊戲頁內鏈（marker block，可重跑）。"""
    posts = load_blog_posts()
    post_dir = ROOT.parent / 'post'
    n = 0
    for p in posts:
        f = post_dir / (p['slug'] + '.html')
        if not f.exists():
            continue
        html = f.read_text(encoding='utf-8')
        new = apply_post_cta_block(html, p)
        if new != html:
            f.write_text(new, encoding='utf-8')
        n += 1
    print('  ✓ post/: ' + str(n) + ' 篇 CTA 區塊')


def main():

    games = load_games()
    print(f"Loaded {len(games)} published games from games.json")

    # v3.6.0: 下架遊戲 → 移除舊 HTML（GitHub Pages 會跟住消失）
    for g in load_all_games():
        if g.get('published', True):
            continue
        stale = ROOT / f"{g['id']}.html"
        if stale.exists():
            stale.unlink()
            print(f"  🗑  {g['id']}.html 已移除（下架）")

    for g in games:
        gid = g['id']
        content_path = ROOT / 'content' / f'{gid}.md'
        if not content_path.exists():
            print(f"  ⚠️  {gid}.md 唔存在, 跳過")
            continue
        with open(content_path) as f:
            content_md = f.read()
        html = render_game_page(g, content_md)
        out_path = ROOT / f'{gid}.html'
        with open(out_path, 'w') as f:
            f.write(html)
        print(f"  ✓ {gid}.html ({len(html)} chars)")

    index_html = render_index_page()
    with open(ROOT / 'index.html', 'w') as f:
        f.write(index_html)
    print(f"  ✓ index.html ({len(index_html)} chars)")

    # v3.7.0: /products/ 產品層
    prod_dir = ROOT.parent / 'products'
    prod_dir.mkdir(exist_ok=True)
    pidx = render_products_page()
    (prod_dir / 'index.html').write_text(pidx, encoding='utf-8')
    pcus = render_custom_page()
    (prod_dir / 'custom.html').write_text(pcus, encoding='utf-8')
    print(f"  ✓ products/index.html ({len(pidx)} chars)")
    print(f"  ✓ products/custom.html ({len(pcus)} chars)")

    # v3.6.2: /downloads/ 免費資源庫
    dl_html = render_downloads_page()
    dl_dir = ROOT.parent / 'downloads'
    dl_dir.mkdir(exist_ok=True)
    with open(dl_dir / 'index.html', 'w') as f:
        f.write(dl_html)
    n_dl = sum(len(g.get('downloads', [])) for g in games)
    print(f"  ✓ downloads/index.html ({len(dl_html)} chars, {n_dl} 個下載項)")

    # v4.3: /organizer/ 收納庫已刪 —— 24 頁設計構想會稀釋 SEO；收納需求一律經 /print/

    # v4.0: /print/ 代打印服務 + /print/upload/ 落單頁
    build_print_service()

    # v4.3: /blog/ 匯集頁（修死鏈）＋ 文章底部落單 CTA
    build_blog_index()
    build_post_ctas()

    # === 5 個 blog 文章 (sidebar 5 query 嘅 link 目標) ===
    QUICK_QUERY = [
        {
            'id': 'q5', 'icon': '👥', 'title': '5 個人玩咩桌遊',
            'slug': '5-person-games',
            'games': ['camel-up', 'bohnanza', 'catan', 'manila', 'seti'],
            'intro': '5 個人想開枱, 揀咩桌遊好? 5 人場係桌遊最常見嘅人數, 大部分桌遊都支援。要揀到啱嘅, 留意 3 個條件: (1) 5 人場係官方支援嘅人數 (唔係要變體); (2) 遊戲時間 60 分鐘內; (3) 5 人都有事可做 (唔好有玩家坐冷板櫈)。以下 5 個係 5 人場嘅首選, 全部官方支援, 全部有中文版 (除咗 SETI)。',
            'best_for': '新手第一次約 5 個人, 想搵個大家都鍾意嘅',
        },
        {
            'id': 'q30', 'icon': '⏱️', 'title': '30 min 內完一局',
            'slug': '30-min-games',
            'games': ['camel-up', 'dnup'],
            'intro': '30 分鐘想完一局, 即係要派對向、規則淺、回合短。呢類桌遊通常每局 15-30 min, 教 5-10 分鐘, 2-3 局可以連開。適合飯局前後、朋友敘舊、warm-up。',
            'best_for': '飯局 / 朋友聚會 / 想玩多局',
        },
        {
            'id': 'qnew', 'icon': '🆕', 'title': '新手第一次玩',
            'slug': 'newbie-games',
            'games': ['camel-up', 'dnup', 'take-time'],
            'intro': '第一次玩桌遊嘅新手, 最重要係「教 5 分鐘就識, 玩 30 分鐘就投入」。呢 3 個都係規則淺、容錯高、新手唔會被「卡住」嘅選擇。合作向嘅 take-time 更適合怕輸嘅玩家, 競爭向嘅 camel-up 同 dnup 就鍾意贏嘅感覺。',
            'best_for': '新手入門 / 教朋友 / 第一次約會',
        },
        {
            'id': 'qcoop', 'icon': '🤝', 'title': '合作桌遊',
            'slug': 'coop-games',
            'games': ['take-time'],
            'intro': '合作桌遊 (cooperative game) 係玩家一齊打 AI / 機制, 唔係互相打。輸贏都係一齊, 唔會有人被淘汰, 適合唔想競爭嘅玩家、約會、家人。但合作桌遊少, 而家收錄嘅只有 1 個 (掌握時刻)。',
            'best_for': '情侶 / 家庭 / 唔想互打嘅玩家',
        },
        {
            'id': 'qcn', 'icon': '🇭🇰', 'title': '中文版',
            'slug': 'chinese-edition',
            'games': ['bohnanza', 'catan', 'take-time', 'project-l'],
            'intro': '新手最常問「有冇中文版?」呢個就係答案。收錄嘅 9 個桌遊入面, 4 個有繁體中文版 (台灣繁中 / 香港繁中), 1 個有簡體中文, 4 個暫時只有英文版。中文版嘅好處係新手唔使睇英文規則, 香港店亦大路貨。',
            'best_for': '新手 / 唔想睇英文規則 / 送禮',
        },
    ]
    _pub_ids = {g['id'] for g in games}
    # v3.6.0: 少過 2 條可用速查 → 全部唔生成（避免出現孤兒頁）
    _eligible = [q for q in QUICK_QUERY if all(x in _pub_ids for x in q['games'])]
    _skip_queries = len(_eligible) < 2
    for q in QUICK_QUERY:
        if _skip_queries or any(x not in _pub_ids for x in q['games']):
            stale = ROOT / f"{q['slug']}.html"
            if stale.exists():
                stale.unlink()
                print(f"  🗑  {q['slug']}.html 已移除（相關遊戲已下架）")
            continue
        html = render_blog_article(q)
        out_path = ROOT / f'{q["slug"]}.html'
        with open(out_path, 'w') as f:
            f.write(html)
        print(f"  ✓ {q['slug']}.html ({len(html)} chars)")

    print(f"\n=== Done! 全部 server-rendered, 5 fix 全部 apply ===")





if __name__ == '__main__':
    main()
