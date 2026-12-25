/**
 * UNITARY 商品管理 Sheet — 後台 dashboard 寫入用（Google Apps Script）
 *
 * 貼去邊：商品 Sheet → 擴充功能 → Apps Script → 貼上呢份代碼
 * 部署：右上「部署」→「新部署」→ 類型揀「網頁應用程式」
 *   - 說明：UNITARY 後台寫入
 *   - 執行身份：我（mamayc@gmail.com）
 *   - 誰可以存取：任何人        ← 一定要「任何人」，dashboard 先 POST 到
 * → 部署 → 授權（第一次會問 Google 帳戶授權，揀自己帳戶 → 進階 → 前往）→ 複製網頁應用程式 URL
 * → 貼返 dashboard「設定」頁。
 *
 * 收 POST JSON：{model, display: 'Y'|'N', price_override: 數字|'', blurb: 文字, sort: 整數|''}
 * 用 model（商品名）搵行，只寫嗰一行；回 JSON {ok:true,...} 或 {ok:false, error:...}
 */
function doPost(e) {
  var out = { ok: false };
  try {
    var data = JSON.parse(e.postData.contents);

    // 連線測試
    if (data.action === 'ping') {
      return json_({ ok: true, pong: true, sheet: SpreadsheetApp.getActiveSpreadsheet().getName() });
    }

    var model = String(data.model || '').trim();
    if (!model) return json_({ ok: false, error: '缺少 model（商品名）' });

    // ---- 驗證（同 dashboard 一致：售價數字、排序整數）----
    var price = data.price_override;
    if (price === null || price === undefined) price = '';
    if (price !== '') {
      var p = Number(price);
      if (!isFinite(p) || p <= 0 || p > 100000) return json_({ ok: false, error: '售價要係 0 以上數字，收到：「' + price + '」' });
      price = Math.round(p);
    }
    var sort = data.sort;
    if (sort === null || sort === undefined) sort = '';
    if (sort !== '') {
      var s = Number(sort);
      if (!isFinite(s) || s < 0 || Math.floor(s) !== s) return json_({ ok: false, error: '排序要係 ≥0 整數，收到：「' + sort + '」' });
      sort = Math.floor(s);
    }
    var blurb = String(data.blurb === null || data.blurb === undefined ? '' : data.blurb).trim();
    if (blurb.length > 120) return json_({ ok: false, error: '賣點一句上限 120 字' });
    var display = String(data.display || 'Y').trim().toUpperCase() === 'N' ? 'N' : 'Y';

    // ---- 搵行（表頭按名配對，第 2 行開始搵 model）----
    var sh = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
    var rows = sh.getDataRange().getValues();
    if (!rows.length) return json_({ ok: false, error: 'Sheet 係空的' });
    var header = rows[0].map(function (c) { return String(c).trim().toLowerCase(); });
    function col(keys) {
      for (var i = 0; i < header.length; i++)
        for (var j = 0; j < keys.length; j++)
          if (header[i].indexOf(keys[j]) !== -1) return i + 1;
      return 0;
    }
    var cModel = col(['model', '名（鎖匙）', '名(']);
    var cDisp  = col(['上架']);
    var cPrice = col(['售價']);
    var cBlurb = col(['賣點']);
    var cSort  = col(['排序']);
    if (!cModel) return json_({ ok: false, error: '搵唔到 model 欄（第一個表頭要有「model」字眼）' });

    var key = model.toLowerCase();
    var rowNo = 0;
    for (var r = 1; r < rows.length; r++) {
      if (String(rows[r][cModel - 1]).trim().toLowerCase() === key) { rowNo = r + 1; break; }
    }
    if (!rowNo) return json_({ ok: false, error: 'Sheet 搵唔到呢款商品：' + model });

    function put(c, val) { if (c) sh.getRange(rowNo, c).setValue(val); }
    put(cDisp, display);
    put(cPrice, price);
    put(cBlurb, blurb);
    put(cSort, sort);
    SpreadsheetApp.flush();
    return json_({ ok: true, model: model, row: rowNo, display: display, ts: new Date().toISOString() });
  } catch (err) {
    return json_({ ok: false, error: String(err && err.message || err) });
  }
}

function json_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
