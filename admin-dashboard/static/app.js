/* UNITARY 後台 — 前端邏輯（vanilla JS） */
"use strict";

const $ = (s, el) => (el || document).querySelector(s);
const $$ = (s, el) => Array.from((el || document).querySelectorAll(s));

function esc(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

async function api(path, opts) {
  let r;
  try {
    r = await fetch(path, opts);
  } catch (e) {
    return { ok: false, error: "連唔到後台 server：" + e };
  }
  try {
    return await r.json();
  } catch (e) {
    return { ok: false, error: "後台回應唔係 JSON（HTTP " + r.status + "）" };
  }
}

function post(path, data) {
  return api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
}

function toast(msg, kind) {
  const el = document.createElement("div");
  el.className = "toast" + (kind ? " toast-" + kind : "");
  el.textContent = msg;
  $("#toast-zone").appendChild(el);
  setTimeout(() => el.remove(), kind === "err" ? 8000 : 4000);
}

/* ================= tabs ================= */
$$(".tab").forEach(btn => btn.addEventListener("click", () => gotoTab(btn.dataset.tab)));
$$("[data-goto]").forEach(a => a.addEventListener("click", e => { e.preventDefault(); gotoTab(a.dataset.goto); }));

function gotoTab(name) {
  $$(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  $$(".page").forEach(p => p.classList.toggle("active", p.id === "page-" + name));
  if (name === "content" && !CONTENT.loaded) loadContent();
  if (name === "setup") loadSetup();
}

/* ================= 同步狀態 ================= */
const SYNC_CHIP = $("#sync-chip");
let syncPolling = false;

function renderSync(snap) {
  const st = snap.state;
  const chip = SYNC_CHIP, txt = $("#sync-chip-text");
  chip.className = "chip";
  let label;
  if (snap.running) {
    chip.classList.add("chip-run");
    label = `⟳ 同步中（第 ${snap.attempts} 次）…`;
  } else if (st === "done") {
    chip.classList.add("chip-ok");
    const commit = (snap.sheet_state && snap.sheet_state.last_commit) || "";
    label = "✅ 已上網" + (commit ? " · " + commit : "");
  } else if (st === "error") {
    chip.classList.add("chip-err");
    label = "❌ 同步失敗 — 撳⟳重試";
    chip.title = snap.detail || "";
  } else if (st === "pending") {
    chip.classList.add("chip-warn");
    label = "⏳ 排緊（CDN 未生效）";
    chip.title = snap.detail || "";
  } else {
    chip.classList.add("chip-idle");
    const ok = snap.sheet_state && snap.sheet_state.last_ok;
    label = ok ? "上次同步 " + ok.replace("T", " ") : "未同步過";
  }
  txt.textContent = label;
  $("#sync-now-btn").disabled = !!snap.running;
  if ((snap.running || st === "pending") && !syncPolling) pollSync();
  else if (!snap.running && st !== "pending") syncPolling = false;
}

async function pollSync() {
  if (syncPolling) return;
  syncPolling = true;
  while (true) {
    const j = await api("/api/sync/status");
    if (!j.ok) break;
    renderSync(j.sync);
    const st = j.sync.state;
    if (!j.sync.running && st !== "pending") {
      if (st === "done" && j.sync.detail && j.sync.detail.includes("同步完成")) toast("✅ " + j.sync.detail.slice(0, 120), "ok");
      if (st === "error") toast("❌ 同步失敗：" + (j.sync.detail || "").slice(0, 160), "err");
      break;
    }
    await new Promise(r => setTimeout(r, 3500));
  }
  syncPolling = false;
}

$("#sync-now-btn").addEventListener("click", async () => {
  const j = await post("/api/sync/run", { why: "手動掣" });
  if (j.ok) { toast(j.queued ? "同步已在跑，排隊處理中" : "已觸發同步", "ok"); pollSync(); }
  else toast("觸發失敗：" + j.error, "err");
});

/* ================= 商品 ================= */
const PROD = { items: [], q: "", filter: "all" };

async function loadProducts() {
  const j = await api("/api/products");
  if (!j.ok) { toast("載入商品失敗：" + j.error, "err"); return; }
  PROD.items = j.products;
  $("#connect-banner").classList.toggle("hidden", !!j.connected);
  renderProducts();
}

$("#prod-q").addEventListener("input", e => { PROD.q = e.target.value.trim().toLowerCase(); renderProducts(); });
$$("#prod-filter .seg-btn").forEach(b => b.addEventListener("click", () => {
  $$("#prod-filter .seg-btn").forEach(x => x.classList.toggle("active", x === b));
  PROD.filter = b.dataset.f;
  renderProducts();
}));

function prodVisible(it) {
  if (PROD.q && !((it.model + " " + it.category + " " + it.id).toLowerCase().includes(PROD.q))) return false;
  if (PROD.filter === "on" && !it.display) return false;
  if (PROD.filter === "off" && it.display) return false;
  if (PROD.filter === "first" && !it.first_batch) return false;
  return true;
}

function renderProducts() {
  const grid = $("#prod-grid");
  const vis = PROD.items.filter(prodVisible);
  $("#prod-count").textContent = `${vis.length} / ${PROD.items.length} 款`;
  grid.innerHTML = vis.map(it => prodCardHtml(it)).join("");
  vis.forEach(it => bindProdCard(it));
}

function prodCardHtml(it) {
  const ov = it.price_override == null ? "" : it.price_override;
  const img = it.image
    ? `<img class="prod-img" src="${esc(it.image)}" loading="lazy" alt="${esc(it.model)}">`
    : `<div class="prod-img-ph">🎲</div>`;
  const badgeCat = it.category ? `<span class="badge">${esc(it.category)}</span>` : "";
  const badgeFirst = it.first_batch ? `<span class="badge badge-accent">首批</span>` : "";
  const badgeStatus = it.status === "verified"
    ? `<span class="badge badge-ok">✓ 已核授權</span>`
    : `<span class="badge badge-warn">核實中</span>`;
  const badgeCantMod = it.can_modify === false ? `<span class="badge badge-grey">不可改尺寸</span>` : "";
  return `
  <div class="prod-card${it.display ? "" : " is-off"}" id="card-${esc(it.id)}">
    <div class="prod-img-wrap">${img}
      <div class="prod-badges">${badgeCat}${badgeFirst}${badgeStatus}${badgeCantMod}${it.display ? "" : `<span class="badge badge-off">已落架</span>`}</div>
    </div>
    <div class="prod-name" title="${esc(it.model)}">${esc(it.model)}</div>
    <div class="prod-meta"><span>≈${it.grams}g</span><span>作者 ${esc(it.author || "—")}</span><span>${esc(it.license_type)}</span></div>
    <div class="prod-price-row">
      <span class="prod-price">HK$${it.price_current}</span>
      <span class="prod-price-hint">${ov !== "" ? "已 override（預設 HK$" + it.price_default + "）" : "照克重計（" + it.grams + "g × 每克價）"}</span>
    </div>
    <div class="prod-controls">
      <div class="switch-row">
        <label class="switch"><input type="checkbox" data-f="display" ${it.display ? "checked" : ""}><span class="track"></span></label>
        <span>上架顯示</span>
      </div>
      <input class="input" data-f="price_override" type="number" min="1" step="1" value="${ov}" placeholder="售價 override">
      <input class="input" data-f="sort" type="number" min="0" step="1" value="${it.sort_order == null ? "" : it.sort_order}" placeholder="排序">
      <input class="input" data-f="blurb" type="text" maxlength="120" value="${esc(it.blurb)}" placeholder="賣點一句（網站顯示用）" style="grid-column:1/-1">
    </div>
    <div class="prod-save-row">
      <button class="btn btn-primary btn-sm" data-act="save">💾 儲存</button>
      <span class="prod-status" id="status-${esc(it.id)}"></span>
    </div>
  </div>`;
}

function bindProdCard(it) {
  const card = document.getElementById("card-" + CSS.escape(it.id));
  if (!card) return;
  const statusEl = $(".prod-status", card);
  const setStat = (cls, txt) => { statusEl.className = "prod-status " + cls; statusEl.textContent = txt; };

  $('[data-f="display"]', card).addEventListener("change", () => {
    card.classList.toggle("is-off", !$('[data-f="display"]', card).checked);
  });

  $('[data-act="save"]', card).addEventListener("click", async ev => {
    const btn = ev.currentTarget;
    // ---- 前端 validate ----
    const priceRaw = $('[data-f="price_override"]', card).value.trim();
    const sortRaw = $('[data-f="sort"]', card).value.trim();
    if (priceRaw !== "") {
      const v = Number(priceRaw);
      if (!isFinite(v) || v <= 0 || v > 100000) return setStat("err", "❌ 售價要係 0 以上數字");
    }
    if (sortRaw !== "") {
      const v = Number(sortRaw);
      if (!isFinite(v) || v < 0 || v !== Math.floor(v)) return setStat("err", "❌ 排序要係 ≥0 整數");
    }
    btn.disabled = true;
    setStat("busy", "寫入 Sheet 中…");
    const j = await post("/api/products/save", {
      id: it.id, model: it.model,
      display: $('[data-f="display"]', card).checked,
      price_override: priceRaw, sort: sortRaw,
      blurb: $('[data-f="blurb"]', card).value,
      sync: true,
    });
    btn.disabled = false;
    if (j.ok) {
      setStat("ok", "✅ 已寫入 Sheet（第 " + (j.sheet.row || "?") + " 行）→ 同步中…");
      toast(`「${it.model}」已儲存，同步上網中`, "ok");
      pollSync();
    } else {
      setStat("err", "❌ " + (j.error || "失敗"));
      toast("儲存失敗：" + (j.error || ""), "err");
    }
  });
}

/* ================= 教學內容 ================= */
const CONTENT = { loaded: false, data: null, cur: null, file: null, previewOn: false, timer: null };

async function loadContent() {
  const j = await api("/api/content");
  if (!j.ok) { toast("載入教學內容失敗：" + j.error, "err"); return; }
  CONTENT.loaded = true;
  CONTENT.data = j.kinds;
  $("#count-games").textContent = j.kinds["遊戲"].length;
  $("#count-posts").textContent = j.kinds["文章"].length;
  renderFileList("遊戲", $("#list-games"));
  renderFileList("文章", $("#list-posts"));
}

function renderFileList(kind, box) {
  box.innerHTML = CONTENT.data[kind].map(f => {
    const dot = f.fm_ok === false ? "bad" : (f.published ? "on" : "off");
    const title = f.fm_ok === false ? "⚠️ frontmatter 壞咗：" + f.name : (f.title || f.name);
    const order = kind === "遊戲" && f.order != null ? `<span class="forder">#${f.order}</span>` : "";
    return `<button class="file-item" data-kind="${esc(kind)}" data-name="${esc(f.name)}">
      <span class="pub-dot ${dot}" title="${f.fm_ok === false ? "frontmatter 有問題" : (f.published ? "已發布" : "落架中")}"></span>
      <span class="fname">${esc(title)}</span>${order}</button>`;
  }).join("");
  $$(".file-item", box).forEach(b => b.addEventListener("click", () => openFile(b.dataset.kind, b.dataset.name, box)));
}

async function openFile(kind, name, listBox) {
  $$(".file-item").forEach(b => b.classList.toggle("active", b.dataset.kind === kind && b.dataset.name === name));
  const j = await api("/api/content/file?kind=" + encodeURIComponent(kind) + "&name=" + encodeURIComponent(name));
  if (!j.ok) { toast("開檔失敗：" + j.error, "err"); return; }
  CONTENT.file = j.file;
  $("#editor-empty").classList.add("hidden");
  $("#editor").classList.remove("hidden");
  $("#editor-file").textContent = kind + "/" + name;
  const pubEl = $("#editor-pub");
  pubEl.className = "badge " + (j.file.published ? "badge-ok" : "badge-grey");
  pubEl.textContent = j.file.published ? "已發布" : "落架中";
  $("#editor-status").textContent = "";
  const warn = $("#editor-warn"), ta = $("#editor-body"), titleInput = $("#editor-title");
  if (j.file.fm_ok) {
    warn.classList.add("hidden");
    ta.value = j.file.body;
    titleInput.value = j.file.title || "";
    titleInput.disabled = false;
    CONTENT.mode = "structured";
  } else {
    warn.classList.remove("hidden");
    warn.textContent = "⚠️ 呢個檔嘅 frontmatter 壞咗（sync script 會跳過佢）。而家係 RAW 模式：成個檔原樣編輯，儲存前自己確保 frontmatter 完整。";
    ta.value = j.file.raw;
    titleInput.value = "";
    titleInput.disabled = true;
    CONTENT.mode = "raw";
  }
  if (CONTENT.previewOn) doPreview();
}

$("#editor-body").addEventListener("input", () => {
  if (!CONTENT.previewOn) return;
  clearTimeout(CONTENT.timer);
  CONTENT.timer = setTimeout(doPreview, 600);
});

$("#btn-preview").addEventListener("click", () => {
  CONTENT.previewOn = !CONTENT.previewOn;
  $("#btn-preview").classList.toggle("btn-primary", CONTENT.previewOn);
  $("#preview-pane").classList.toggle("hidden", !CONTENT.previewOn);
  $("#editor-panes").classList.toggle("show-preview", CONTENT.previewOn);
  if (CONTENT.previewOn) doPreview();
});

async function doPreview() {
  const j = await post("/api/preview", { body: $("#editor-body").value });
  if (j.ok) $("#preview-pane").innerHTML = j.html;
  else $("#preview-pane").textContent = "預覽失敗：" + j.error;
}

$("#btn-save-content").addEventListener("click", async () => {
  const btn = $("#btn-save-content");
  const f = CONTENT.file;
  if (!f) return;
  const statusEl = $("#editor-status");
  const setStat = (cls, txt) => { statusEl.className = "status-line " + cls; statusEl.textContent = txt; };
  const title = $("#editor-title").value.trim();
  if (CONTENT.mode === "structured" && !title) return setStat("err", "❌ title 唔可以空");
  btn.disabled = true;
  setStat("busy", "寫入 Obsidian md…");
  const payload = CONTENT.mode === "raw"
    ? { kind: f.kind, name: f.name, mode: "raw", raw: $("#editor-body").value, sync: true }
    : { kind: f.kind, name: f.name, title: title, body: $("#editor-body").value, sync: true };
  const j = await post("/api/content/save", payload);
  btn.disabled = false;
  if (j.ok) {
    if (j.changed === false) { setStat("ok", "內容冇變，唔使同步"); return; }
    setStat("ok", "✅ 已寫入 " + f.kind + "/" + f.name + " → 同步上網中…");
    toast("「" + (title || f.name) + "」已儲存，同步上網中", "ok");
    pollSync();
    CONTENT.loaded = false;   // 重載列表（published/title 可能變）
  } else {
    setStat("err", "❌ " + (j.error || "失敗"));
    toast("儲存失敗：" + (j.error || ""), "err");
  }
});

/* ================= 設定 ================= */
async function loadSetup() {
  const [st, code] = await Promise.all([api("/api/setup/status"), api("/api/setup/code")]);
  if (code.ok) { $("#apps-code").textContent = code.code; }
  renderSetupStatus(st);
}

function renderSetupStatus(st) {
  const card = $("#setup-status-card");
  if (st.connected) {
    card.className = "card setup-status connected";
    card.innerHTML = `✅ <b>已連接</b> — Apps Script URL 已設定（${esc(st.url).slice(0, 60)}…）。商品儲存會直接寫入 Sheet。`;
  } else {
    card.className = "card setup-status";
    card.innerHTML = `⚠️ <b>未連接</b> — 商品頁儲存唔到。跟下面 4 步一次過搞掂（約 3 分鐘）。教學內容編輯唔使呢個設定。`;
  }
}

$("#btn-copy-code").addEventListener("click", async () => {
  const code = $("#apps-code").textContent;
  try {
    await navigator.clipboard.writeText(code);
    toast("已複製 Apps Script 代碼", "ok");
  } catch (e) {
    // clipboard API 唔得就用舊方法
    const ta = document.createElement("textarea");
    ta.value = code; document.body.appendChild(ta); ta.select();
    document.execCommand("copy"); ta.remove();
    toast("已複製 Apps Script 代碼", "ok");
  }
});

$("#btn-test-url").addEventListener("click", async () => {
  const el = $("#setup-status-line");
  el.className = "status-line busy"; el.textContent = "測試中…";
  const j = await post("/api/setup/test", { url: $("#setup-url").value.trim() });
  if (j.ok) { el.className = "status-line ok"; el.textContent = "✅ 連接成功（Sheet：" + esc(j.reply.sheet || "?") + "）"; }
  else { el.className = "status-line err"; el.textContent = "❌ " + (j.error || "ping 失敗"); }
});

$("#btn-save-url").addEventListener("click", async () => {
  const el = $("#setup-status-line");
  const j = await post("/api/setup/url", { url: $("#setup-url").value.trim() });
  if (j.ok) {
    el.className = "status-line ok";
    el.textContent = j.connected ? "✅ 已儲存 URL" : "已清除 URL（未連接）";
    renderSetupStatus(j);
    loadProducts();
    toast(j.connected ? "已連接商品 Sheet" : "已清除連接", j.connected ? "ok" : "");
  } else {
    el.className = "status-line err";
    el.textContent = "❌ " + j.error;
  }
});

/* ================= 啟動 ================= */
loadProducts();
api("/api/sync/status").then(j => { if (j.ok) renderSync(j.sync); });
