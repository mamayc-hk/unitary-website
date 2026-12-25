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

    # === v3.5.0: UNITARY 配件模組（緊湊卡片式；2026-10-07 改版）===
    # 刪走 DOSHA／新手桌遊，保留 BGG。想加產品只需改 _shop_cards
    _shop_cards = [
        ('\U0001f9e9', '\u5361\u5361\u980c\u5361\u78da\u4fdd\u8b77\u6846 V9\uff08\u20ac2\uff09',
         '\u793a\u7bc4\u4f5c\u54c1\uff1a\u7dca\u914d\u5408 + PETG\u3001\u5514\u7528\u78c1\u77f3\u3002\u5b8c\u6574\u5c3a\u5bf8\u8868\u540c 9 \u6b21\u8fed\u4ee3\u8a18\u9304',
         '../post/carcassonne-frame.html', '\u7747\u8a2d\u8a08\u8a18\u9304 \u2192', False),
        ('\U0001f5a8\ufe0f', 'UNITARY \u914d\u4ef6\u7e3d\u89bd',
         '\u5168\u90e8\u5df2\u4e0a\u67b6 STL\uff0c\u81ea\u5df1\u5370\u81ea\u5df1\u73a9',
         'https://cults3d.com/zh/y%C3%B2ngh%C3%B9/mamayc/s%C4%81nw%C3%A8i-m%C3%B3-x%C3%ADng',
         'Cults3D \u2192', True),
        ('\U0001f4ac', f'\u60f3\u8981\u300c{escape_html(name)}\u300d\u914d\u4ef6\uff1f',
         'IG DM \u8a71\u6211\u77e5\uff0c\u591a\u4eba\u554f\u5605\u6211\u5c31\u958b\u767c',
         'https://instagram.com/unitary.hk', 'Instagram \u2192', True),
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
    <title>{escape_html(name)} ({escape_html(name_en)}) — {escape_html(tagline)} | UNITARY 開枱指南</title>
    <meta name="description" content="{escape_html(summary)}">
    <meta name="keywords" content="桌遊,教學,桌遊教學,{escape_html(name)},{escape_html(name_en)},board game,{escape_html(",".join(cats))},香港桌遊,新手桌遊,新手">
    <link rel="canonical" href="https://unitaryhk.com/board-game/{gid}.html">
    <meta property="og:title" content="{escape_html(name)} ({escape_html(name_en)}) — {escape_html(tagline)}">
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
    </style>
</head>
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
    sorted_games = sorted(games, key=lambda g: (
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

        cards.append(f'''        <a class="game-card" href="{g['id']}.html" data-players="{data_players}" data-time="{data_time}" data-diff="{data_diff}" data-type="{data_type}" data-cn="{data_cn}">
            <div class="game-card-box">{box_html}</div>
            <div class="game-card-body">
                <h3 class="game-card-name-zh">{escape_html(g['name'])}</h3>
                <p class="game-card-name-en">{escape_html(g['name_en'])}</p>
                <p class="game-card-tagline">{escape_html(g.get('tagline', ''))}</p>
                <div class="game-card-meta">
                    <span>👥 {g['min_players']}-{g['max_players']}人</span>
                    <span>⏱️ {escape_html(g['play_time'])}</span>
                    <span>📚 {escape_html(g['difficulty_label'])}</span>{pending}
                </div>
            </div>
        </a>''')

    demand_btn = (f'<a class="cb-btn alt" href="{DEMAND_FORM_URL}" target="_blank" rel="noopener">📝 填表 →</a>'
                  if DEMAND_FORM_URL else '')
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
    <title>桌遊教學網誌 — {_tp}, {_legend}一站通</title>
    <meta name="description" content="為香港同台灣嘅桌遊新手同愛好者而設嘅教學網誌。{_tp}, {_legend}、常見問題一站通, 用篩選即時搵啱你人數 / 時間 / 類型 / 難度嘅桌遊。">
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
    </style>
</head>
<body>

<div class="nav"><div class="nav-inner">
    <a href="../index.html"><img src="../logo.png" alt="UNITARY"></a>
</div></div>

<div class="layout">
    <div class="main">
        <!-- Hero 段 (對象 + 點幫到佢) -->
        <div class="hero">
            <div class="hero-eyebrow">為香港同台灣桌遊新手同愛好者而設</div>
            <h1>桌遊教學網誌</h1>
            <p>想學桌遊但唔知點設置? 想搵啱你人數同時間嘅桌遊? 想知和局點處理? 呢度每個桌遊都有完整規則、戰術、常見問題, 用篩選即時搵啱你嘅桌遊, 學完即玩。</p>
        </div>

        <!-- Filter system (核心功效, sticky top) -->
{filter_html}

        <!-- Game list (純標題, 唔加 annotation) -->
        <h2 id="game-list">合選你的桌遊</h2>
        <p class="game-list-intro">每個桌遊點圖 click 入完整教學。</p>

        <div class="game-grid" id="game-grid">
{cards_html}
        </div>

        <!-- v3.6.3: 收集需求 CTA -->
        <div class="collect-band">
            <div class="cb-text">
                <strong>🎯 想我整邊隻遊戲？</strong>
                <span>想要某隻遊戲嘅速查表、或者覺得邊個位唔順？話我知 —— <strong>多人問嘅我就優先做</strong>。</span>
            </div>
            <div class="cb-actions">
                <a class="cb-btn" href="{IG_DM}" target="_blank" rel="noopener">📷 IG DM →</a>
                {demand_btn}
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
    <a href="../organizer/">🗂️ 收納庫</a> &nbsp;·&nbsp;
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
/* ── v4.2: Photo Caddy 方案區塊（只限 Sushi Go／UNO 兩頁）── */
.pc-box { background:#fff; border:1px solid #E5E7EB; border-left:4px solid #9CA3AF;
  border-radius:12px; padding:18px 20px; }
.pc-box .pc-intro { font-size:.87rem; color:#4B5563; line-height:1.7; margin:0 0 12px; }
.pc-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin-bottom:12px; }
.pc-field { background:#FAFAFA; border:1px dashed #D1D5DB; border-radius:10px; padding:12px 14px; }
.pc-field .k { font-size:.78rem; color:#9CA3AF; margin-bottom:4px; }
.pc-field .v { font-size:.84rem; color:#B45309; font-weight:600; }
.pc-field .h { font-size:.78rem; color:#9CA3AF; line-height:1.55; margin-top:4px; }
.pc-note { font-size:.83rem; color:#B45309; background:#FFFBEB; border:1px solid #FDE68A;
  border-radius:8px; padding:10px 12px; line-height:1.65; margin:0 0 12px; }
.pc-links { font-size:.85rem; line-height:1.9; }
/* ── v4.1: /print/ 每克計價區塊 + 可商用模型目錄 ── */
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
.cat-item .src { font-size:.8rem; margin-top:6px; }
.cat-item .src a { color:#FF6B35; font-weight:600; text-decoration:none; }
.cat-h3 { margin:18px 0 8px; font-size:.92rem; color:#1F2937; font-weight:700; }
.cat-h3:first-child { margin-top:0; }
.cat-h4 { margin:14px 0 6px; font-size:.86rem; color:#4B5563; font-weight:600; }
.cat-note { font-size:.83rem; color:#B45309; background:#FFFBEB; border:1px solid #FDE68A;
  border-radius:8px; padding:10px 12px; line-height:1.65; margin:0 0 12px; }
.cat-scope { font-size:.85rem; color:#4B5563; line-height:1.7; margin:0; }
"""

P_NAV = ('<div class="nav"><div class="nav-inner">'
         '<a href="../board-game/"><img src="../logo.png" alt="UNITARY"></a>'
         '</div></div>')

# v4.0: footer 加「🖨️ 代打印服務」入口（全部生成頁共用同一份連結清單）
# depth = 由網站根目錄起計嘅層數（/print/ = 1、/print/upload/ = 2）
FOOT_LINKS = [
    ('board-game/', '← 開枱指南'),
    ('organizer/', '🗂️ 收納庫'),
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
            '<p>你交 STL，我用黑色 PETG 或者白色 PLA 印出嚟，組裝測試過先交收。'
            '細件 HK$60、標準件 HK$120、大件 HK$200 —— '
            '<a href="../print/" style="color:#FF6B35;font-weight:600">睇完整價目表同流程 →</a></p></div>\n\n'
            '<h2 class="p-h2">三種買法</h2>\n<div class="tiers">' + tiers + '</div>\n\n'
            '<h2 class="p-h2">產品</h2>\n<div class="items">' + items + '</div>\n\n'
            '<div class="band"><h3>✏️ 想訂製你嘅個人特色棋子？</h3>\n'
            '<p>話我知係邊隻遊戲，我幫你設計 —— 按你嗰盒嘅實際尺寸做，一體成型、零螺絲零膠水，唔使扔原盒。</p>\n'
            '<div class="row"><a href="custom.html">睇訂製流程 →</a>'
            '<a class="alt" href="' + IG_DM + '"' + P_EXT + '>📷 IG DM</a>' + demand + '</div></div>\n\n'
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
                   'UNITARY 桌遊收納系統：STL 檔案、訂製個人特色棋子，同代打印服務（你交 STL、我印實體，細件 HK$60 起）。'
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
            '<p>有齊資料就 DM 我，或者填表。我通常 1–2 日內回覆報價。</p>\n'
            '<div class="row"><a href="' + IG_DM + '"' + P_EXT + '>📷 IG DM</a>' + demand + '</div></div>\n\n'
            '<h2 class="p-h2">常見問題</h2>\n' + faq + '\n</div>')
    return _p_head('訂製桌遊收納盒 — 流程同報價 | UNITARY',
                   'UNITARY 訂製個人特色棋子：按你嘅角色造型客製 3D 打印公仔，一體成型、零螺絲零膠水，香港製造。落單經 Google Form，回覆報價 1–2 個工作天。',
                   'https://unitaryhk.com/products/custom.html') + body + P_FOOT


# ═══════════════════════════════════════════════════════════════
# v4.0: /print/ 代打印服務（單一真相源 = board-game/print-service.json）
# ═══════════════════════════════════════════════════════════════
def load_print_service():
    return json.loads((ROOT / 'print-service.json').read_text(encoding='utf-8'))


def load_photo_caddy():
    return json.loads((ROOT / 'photo-caddy.json').read_text(encoding='utf-8'))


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


def render_pricing_block(ps):
    """v4.1: 💰 點計價（按重量）—— 每克價、包含／唔包含、重量例子、尺寸聲明、服務範圍。
    ⚠️ per_gram.minimum_spend 係內部報價門檻（Herry 決定唔公開），呢度唔 render。"""
    pg = ps.get('per_gram') or {}
    rates = ''
    for key, label, role, icon in (('petg', '黑色 PETG', '結構件（預設）', '⬛'),
                                   ('pla', '白色 PLA', '裝飾件／分隔牌', '⬜')):
        rate = pg.get(key)
        if rate is None:
            continue
        rates += ('<div class="pg-rate">'
                  '<div class="k">' + icon + ' ' + escape_html(label) + '</div>'
                  '<div class="v">HK$' + ('%.1f' % float(rate)) + '<span class="u">/g</span></div>'
                  '<div class="h">' + escape_html(role) + '</div></div>')
    inc = ''.join('<li>' + md_inline(x) + '</li>' for x in (pg.get('includes') or []))
    exc = ''.join('<li>' + md_inline(x) + '</li>' for x in (pg.get('excludes') or []))
    rows = ''
    for e in (pg.get('examples') or []):
        rows += ('<tr><td>' + escape_html(str(e.get('weight', ''))) + '</td>'
                 '<td class="num">' + escape_html(str(e.get('petg', ''))) + '</td>'
                 '<td class="num">' + escape_html(str(e.get('pla', ''))) + '</td></tr>')
    table = ''
    if rows:
        table = ('<div class="pg-ex"><h4>重量例子（按每克價計出嚟，唔係固定分級）</h4>'
                 '<table class="pg-table"><thead><tr><th>打印重量</th><th>黑色 PETG</th>'
                 '<th>白色 PLA</th></tr></thead><tbody>' + rows + '</tbody></table></div>')
    head = ''
    if ps.get('pricing_model'):
        head = ('<p style="font-size:.85rem;color:#6B7280;line-height:1.7;margin:0 0 12px">'
                + md_inline(ps['pricing_model']) + '：報價 = 每克價 × 切片後嘅實際重量，'
                '再加埋加購項目。</p>')
    size_html = ''
    if ps.get('size_disclaimer'):
        size_html = ('<div class="pg-note">📐 <strong>尺寸說明</strong> —— '
                     + md_inline(ps['size_disclaimer']) + '</div>')
    scope_html = ''
    scope_items = ''.join('<li>' + md_inline(x) + '</li>' for x in (ps.get('service_scope') or []))
    if scope_items:
        scope_html = ('<div class="pg-scope"><h4>🧭 服務範圍</h4><ul>'
                      + scope_items + '</ul></div>')
    return ('<h2 class="p-h2">💰 點計價（按重量）</h2>\n'
            + head +
            '<div class="pg-box">\n'
            '<div class="pg-rates">' + rates + '</div>\n'
            '<div class="pg-cols">\n'
            '<div class="pg-list"><h4>✓ 價錢已包括</h4><ul>' + inc + '</ul></div>\n'
            '<div class="pg-list excl"><h4>✗ 未包括（另外計）</h4><ul>' + exc + '</ul></div>\n'
            '</div>\n'
            + table + '</div>\n\n'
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
    pg = ps.get('per_gram') or {}
    items = cat.get('items') or []
    originals = cat.get('original_items') or []

    def rate(key, label):
        v = pg.get(key)
        if v is None:
            return None
        return label + ' ≈ HK$' + ('%.1f' % float(v)) + '/g'

    def cell(it, key, label, cls='v'):
        val = it.get(key)
        if it.get('status') == 'verified' and val:
            return ('<div class="f">' + escape_html(label) + '</div>'
                    '<div class="' + cls + '">' + md_inline(str(val)) + '</div>')
        return ('<div class="f">' + escape_html(label) + '</div>'
                '<div class="v">⚠️ 資料核實中</div>')

    def badge(it):
        kind = it.get('license_kind')
        if it.get('status') != 'verified' or not kind:
            return ''
        lab = labels.get(kind) or {}
        return ('<div class="v ok" style="margin-top:2px">🏷️ '
                + escape_html(lab.get('label') or kind) + '</div>')

    def card(it):
        verified = (it.get('status') == 'verified')
        src = ''
        if verified and it.get('source_url'):
            src = ('<div class="f">設計者／出處</div><div class="v ok">'
                   + escape_html(str(it.get('author') or '未查到')) + ' · '
                   + '<a href="' + escape_html(it['source_url']) + '"' + P_EXT + '>'
                   + escape_html(it.get('source_platform') or '原平台頁面') + '</a></div>')
        grams = ''
        price = ''
        if verified and it.get('grams_estimate'):
            g = int(it['grams_estimate'])
            grams = ('<div class="f">估算重量（未實測）</div><div class="v">'
                     + str(g) + ' g</div>')
            bits = []
            for key, label in (('petg', '黑色 PETG'), ('pla', '白色 PLA')):
                v = pg.get(key)
                if v is not None:
                    bits.append(label + ' ≈ HK$' + ('%.0f' % (float(v) * g)))
            if bits:
                price = ('<div class="f">打印材料費（按每克價計，估算）</div><div class="v ok">'
                         + escape_html(' · '.join(bits)) + '</div>')
        dl = ''
        if verified and isinstance(it.get('downloads'), int):
            dl = ('<div class="f">下載數（玩家需求訊號）</div><div class="v ok">⬇ '
                  + format(it['downloads'], ',') + ' 次下載</div>')
        cost = ''
        if verified and it.get('license_cost_note'):
            cost = ('<div class="f">授權費（包喺報價）</div><div class="v">'
                    + escape_html(it['license_cost_note']) + '</div>')
        attr = ''
        if verified and it.get('attribution_text'):
            attr = ('<div class="f">署名（會印喺商品說明）</div><div class="v">'
                    + escape_html(it['attribution_text']) + '</div>')
        size = ('<div class="f">尺寸</div><div class="v">未核實（唔會亂寫）</div>')
        if verified and it.get('size_mm'):
            size = ('<div class="f">尺寸</div><div class="v ok">'
                    + escape_html(str(it['size_mm'])) + '</div>')
        return ('<div class="cat-item"><h4>' + escape_html(str(it.get('name') or '（未上架模型）')) + '</h4>'
                + badge(it)
                + src
                + dl
                + cell(it, 'license_type', '授權類型', 'v ok')
                + ('' if it.get('can_modify', True) else
                   cell(it, 'modification_note', '改編限制', 'v warn'))
                + size + grams + price
                + cell(it, 'design_note', '用途／設計重點')
                + cost + attr + '</div>')

    # 第三方款：按分類分組（卡牌托 → token → insert → TRPG → 骰塔 → Cults3D），
    # 組內按 Printables 下載數降序（查唔到嘅排後）—— 下載數係玩家需求嘅公開訊號。
    order = cat.get('category_order') or []
    groups = []
    for key in order:
        g = [it for it in items if it.get('category') == key]
        g.sort(key=lambda x: (0, -x['downloads']) if isinstance(x.get('downloads'), int)
               else (1, 0))
        if g:
            groups.append((key, g))
    if not groups and items:
        groups = [(None, sorted(items, key=lambda x: (0, -x['downloads'])
                                if isinstance(x.get('downloads'), int) else (1, 0)))]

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
                      '<td class="num">' + (('≈ HK$' + ('%.0f' % (float(g_) * 1.2)))
                                            if g_ else '—') + '</td></tr>')
    rank_html = ''
    if rank_rows:
        rank_html = ('<div class="pg-ex"><h4>🔥 下載數 Top 10（玩家需求訊號，按下載數排名）</h4>'
                     '<table class="pg-table"><thead><tr><th>#</th><th>模型</th>'
                     '<th>下載數</th><th>估算重量</th><th>材料費（PETG）</th></tr></thead>'
                     '<tbody>' + rank_rows + '</tbody></table></div>')

    body = ''
    if originals:
        body += ('<h3 class="cat-h3">🧩 我哋自己設計</h3>'
                 '<div class="cat-grid">' + ''.join(card(it) for it in originals) + '</div>')
    else:
        body += ('<h3 class="cat-h3">🧩 我哋自己設計</h3>'
                 '<div class="cat-note">⚠️ <strong>暫時未有</strong> —— '
                 '我哋自己嘅原創設計仲未有可代印嘅模型上架（原創款零授權包袱，日後可以授權出去收版稅）。</div>')

    body += '<h3 class="cat-h3">📦 第三方設計（有授權，可代印）</h3>'
    for key, g in groups:
        if key:
            body += ('<h4 class="cat-h4">' + escape_html(cat_names.get(key, key))
                     + '（' + str(len(g)) + ' 款）</h4>')
        body += '<div class="cat-grid">' + ''.join(card(it) for it in g) + '</div>'

    kinds = ''
    for kind in ('CC-BY-SA', 'CC0', 'Royalty-Free'):
        lab = labels.get(kind) or {}
        if not lab:
            continue
        kinds += ('<li><strong>' + escape_html(kind) + '</strong> —— '
                  + escape_html(lab.get('label') or '') + '：'
                  + escape_html(lab.get('note') or '') + '</li>')

    dl_note = ('以下按 Printables 下載數排序（查核日期 ' + escape_html(dl_checked)
               + '）—— 下載數係玩家需求嘅公開訊號。')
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

    # JSON-LD：Service + Offer（每克價 + 重量例子，唔再當 60/120/200 係固定分級）
    pg = ps.get('per_gram') or {}
    cur = pg.get('currency') or seo['currency']
    ex_desc = '；'.join(
        '{w}：{p}（PETG）／{l}（PLA）'.format(w=e.get('weight', ''), p=e.get('petg', ''),
                                              l=e.get('pla', ''))
        for e in (pg.get('examples') or []))
    offers = []
    for key, label, role in (('petg', '黑色 PETG', '結構件'),
                             ('pla', '白色 PLA', '裝飾件／分隔牌')):
        rate = pg.get(key)
        if rate is None:
            continue
        offers.append({
            '@type': 'Offer',
            'name': label + ' 代打印（按重量計，每克）',
            'description': role + '，HK$' + ('%.1f' % float(rate))
                           + '/g（已包括材料、包裝同該款 STL 授權成本）。'
                           + ('重量例子：' + ex_desc + '。' if ex_desc else ''),
            'priceSpecification': {
                '@type': 'UnitPriceSpecification',
                'price': '%.1f' % float(rate),
                'priceCurrency': cur,
                'unitCode': 'GRM',
                'unitText': '每克',
            },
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
    body = ('<div class="p-wrap">\n'
            '<div class="p-hero"><h1>' + escape_html(svc['h1']) + '</h1>\n'
            '<p>' + escape_html(svc['intro']) + '</p>\n'
            '<p class="quote">「' + escape_html(svc['tagline']) + '」</p></div>\n\n'
            '<div style="background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:14px 18px;'
            'margin-bottom:24px;font-size:.87rem;color:#4B5563;line-height:1.7">'
            '<ul style="margin:0 0 10px;padding-left:18px">' + pos + '</ul>'
            + svc['scope_note'] + '</div>\n\n'
            + render_pricing_block(ps)
            + render_print_catalog_block(ps) +
            '<h2 class="p-h2">價目表（重量例子）</h2>\n<div class="tier-row">' + tiers + '</div>\n'
            '<p style="font-size:.83rem;color:#6B7280;line-height:1.7;margin-top:12px">'
            + md_inline(ps['tier_note']) + '</p>\n\n'
            '<h2 class="p-h2">加購項目</h2>\n<div class="addons">' + addons + '</div>\n\n'
            '<h2 class="p-h2">材質</h2>\n<div class="tier-row">' + mats + '</div>\n'
            '<p style="font-size:.85rem;color:#6B7280;margin-top:12px">'
            + escape_html(ps['materials_note']) + '</p>\n\n'
            '<h2 class="p-h2">落單流程</h2>\n<div class="steps">' + steps + '</div>\n\n'
            '<h2 class="p-h2">付款</h2>\n<div class="paybox">\n'
            '<div class="pay-methods">' + methods + '</div>\n'
            '<p style="font-size:.87rem;color:#4B5563;line-height:1.7;margin:0 0 4px">'
            + escape_html(ps['payment']['note']) + '</p>\n'
            + _payment_placeholder(ps) + '</div>\n\n'
            '<h2 class="p-h2">聲明</h2>\n' + discls + '\n\n'
            '<h2 class="p-h2">常見問題</h2>\n' + faq + '\n\n'
            '<div class="band"><h3>準備好就落單</h3>\n'
            '<p>講明想印咩類型同用途，我哋切片睇實際重量，1–2 個工作天內回覆報價。</p>\n'
            '<div class="row">'
            + _form_cta(ps, form['label'], form['pending_label'], form['pending_note'])
            + '<a class="pbtn" href="upload/">📋 睇落單流程</a></div></div>\n'
            '</div>')
    return _p_head(seo['print_title'], seo['print_desc'], seo['print_canonical'],
                   depth=1, jsonld=ld) + body + _p_foot(1)


def render_rates_line(ps):
    """v4.3: 一行嘅每克價摘要（落單頁用）—— 數字直接由 print-service.json 讀，唔會走樣。"""
    pg = ps.get('per_gram') or {}
    bits = []
    for key, label in (('petg', '黑色 PETG'), ('pla', '白色 PLA')):
        rate = pg.get(key)
        if rate is not None:
            bits.append(label + ' HK$' + ('%.1f' % float(rate)) + '/g')
    if not bits:
        return ''
    return ('按重量計價：' + '、'.join(bits)
            + '（已包括材料、包裝同該款 STL 授權成本），唔收起機費、唔收機時費。')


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
            '<p>講明想印咩類型同用途（唔使上載檔案），我哋切片睇實際重量，1–2 個工作天內回覆報價。</p>\n'
            '<div class="row">'
            + _form_cta(ps, form['label'], form['pending_label'], form['pending_note'])
            + '<a class="pbtn" href="../">← 睇價目表</a></div></div>\n'
            '</div>')
    return _p_head(seo['upload_title'], seo['upload_desc'], seo['upload_canonical'],
                   depth=2, jsonld=ld) + body + _p_foot(2)


def build_print_service():
    """v4.0: 產生 /print/ 同 /print/upload/"""
    ps = load_print_service()
    pdir = ROOT.parent / 'print'
    (pdir / 'upload').mkdir(parents=True, exist_ok=True)
    ph = render_print_page(ps)
    (pdir / 'index.html').write_text(ph, encoding='utf-8')
    uh = render_print_upload_page(ps)
    (pdir / 'upload' / 'index.html').write_text(uh, encoding='utf-8')
    print(f"  ✓ print/index.html ({len(ph)} chars)")
    print(f"  ✓ print/upload/index.html ({len(uh)} chars)")


def render_photo_caddy_section(game_id):
    """v4.2: 只喺「明確適用」嘅細盒遊戲專頁加一節「💡 唔想打印？用 Photo Caddy 方案」。
    研究結論：24 款入面只有 Sushi Go 同 UNO 明確適用（15 款大盒完全唔啱），
    其餘 22 款唔加 —— 喺 22 頁放同一段 placeholder 會稀釋 SEO，仲會引走「唔想打印」嘅流量。
    資料未核實 → 只顯示 placeholder 結構 ＋「⚠️ 資料核實中」。"""
    pc = load_photo_caddy()
    if game_id not in (pc.get('only_for') or []):
        return ''          # 唔適用嘅遊戲：一個字都唔加
    per = (pc.get('per_game') or {}).get(game_id, {})
    verified = (per.get('status') == 'verified')
    fields = ''
    for f in pc['fields']:
        val = per.get(f['key'])
        # 冇 per_game 資料（或者 status 唔係 verified）→ 一律顯示 placeholder
        if val and verified:
            v = '<div class="v" style="color:#166534">' + escape_html(val) + '</div>'
        else:
            v = '<div class="v">待核實</div>'
        fields += ('<div class="pc-field"><div class="k">' + escape_html(f['label']) + '</div>'
                   + v + '<div class="h">' + escape_html(f['hint']) + '</div></div>')
    if verified:
        note = ('<div class="pc-note">📐 <strong>買之前記得量</strong> —— '
                + escape_html(pc['verified_note']) + '</div>')
    else:
        note = ('<div class="pc-note">⚠️ <strong>資料核實中</strong> —— '
                + escape_html(pc['footer_note']) + '</div>')
    return ('<h2 class="p-h2">💡 唔想打印？用 Photo Caddy 方案</h2>\n'
            '<div class="pc-box">\n'
            '<p class="pc-intro">' + escape_html(pc['intro']) + '</p>\n'
            '<div class="pc-grid">' + fields + '</div>\n'
            + note + '\n'
            '<div class="pc-links">'
            '<a href="../post/photo-caddy-storage-guide.html" style="color:#FF6B35;font-weight:600">📖 完整教學：邊個盒、幾多個、幾錢、香港邊度買</a> &nbsp;·&nbsp; '
            '<a href="../print/" style="color:#FF6B35;font-weight:600">🖨️ 睇代打印服務</a> &nbsp;·&nbsp; '
            '<a href="../print/upload/" style="color:#FF6B35;font-weight:600">📋 落單</a> &nbsp;·&nbsp; '
            '<a href="../products/" style="color:#FF6B35;font-weight:600">🛒 產品</a>'
            '</div></div>\n\n')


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

    # v3.8.0: /organizer/ 收納庫
    build_organizers()

    # v4.0: /print/ 代打印服務 + /print/upload/ 落單頁
    build_print_service()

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



# ===== v3.8.0: /organizer/ 桌遊收納庫（每款遊戲一頁 + 索引）=====
ORG_STATUS_COLOR = {"已上架": ("#DCFCE7", "#166534"), "已打印": ("#DCFCE7", "#166534"),
                    "設計中": ("#FEF3C7", "#92400E"), "已量度": ("#DBEAFE", "#1E40AF"),
                    "待量度": ("#E5E7EB", "#4B5563"), "候選": ("#E5E7EB", "#4B5563"),
                    "暫停": ("#FEE2E2", "#991B1B")}

# stage → CTA（所有單都經 Google Form；未上架嘅就走去 IG DM 登記需求）
# 注意：未實測嘅設計唔可以出現「買／落單」字眼，只做意向登記
ORG_CTA = {
    "已上架": ("🖨️ 買／下載 STL（€2）→", "https://cults3d.com/zh/3d-m%C3%B3x%C3%ADng/b%C7%90s%C3%A0i/carcassonne-tile-frame-3d-printed-card-tile-holder"),
    "已打印": ("🖨️ 買／下載 →", "https://cults3d.com/zh/y%C3%B2ngh%C3%B9/UNITARY"),
    "設計中": ("🧩 查詢意向・設計方案（未實測）→", "https://docs.google.com/forms/d/e/1FAIpQLScUXfqxVUUgyAEiavnuscjyVoe_0a7xJ-uFxlLhs4vmG_cI4g/viewform"),
    "已量度": ("📝 落單查詢 →", "https://docs.google.com/forms/d/e/1FAIpQLScUXfqxVUUgyAEiavnuscjyVoe_0a7xJ-uFxlLhs4vmG_cI4g/viewform"),
    "待量度": ("📐 查詢意向・量度實測後通知你 →", "https://instagram.com/unitary.hk"),
    "候選": ("🗳️ 你最想要邊隻？話我知 →", "https://instagram.com/unitary.hk"),
    "暫停": ("🗳️ 你最想要邊隻？話我知 →", "https://instagram.com/unitary.hk"),
}

# ===== v3.9.0: 未實測設計降級標示 =====
# 背景：全機搵唔到任何 3D 模型檔（STL/3MF/OBJ/F3D/STEP = 0），
# 來源筆記嘅「3D 打印／收納備註」全部寫住「未經核對，實盒量度為準」。
# 所以未實測嘅設計唔可以寫成似「已可生產嘅產品」。
# stage → (標題, 說明, 底色, 邊框色, 標題色, 內文色)
ORG_NOTICE = {
    "待量度": ("⚠️ 設計構想・未實測",
               "未量度・未建模・未打印測試，<b>不能直接落單生產</b>。頁面內嘅盒尺寸、卡牌尺寸、公差全部係"
               "<b>筆記估算・未實測</b>，唔係出貨規格；落設計前一定會先量實你手上嗰盒。有興趣可以先登記意向。",
               "#FEF2F2", "#FECACA", "#991B1B", "#7F1D1D"),
    "設計中": ("🧩 設計方案已出・曾印過測試件・<b>但模型檔已不在機上、不可重現</b>・尺寸未實測",
               "仲未有 3D 模型檔同測試件，<b>不能直接落單生產</b>；尺寸未實測，頁面內嘅數字係"
               "<b>筆記估算・未實測</b>。只收意向登記，實測同打印測試之後先會報價同上架。",
               "#FFFBEB", "#FDE68A", "#92400E", "#78350F"),
    "已上架": ("✅ 已上架・有實測打印記錄",
               "呢款已經有實際打印測試記錄（設計迭代 + 實測測試），可以放心買／下載。",
               "#F0FDF4", "#BBF7D0", "#166534", "#14532D"),
    "已打印": ("✅ 已打印・有實測打印記錄",
               "呢款已經有實際打印測試記錄，可以放心買／下載。",
               "#F0FDF4", "#BBF7D0", "#166534", "#14532D"),
    "暫停": ("⏸ 暫停開發・未實測",
             "原筆記寫明收納需求極低，暫時唔排產能。頁面內容屬設計構想，未量度・未建模・未打印測試。",
             "#F9FAFB", "#E5E7EB", "#4B5563", "#374151"),
}

# 未實測設計嘅「設計取向」區塊（唔會再聲稱已做到一體成型／零螺絲零膠水／公差數值）
ORG_STORY_UNBUILT = (
    '<div><h4>🧩 一體成型（方向）</h4><p>設計方向係盡量一件過，印完拎出嚟就即用，唔使砌。未建模、未打印測試。</p></div>\n'
    '<div><h4>🎲 可拆托盤（方向）</h4><p>設計方向係整盤拎出嚟即刻上枱玩，放返入原盒唔會散。未實測。</p></div>\n'
    '<div><h4>📐 卡套適配（方向）</h4><p>卡格位要按實卡套厚度計，預留幾多要量咗先知。未實測。</p></div>\n'
    '<div><h4>📏 直立擺放（方向）</h4><p>設計成可以直立擺喺書架，唔會倒唔會散。未實測。</p></div>\n'
    '<div><h4>🎯 公差（未實測）</h4><p>公差要等第一次打印測試出嚟先定，呢個階段唔會預先寫一個數。</p></div>\n'
    '<div><h4>🇭🇰 香港製造</h4><p>本地設計同生產。</p></div>\n')
ORG_FORM = "https://docs.google.com/forms/d/e/1FAIpQLScUXfqxVUUgyAEiavnuscjyVoe_0a7xJ-uFxlLhs4vmG_cI4g/viewform"

# v4.0: /organizer/ 索引頁階段篩選（按 data-stage 顯示／隱藏 row）
ORG_FILTER_JS = '''
<script>
(function () {
  var btns = document.querySelectorAll('.org-filter');
  var table = document.getElementById('org-table');
  var empty = document.getElementById('org-empty');
  if (!btns.length || !table) { return; }
  var rows = table.querySelectorAll('tbody tr, tr[data-stage]');
  btns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      var stage = btn.getAttribute('data-stage');
      var shown = 0;
      rows.forEach(function (tr) {
        var hit = (stage === '全部') || (tr.getAttribute('data-stage') === stage);
        tr.style.display = hit ? '' : 'none';
        if (hit) { shown++; }
      });
      if (empty) { empty.style.display = shown ? 'none' : 'block'; }
      btns.forEach(function (b) {
        var on = (b === btn);
        b.style.background = on ? '#FF6B35' : '#fff';
        b.style.color = on ? '#fff' : '#4B5563';
        b.style.borderColor = on ? '#FF6B35' : '#E5E7EB';
      });
    });
  });
})();
</script>
'''


def load_organizers():
    p = ROOT / 'organizers.json'
    if not p.exists():
        return []
    return json.loads(p.read_text(encoding='utf-8'))


def _org_row(g):
    wf = g.get('workflow', {})
    stage = wf.get('stage', '候選')
    bg, fg = ORG_STATUS_COLOR.get(stage, ("#E5E7EB", "#4B5563"))
    pri = {"高": "🔥", "中": "・", "低": "⚪"}.get(wf.get('priority', '中'), "・")
    if wf.get('box_measured') and wf.get('box_mm'):
        box = escape_html(wf['box_mm']) + ' <span style="color:#166534;font-size:.72rem">已量</span>'
    elif g['box']:
        box = escape_html(g['box'][:44]) + ' <span style="color:#B45309">（未核對）</span>'
    else:
        box = '<span style="color:#9CA3AF">未確認</span>'
    pain = escape_html(g['pain'][:82]) if g['pain'] else "—"
    return ('<tr data-stage="' + escape_html(stage) + '"><td>' + pri + ' <a href="' + g['id'] + '.html" style="color:#FF6B35;font-weight:600">'
            + escape_html(g['zh'].strip('"\u201c\u201d')) + '</a><br><span style="font-size:.75rem;color:#9CA3AF">'
            + escape_html(g['en']) + '</span></td>'
            + '<td><span style="display:inline-block;padding:2px 8px;border-radius:10px;font-size:.72rem;background:'
            + bg + ';color:' + fg + '">' + escape_html(stage) + '</span></td>'
            + '<td style="font-size:.8rem">' + box + '</td>'
            + '<td style="font-size:.8rem">' + pain + '</td></tr>')


def render_library_page(orgs):
    rows = ''.join(_org_row(g) for g in orgs)
    def _cnt(s): return sum(1 for g in orgs if g.get('workflow', {}).get('stage') == s)
    n_done = _cnt('已上架') + _cnt('已打印')
    n_dev = _cnt('設計中')
    n_wait = _cnt('待量度')
    n_unverified = len(orgs) - n_done
    stagebar = ''.join(
        '<span style="display:inline-block;padding:4px 10px;border-radius:10px;font-size:.74rem;margin-right:6px;background:'
        + ORG_STATUS_COLOR.get(s, ("#E5E7EB", "#4B5563"))[0] + ';color:'
        + ORG_STATUS_COLOR.get(s, ("#E5E7EB", "#4B5563"))[1] + '">' + escape_html(s) + ' ' + str(_cnt(s)) + '</span>'
        for s in ['已上架', '已打印', '設計中', '已量度', '待量度', '候選', '暫停'] if _cnt(s))
    body = ('<div class="p-wrap">\n'
            '<div class="p-hero"><h1>🗂️ 桌遊收納庫</h1>\n'
            '<p>' + str(len(orgs)) + ' 款常見桌遊嘅收納痛點、內容物清單同 3D 打印設計方向，逐款一頁。</p>\n'
            '<p style="margin:10px 0 4px">' + stagebar + '</p>\n'
            '<p style="font-size:.82rem;color:#6B7280">每款有獨立階段：待量度 = 下一步要量實盒尺寸；設計中 = 設計方案已出、未建模未打印測試；已上架 = 有實測打印記錄，買得到。</p>\n'
            '<p class="quote">收納不是為了藏起来，而是為了更快拿出來玩。</p></div>\n\n'
            '<div style="background:#FEF2F2;border:1px solid #FECACA;border-left:4px solid #FECACA;'
            'border-radius:12px;padding:16px 20px;margin:0 0 24px">'
            '<div style="font-size:1rem;font-weight:700;color:#991B1B;margin-bottom:6px">⚠️ 睇落載列嘅尺寸之前，請留意</div>'
            '<div style="font-size:.86rem;color:#7F1D1D;line-height:1.7">'
            + str(n_unverified) + ' 款屬<b>設計構想・未實測</b>：未量度、未建模、未打印測試，<b>不能直接落單生產</b>。'
            '每頁出現嘅盒尺寸、卡牌尺寸、公差都係<b>筆記估算・未實測</b>，唔係出貨規格。'
            '只有標示「已上架・有實測打印記錄」嗰啲係經過實際打印測試，可以直接買／下載。</div></div>\n\n'
            '<h2 class="p-h2">全部遊戲</h2>\n'
            '<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:0 0 12px">'
            '<span style="font-size:.82rem;color:#6B7280;margin-right:4px">篩選：</span>'
            '<button type="button" class="org-filter" data-stage="全部" '
            'style="border:1px solid #FF6B35;background:#FF6B35;color:#fff;border-radius:8px;'
            'padding:5px 13px;font-size:.82rem;cursor:pointer;font-family:inherit">全部</button>'
            + ''.join(
                '<button type="button" class="org-filter" data-stage="' + escape_html(s) + '" '
                'style="border:1px solid #E5E7EB;background:#fff;color:#4B5563;border-radius:8px;'
                'padding:5px 13px;font-size:.82rem;cursor:pointer;font-family:inherit">' + escape_html(s)
                + ' ' + str(_cnt(s)) + '</button>'
                for s in ['已上架', '已打印', '設計中', '已量度', '待量度', '候選', '暫停'] if _cnt(s))
            + '</div>\n'
            '<table id="org-table" style="width:100%;border-collapse:collapse;background:#fff;border:1px solid #E5E7EB;'
            'border-radius:12px;overflow:hidden;font-size:.85rem">'
            '<tr style="background:#F9FAFB"><th style="text-align:left;padding:10px 12px;border-bottom:1px solid #E5E7EB">遊戲</th>'
            '<th style="text-align:left;padding:10px 12px;border-bottom:1px solid #E5E7EB">階段</th>'
            '<th style="text-align:left;padding:10px 12px;border-bottom:1px solid #E5E7EB">盒尺寸</th>'
            '<th style="text-align:left;padding:10px 12px;border-bottom:1px solid #E5E7EB">收納痛點</th></tr>'
            + rows + '</table>\n'
            '<p id="org-empty" style="display:none;font-size:.85rem;color:#6B7280;padding:10px 0">'
            '呢個階段暫時冇對應遊戲。</p>\n\n'
            '<div class="pc-box" style="margin:24px 0">\n'
            '<p class="pc-intro">💡 <strong>唔想打印？</strong> Sushi Go 同 UNO 兩款專頁底部有「💡 唔想打印？用 Photo Caddy 方案」一節 —— '
            '4×6 相片收納盒（16 格）即刻用得，唔使等打印；其餘大盒遊戲用唔着，就唔喺每頁重複寫。'
            '<a href="../post/photo-caddy-storage-guide.html" style="color:#FF6B35;font-weight:600">📖 完整教學</a> &nbsp;·&nbsp; <a href="../print/" style="color:#FF6B35;font-weight:600">🖨️ 或者睇代打印服務</a>。</p>\n'
            '<div class="pc-note">📐 <strong>型號同尺寸已核實</strong> —— 4×6 標準型（IRIS USA Photo Keeper 16-Case）內格約 170 × 121 × 30 mm，'
            '但唔同牌子嘅內盒尺寸唔一樣，買之前記得自己量。</div>\n</div>\n\n'
            '<div class="band"><h3>🗳️ 你最想要邊隻？</h3>\n'
            '<p>每款都做齊「量度 → 設計 → 打印測試」先出貨，唔會未量就畫、唔會未印就賣。'
            '話我知你最想要邊隻，我優先整。</p>\n'
            '<div class="row"><a href="https://instagram.com/unitary.hk" target="_blank" rel="noopener">📷 IG DM</a>'
            '<a class="alt" href="../products/">🛒 產品</a></div></div>\n\n'
            '<h2 class="p-h2">設計取向</h2>\n<div class="story">\n'
            '<div><h4>🧩 一體成型（方向）</h4><p>設計方向係盡量一件過，印完拎出嚟就即用，唔使砌。未建模、未打印測試。</p></div>\n'
            '<div><h4>🎲 可拆托盤（方向）</h4><p>設計方向係整盤拎出嚟即刻上枱玩，放返入原盒唔會散。未實測。</p></div>\n'
            '<div><h4>📐 卡套適配（方向）</h4><p>卡格位要按實卡套厚度計，預留幾多要量咗先知。未實測。</p></div>\n'
            '<div><h4>📏 直立擺放（方向）</h4><p>設計成可以直立擺喺書架，唔會倒唔會散。未實測。</p></div>\n'
            '<div><h4>🎯 公差（未實測）</h4><p>公差要等第一次打印測試出嚟先定，呢個階段唔會預先寫一個數。</p></div>\n'
            '<div><h4>🇭🇰 香港製造</h4><p>本地設計同生產。</p></div>\n'
            '</div>\n</div>\n' + ORG_FILTER_JS)
    return _p_head('桌遊收納庫 — ' + str(len(orgs)) + ' 款遊戲收納方案 | UNITARY',
                   'UNITARY 桌遊收納庫：' + str(len(orgs)) + ' 款常見桌遊嘅收納痛點、內容物清單、盒尺寸同 3D 打印設計方向。除已上架外，其餘屬設計構想，未實測、不能直接落單生產。',
                   'https://unitaryhk.com/organizer/') + body + P_FOOT


def render_organizer_page(g, orgs):
    bg, fg = ORG_STATUS_COLOR.get(g.get('workflow', {}).get('stage', '候選'), ("#E5E7EB", "#4B5563"))
    wf = g.get('workflow', {})
    stage = wf.get('stage', '候選')
    # 只有「已上架／已打印」先有實測打印記錄；其餘一律當未實測
    verified = stage in ('已上架', '已打印')
    n_title, n_body, n_bg, n_bd, n_fg, n_fg2 = ORG_NOTICE.get(
        stage, ORG_NOTICE['待量度'])

    def sec(title, val, warn=False, tag=''):
        if not val:
            return ''
        s = ('<h2 class="p-h2">' + title + '</h2>\n'
             '<div style="background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:14px 18px;'
             'font-size:.88rem;line-height:1.7;color:#374151">' + escape_html(val))
        if tag:
            s += ('<div style="margin-top:8px;font-size:.8rem;color:#B45309">'
                  + tag + '</div>')
        if warn:
            s += ('<div style="margin-top:8px;font-size:.8rem;color:#B45309">'
                  '⚠️ 呢個數字係網上資料／未經核對，落設計前一定用量實盒量一次。</div>')
        return s + '</div>\n\n'

    meta_rows = []
    if g['publisher']:
        meta_rows.append(('出版商', g['publisher']))
    if g['year']:
        meta_rows.append(('出版年份', g['year']))
    if g['players']:
        meta_rows.append(('人數', g['players'] + ' 人'))
    if g['playtime']:
        meta_rows.append(('時長', g['playtime'] + ' 分鐘'))
    mhtml = ''.join('<tr><td style="padding:6px 12px 6px 0;color:#9CA3AF;font-size:.82rem;white-space:nowrap">'
                    + k + '</td><td style="padding:6px 0;font-size:.85rem;color:#374151">' + escape_html(v) + '</td></tr>'
                    for k, v in meta_rows)
    others = [o for o in orgs if o['id'] != g['id']][:8]
    rel = ''.join('<a href="' + o['id'] + '.html" style="color:#FF6B35;font-weight:600;font-size:.85rem">'
                  + escape_html(o['zh']) + '</a> ' for o in others)
    ext = ''
    sl = ''
    if g.get('slug_cta'):
        sl = ' · <a href="' + g['slug_cta'][1] + '" style="color:#FF6B35;font-weight:600;font-size:.85rem">' + escape_html(g['slug_cta'][0]) + '</a>'
    sbg, sfg = ORG_STATUS_COLOR.get(stage, ("#E5E7EB", "#4B5563"))
    cta_label, cta_url = ORG_CTA.get(stage, ORG_CTA['候選'])
    # 盒內尺寸：只有 box_measured 先當實測，否則明確標示「筆記估算・未實測」
    if wf.get('box_measured') and wf.get('box_mm'):
        dim = escape_html(wf['box_mm'])
        dimnote = '<span style="color:#166534">✓ 已實測</span>'
    else:
        dim = escape_html(g['box']) if g['box'] else '未確認'
        dimnote = ('<span style="color:#B45309">📐 筆記估算・未實測（落設計前一定要量實盒）</span>')
    # 卡牌尺寸：冇實測過就唔好當成事實；有數先加標示，冇數就淨係講未確認
    cards_raw = wf.get('cards_mm') or g['cards'] or ''
    if wf.get('cards_mm') and verified:
        cards_val = escape_html(wf['cards_mm']) + ' <span style="color:#166534">✓ 已實測</span>'
    elif cards_raw:
        cards_val = escape_html(cards_raw) + ' <span style="color:#B45309">📐 筆記估算・未實測</span>'
    else:
        cards_val = '<span style="color:#9CA3AF">未確認</span>'
    price_val = escape_html(wf.get('price', '') or '未定（未上架）')
    wfrows = ''.join(
        '<tr><td style="padding:5px 14px 5px 0;color:#9CA3AF;font-size:.8rem;white-space:nowrap">'
        + k + '</td><td style="padding:5px 0;font-size:.85rem;color:#374151">' + v + '</td></tr>'
        for k, v in [
            ('目前階段', '<b>' + escape_html(stage) + '</b>'),
            ('盒內尺寸', dim + ' ' + dimnote),
            ('卡牌尺寸', cards_val),
            ('價格', price_val),
            ('更新', escape_html(wf.get('updated', ''))),
        ])
    log = ''
    if wf.get('log'):
        items = ''.join('<li>' + escape_html(x) + '</li>' for x in wf['log'][-5:])
        log = ('<h2 class="p-h2">進度紀錄</h2>\n<div style="background:#fff;border:1px solid #E5E7EB;'
               'border-radius:12px;padding:12px 18px;font-size:.82rem;color:#4B5563;line-height:1.8">'
               '<ul style="margin:0;padding-left:18px">' + items + '</ul></div>\n\n')
    notice = ('<div style="background:' + n_bg + ';border:1px solid ' + n_bd + ';border-left:4px solid ' + n_bd + ';'
              'border-radius:12px;padding:16px 20px;margin:0 0 20px">'
              '<div style="font-size:1.02rem;font-weight:700;color:' + n_fg + ';margin-bottom:6px">'
              + escape_html(n_title) + '</div>'
              '<div style="font-size:.86rem;color:' + n_fg2 + ';line-height:1.7">' + n_body + '</div></div>\n')
    band_txt = {'已上架': '已上架：有實測打印記錄，直接下載或者我幫你印。',
                '已打印': '已打印：有實測打印記錄，實體做好晒，等組裝測試。',
                '設計中': '設計中：設計方案已出、日誌記錄曾印過測試件，但模型檔已不在機上、無法重現，尺寸亦未實測 —— 唔可以直接落單生產，可以先登記意向。',
                '已量度': '已量度：尺寸確認咗，等排產能。',
                '待量度': '待量度：未量度、未建模、未打印測試，唔可以直接落單生產；下一步係量實你手上嗰盒嘅內尺寸。',
                '暫停': '暫停：原筆記寫明收納需求極低，唔排產能。'}.get(stage, '候選：排隊中。')
    if verified:
        story = ('<div><h4>🧩 一體成型</h4><p>盡量一件過，印完拎出嚟就即用，唔使砌。</p></div>\n'
                 '<div><h4>🎲 可拆托盤</h4><p>攞出嚟即刻上枱玩，放返入原盒唔會散。</p></div>\n'
                 '<div><h4>📐 卡套適配</h4><p>卡格按實測卡套厚度做，預留 10–20mm。</p></div>\n'
                 '<div><h4>📏 直立擺放</h4><p>設計成可以直立擺喺書架，唔會倒唔會散。</p></div>\n'
                 '<div><h4>🎯 公差準確</h4><p>PETG 打印，公差預留 ±0.2–0.3mm，唔係估個大概。</p></div>\n'
                 '<div><h4>🇭🇰 香港製造</h4><p>本地設計同生產，有實測打印記錄。</p></div>\n')
    else:
        story = ORG_STORY_UNBUILT
    body = ('<div class="p-wrap">\n'
            '<div class="p-hero"><h1>🗂️ ' + escape_html(g['zh'].strip('"')) + ' 收納方案</h1>\n'
            '<p>' + escape_html(g['pain'][:120]) + '</p>\n'
            '<p><span style="display:inline-block;padding:3px 12px;border-radius:10px;font-size:.78rem;background:'
            + sbg + ';color:' + sfg + '">' + escape_html(stage) + '</span></p>\n'
            '<p class="quote">' + escape_html(g['en']) + ' · 3D 打印收納內膽 · '
            + ('一體成型零螺絲' if verified else '設計方向') + '</p></div>\n\n'
            + notice
            + '<table style="width:100%;background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:8px 16px;margin-bottom:14px">'
            + wfrows + '</table>\n'
            '<table style="width:100%;background:#fff;border:1px solid #E5E7EB;border-radius:12px;padding:8px 16px;margin-bottom:14px">'
            + mhtml + '</table>\n'
            '<p><span style="display:inline-block;padding:3px 10px;border-radius:10px;font-size:.75rem;background:'
            + bg + ';color:' + fg + '">' + escape_html(stage) + '</span>'
            + ('<span style="font-size:.8rem;color:#6B7280;margin-left:10px">優先度：'
               + escape_html(wf.get('priority', '中')) + '</span>' if wf.get('priority') else '')
            + '</p>\n\n'
            + log
            + sec('收納痛點（點解需要 3D 打印）', g['pain'])
            + sec('3D 打印設計方向', g['design'],
                  tag='' if verified else '📐 設計方向・未實測：呢段描述嘅做法未建模、未打印測試，唔係已定案嘅規格。')
            + sec('盒內尺寸', g['box'], warn=not g['box_verified'],
                  tag='' if verified else '📐 筆記估算・未實測：以下盒尺寸未量過實盒，落設計前一定會先量實你手上嗰盒。')
            + sec('內容物清單', g['contents'])
            + sec('卡牌尺寸', g['cards'], warn=True,
                  tag='' if verified else '📐 筆記估算・未實測：以下卡牌尺寸未經核對，用卡套前一定要先量實卡。')
            + sec('公差注意', g['tolerance'],
                  tag='' if verified else '📐 筆記估算・未實測：以下公差數字係筆記估算，未經打印測試驗證。')
            + sec('桌遊店／試玩用途', g['shop'])
            + render_photo_caddy_section(g['id'])
            + '<div class="band"><h3>想要呢款？</h3>\n'
            '<p>' + band_txt + '</p>\n'
            '<div class="row"><a href="' + cta_url + '" class="btn-cta"' + ext + '>' + escape_html(cta_label) + '</a>'
            + sl + '</div></div>\n\n'
            '<h2 class="p-h2">其他遊戲</h2>\n<div style="font-size:.85rem;line-height:2">' + rel + '</div>\n'
            '<h2 class="p-h2">設計取向</h2>\n<div class="story">\n'
            + story +
            '</div>\n</div>')
    return _p_head(escape_html(g['zh']) + ' 桌遊收納 — 痛點同設計方向 | UNITARY',
                   escape_html(g['zh']) + '（' + escape_html(g['en']) + '）桌遊收納：收納痛點、內容物清單、盒尺寸同 3D 打印設計方向。'
                   + ('香港原創，一體成型、零螺絲零膠水。' if verified
                      else '本頁係設計構想，未量度、未建模、未打印測試，不能直接落單生產。'),
                   'https://unitaryhk.com/organizer/' + g['id'] + '.html') + body + P_FOOT


def build_organizers():
    orgs = load_organizers()
    if not orgs:
        return
    od = ROOT.parent / 'organizer'
    od.mkdir(exist_ok=True)
    for g in orgs:
        (od / (g['id'] + '.html')).write_text(render_organizer_page(g, orgs), encoding='utf-8')
    (od / 'index.html').write_text(render_library_page(orgs), encoding='utf-8')
    print(f"  ✓ organizer/: {len(orgs)} 款專頁 + index.html")

if __name__ == '__main__':
    main()
