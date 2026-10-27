# ArcGIS 自動化操控 · 測控台升級設計方案

> 借鑑 GeoAIChat（www.geoaichat.cn/features）四項交互模式，落地到現行 `gui-redesign/final/arcgis-console.html`（Alpine.js 單檔 + 本地 REST bridge :8765）。
> 設計約束：**深色產品主題**，所有新元素沿用現有 CSS 變量（`--bg #14171A / --panel #1B1F24 / --panel-2 #21262C / --line #2C3238 / --line-strong #3A4148 / --text #E4E7EA / --text-dim #A7AFB7 / --text-faint #A2AAB2 / --amber #E8A33D / --green #5EC4A8 / --red #E8743E / --blue #6E9CC8`），不新增色相、不改現有面板。

| 項 | 值 |
|---|---|
| 日期 | 2026-10-18 |
| 作者 | gstack-designer |
| 現狀基線 | `final/arcgis-console.html`（1465 行，深色儀器風）+ `bridge/{run_bridge,service,http_api}.py`（只讀，未改動） |
| 新增代碼預算 | ≤300 行（見 §6 行數預算表） |
| 新增端點 | 3 個：`GET /api/mapstate`、`POST /api/plan`、`GET|POST /api/templates`（見 §6.4，僅設計不改檔案） |

---

## 0. 設計總覽：四個改善點 → GeoAIChat 模式 → 落點

| # | 改善點 | 借鑑模式 | 界面落點 | 新增端點 | 預算行數 |
|---|---|---|---|---|---|
| 1 | 地圖狀態面板（常駐地圖感知） | 地圖感知 | signal-band 下方新增 26px 感知條 + 可展開圖層面板 | `GET /api/mapstate` | ~85 |
| 2 | 風險確認強化 | 三層安全 | compose 上方風險盤 + awaiting 核准門面板升級 | `POST /api/plan` | ~75 |
| 3 | 運行記錄 → 工作流模板 | 一鍵 Skill / 操作錄製 | 抽屜「存為範本」+ 手動編輯器範本下拉 | `GET/POST /api/templates` | ~80 |
| 4 | 每步反饋強化 | 多步自動執行反饋 | 抽屜步驟卡（LED 狀態/失敗內聯/從此步重跑） | 無（吃現有 events） | ~60 |

**配色原則（深色主題內）**：三級風險直接複用現有語義色，不發明新色相——
信息=`--blue`（同排隊語義）、警告=`--amber`（同待核准語義）、危險=`--red`（同失敗語義）。
所有 badge/tray 底色用同色 8–12% 透明疊加（`color-mix` 或寫死 rgba，見 §5 顏色表），與現有 `.flag.ok/.flag.err` 的淡色底邏輯一致。

---

## 1. 地圖狀態面板（常駐地圖感知條 + 圖層面板）

### 1.1 位置（為什麼在這）

現行骨架自上而下：signal-band(52) → stations(50) → main{flow, drawer(340)} → err-strip → compose。
- **常駐條 `.map-strip`（26px）緊貼 signal-band 下方、stations 上方**，全寬，只在小視窗 1260 以上顯示；bridge 模式才渲染（離線演示隱藏，不破壞六態截圖構圖）。
- **展開面板 `.map-panel`**：absolute 定位掛在條下方（`top:78px; left:20px; width:430px`），z-index 高於 flow；點條上別處或再次點條收起。不佔流帶主區——地圖感知是「持續可瞄」的環境信息，不該遮擋 run 流帶。

### 1.2 常駐條顯示內容（一行，等寬字）

```
MAP · <mxd名> · DF <n> · 圖層 N · 要素 M · CRS <wkid> · ⟳ <mm:ss> [重複數據源 ×K]
```

- `MAP` 後接 .mxd 檔名（截斷 24px，title 全路徑）。
- `重複數據源 ×K` 徽標僅在 K>0 出現，琥珀字（`--amber`）+ `--amber` 8% 底。
- 右端 `⟳ hh:mm` = 上次取樣時間（`--text-faint` 等寬），點擊條任意處或右端 ⟳ 觸發手動刷新（loading 時換 spinner 文字 `⟳ …`）。
- 條左端一顆 7px LED：ok=綠（`--green`）、stale/degraded=琥珀、unavailable=灰——複用現有 `.led` 類。

### 1.3 展開面板結構

```
┌ 地圖感知 ─────────── [ok · 取樣 hh:mm:ss] [⟳ 刷新] ┐
│ <mxd 全路徑>（等寬 11px，換行截斷）                  │
│ chips: 圖層 N · 要素 M · 坐標系 <name>(wkid) · 重複 K │
│ ── 圖層清單（滾動，max-height 168px）────────────── │
│ ▌建物點位          F  10,241  3826  gdb/…/建物點位    │
│ ▌規劃道路          F     318  3826  gdb/…/規劃道路    │
│ ▌trace_points3 複製 F       3  4326  ws/trace_points3.shp  [重複數據源] │
│ ▌行政界_舊         F       —   —     找不到資料來源      │
│ └──────────────────────────────────────────────┘
```

- 每行：kind 徽標（F=圖層 T=獨立表，10px 等寬）、要素數（千分位等寬對齊）、wkid、source 路徑（超寬省略，title 全路徑）。
- 預警徽標（沿用 `.flag` 樣式基因，換 map 專用類）：`[重複數據源]` 琥珀底、`[找不到來源]` 紅底、`[無坐標系]` 藍底。
- **空態**：圖層 0 → 面板內灰字「地圖為空 · 尚無圖層載入」。**降級態**：`status=degraded` → 頂部琥珀條「地圖狀態不可用 · <error 摘要> · 顯示上次成功快照 <hh:mm>」+ [重試]；若從無成功快照 → 列表區改為錯誤卡（紅 8% 底 + 錯誤碼）。

### 1.4 新端點：`GET /api/mapstate`

響應 JSON（service.py 建議形態，見 §6.4 偽代碼）：

```json
{
  "status": "ok | degraded | unavailable",
  "sampled_at": "2026-10-18T09:12:33Z",
  "cache_age_s": 12,
  "mxd": "C:/gis/projects/projects.mxd",
  "data_frames": ["Layers"],
  "totals": { "layers": 6, "features": 12483, "duplicates": 1 },
  "srs": { "wkid": 3826, "name": "TWD97 / TM2 zone 121" },
  "layers": [
    { "name": "建物點位", "kind": "feature", "source": ".../projects.gdb/建物點位",
      "feature_count": 10241, "srs_wkid": 3826, "fields_count": 14,
      "duplicate_of": null, "warning": null },
    { "name": "trace_points3 複製", "kind": "feature",
      "source": ".../workspace/trace_points3.shp",
      "feature_count": 3, "srs_wkid": 4326, "fields_count": 6,
      "duplicate_of": "trace_points3", "warning": "duplicate_source" }
  ],
  "duplicates": [ { "names": ["trace_points3", "trace_points3 複製"], "kind": "shp" } ],
  "error": null
}
```

- `warning` 枚舉：`duplicate_source`（amber）/ `source_missing`（red）/ `srs_missing`（blue）。
- 取樣成本：read_state/list_layers_detailed 走 arcpy 子行程（~20s 冷啟），**後端 TTL 快取 60s + 後台執行緒預刷新**；前端 60s 輪詢一次 + 手動刷新按鈕，**不併入 900ms 的 `/api/runs` 輪詢**（避免拖垮主循環）。

### 1.5 前端數據與邏輯（Alpine，加入 `consoleApp()`）

```js
map: { open:false, loading:false, err:'', data:null },   // data=上響應
get mapRows(){ const d=this.map.data; return d&&d.status!=='unavailable' ? d.layers : [] },
get mapDup(){ return (this.map.data&&this.map.data.totals.duplicates)||0 },
fetchMap(){ if(!this.bridgeMode) return; this.map.loading=true;
  fetch('/api/mapstate').then(r=>r.json()).then(d=>{ this.map.data=d; this.map.err=null })
    .catch(e=>{ this.map.err=String(e); this.map.data=this.map.data||{status:'degraded',layers:[]} })
    .finally(()=>this.map.loading=false) },
// 啟動：connectBridge() 內 callBridgeEnvironment 成功後 fetchMap() 一次；
// 另起 setInterval(fetchMap, 60000)，只在 bridgeMode 時跑（同 pollState 模式，不碰現有 900ms 循環）
```

### 1.6 HTML 骨架

```html
<div class="map-strip" x-show="bridgeMode" @click="map.open=!map.open; map.open&&fetchMap()">
  <span class="led" :class="ledClass(map.data&&map.data.status)"></span>
  <span class="ms-label">MAP</span>
  <span class="ms-val" x-text="map.data && map.data.mxd ? baseName(map.data.mxd) : '未連接'" />
  <span class="ms-val">圖層 <b x-text="tot(map.data,'layers')" /></span>
  <span class="ms-val">要素 <b x-text="fmt(tot(map.data,'features'))" /></span>
  <span class="ms-val">CRS <b x-text="map.data&&map.data.srs?map.data.srs.wkid:'—'" /></span>
  <span class="ms-dup" x-show="mapDup>0">重複數據源 ×<b x-text="mapDup" /></span>
  <span class="ms-time" x-text="map.data&&map.data.sampled_at?hm(map.data.sampled_at):''" />
</div>
<div class="map-panel" x-show="map.open" @click.outside="map.open=false" x-cloak>
  <!-- 頂欄（狀態/刷新）→ chips 行 → 圖層清單 x-for="l in mapRows" → 空態/降級卡 -->
</div>
```

> 注：`fetchMap` 失敗不清空舊 data，僅記 `map.err`，面板頂部顯示降級條——「感知斷線」不可讓界面退回完全空白（GeoAIChat 地圖同步的關鍵是永遠有東西可看）。

---

## 2. 風險確認強化（三層安全 → 風險盤 + 核准門升級）

### 2.1 三級風險判定邏輯（**後端算，前端只渲染**）

判定放在 `POST /api/plan` 的 service.py 裡（能碰文件系統與 digest，可單測）；前端只按 `risk.level` 上色。判定順序（先危險後警告，命中即停）：

| 級別 | 色 | 判定條件（任一命中） |
|---|---|---|
| **危險 danger** | `--red` | 輸出路徑已存在（將觸發真機 `OUTPUT_EXISTS`）；輸出指向 workspace 邊界外；輸入圖層不存在/不可讀 |
| **警告 warn** | `--amber` | 輸出寫入已存在的 GDB/要素類（覆蓋類操作）；輸入要素數 ≥ 50,000；輸入與地圖坐標系不一致（需轉換） |
| **信息 info** | `--blue` | 全新唯一輸出路徑 + 只讀/無副作用 |

`risk.reasons[]` 為每條命中的中文說明（直接顯示，如「輸出路徑已存在，執行將被真機閘門拒絕或覆寫既有檔案」）。**「不會靜默修改數據」的底線**：危險級不出現「一鍵執行」——主操作鈕第一次點擊只進入紅色確認態（見 2.3），沒有任何路徑能跳過人工確認直達 execute。

### 2.2 新端點：`POST /api/plan`（dry-run，零副作用）

```
POST /api/plan { "text": "住宅區 100m 緩衝" }
→ 200 {
    "digest": "<sha256 hex>",              // 與 /api/preview 同源同算法
    "arguments": { "input_layer":"…/trace_points3.shp",
                   "output_path":"…/buffer_output_091233_042.shp",
                   "distance":{"value":100,"unit":"meter"} },
    "risk": {
      "level": "danger | warn | info",
      "reasons": ["輸出路徑已存在…"],
      "affected_inputs":  [ {"name":"trace_points3","feature_count":3,"source":"…/workspace/trace_points3.shp"} ],
      "affected_outputs": [ {"path":"…/buffer_output_x.shp","exists":true} ]
    }
  }
→ 400 { "error": "…" }   // NL 解析/邊界失敗，沿用現有錯誤形狀
```

執行鏈改為：**plan（看風險）→ 人工確認 → `/api/execute`（現有端點，原樣攜帶 `arguments`）**。`/api/execute` 內部仍自算 preview digest 校驗，前端傳參與 plan 返回的 `arguments` 逐字相同即可，無需改 execute 語義。
手動工作流沒有 NL 解析，改為**前端本地估算**：從 steps 的 params 抽 input/output 路徑，`fetch` 輕量存在性由 `/api/plan` 不適用 → 用 `POST /api/reveal` 同款的 `os.path.exists` 語義不合適（會開檔案總管）→ 建議複用 `/api/plan` 的 arguments 形狀，手動區點執行時把 steps 拼成 buffer arguments 送 plan（Manual→Buffer 適配，~10 行 JS），拿不到就降級為 info 級 + 提示「本地估算」。

### 2.3 風險盤 UI（compose 上方的 tray，替代「靜默下發」）

位置：`main` 與 `footer.compose` 之間（`flex:none`，高約 92–120px 自適應），出現時 compose 上方推入——與現有 `.err-strip` 持久錯誤列同級、同邊框基因（1px `--line-strong`，危險時換 `--red` 30% 邊 + `--red` 8% 底）。

```html
<div class="risk-tray" x-show="risk" :class="'rk-'+risk.level">
  <div class="rk-head">
    <span class="rk-badge" x-text="lvlLabel(risk.level)" /><span class="rk-ttl" x-text="riskTitle(risk)" />
    <button class="btn outline small" @click="risk=null">退回修改</button>
    <button class="btn small" :class="risk.level==='danger'?'danger':'primary'"
            @click="approveRisk()"
            x-text="risk.level==='danger'&&!risk.armed?'檢視風險並確認':'核准執行'" />
  </div>
  <div class="rk-body">
    <div class="rk-line">受影響輸入
      <template x-for="a in risk.affected_inputs"><b x-text="a.name+' ('+fmt(a.feature_count)+' 要素)'" /></template>
    </div>
    <div class="rk-line">輸出路徑
      <code x-text="risk.affected_outputs[0].path" />
      <span class="flag err" x-show="risk.affected_outputs[0].exists">已存在 · 將被拒絕或覆寫</span>
    </div>
    <div class="rk-line rk-reason" x-for="r in risk.reasons" x-text="'· '+r" />
  </div>
  <div class="rk-foot">
    規範 #<span class="dg" :title="risk.digest" x-text="risk.digest.slice(0,8)" @click="copy(risk.digest)" />
    <span class="dg-hint">（點擊複製完整 hash，執行時由橋接二次校驗）</span>
  </div>
</div>
```

交互：compose 的「執行」改為 `dispatchChecked()`：bridge 模式 `POST /api/plan` → 存 `this.risk` + `this.pendingLabel` → tray 出現；「核准執行」/危險級二次確認（`armed=true` 後按鈕變紅底「確認執行」）→ `POST /api/execute {arguments, approved_by:'operator', label:pendingLabel}` → `risk=null`。demo 模式（無橋接）維持原有 instant dispatch，六態演示不受影響。
**危險級兩步確認**：`approveRisk()` 第一擊只設 `risk.armed=true`（按鈕文案切換、tray 邊框閃爍一次 0.32s——不新增動效種類，復用現有脈衝時長），第二擊才發 execute。

### 2.4 awaiting 核准門面板升級（現有 focus-run awaiting 卡）

現狀：等待核准卡只有 `N 個步驟 · 等待人工核准` + 核准執行/退回。升級（同一張卡內補三行，不加新面板）：

```html
<div class="focus-run awaiting">
  <div class="fr-top">…（原 LED/rid/close 不變）</div>
  <div class="gate-risk">
    <span class="rk-badge" :class="'rk-'+lvl">警告</span>
    <span class="gr-line">受影響：建物點位（10,241 要素）→ buffer_output_x.shp</span>
    <span class="gr-line dg">規範 #a1b2c3d4</span>
  </div>
  <div class="fr-steps"><ol class="steps">…（原步驟列表不變）…</ol></div>
  <div class="focus-actions"><button class="btn primary small">核准執行</button><button class="btn outline small">退回</button></div>
</div>
```

風險等級來源：awaiting run 的 `risk` 由事件或 plan 快照帶入（demo 模式靜態給定；橋接模式後端在 submit 時把 risk 摘要寫進 `RunAccepted.payload.risk`，前端 `pendingRisk(r)` 讀取，讀不到按 info 渲染並註明「未評估」）。

---

## 3. 運行記錄 → 工作流模板（一鍵 Skill 的最小可行版）

### 3.1 入口與動線

1. run 達到 `succeeded`（抽屜已有 `result`）→ 操作行現有 `查看輸出 / 再跑一次` 右側新增 **「存為範本」**。
2. 點擊 → 抽屜內展開迷你表單（複用 `.form-row/.select/.btn` 現有樣式，不造新組件）：
   - 名稱 input（預填 run label）、觸發 select（複用 `triggers`）、Agent select（複用 `agents`）；
   - 步驟預覽：從 run 提取的只讀步驟列表（工具名 + 參數 kv）；
   - `[儲存] [取消]`。
3. 儲存 → `POST /api/templates` → 成功後表單換成「已儲存 · 前往手動工作流載入」連結（點擊 `useWorkspace('manual')`）。

### 3.2 步驟提取 `stepsFromRun(run)`（frontend，~25 行）

```js
stepsFromRun(r){
  // ① 首選：下發時 plan 快取的引數（dispatchChecked 裡 risk 響應的 arguments 已按 run_id 存入 planArgsById）
  const args = this.planArgsById[r.run_id];
  if (args) return [{ name:'緩衝分析 Buffer_analysis', tool:'Buffer_analysis',
                      params: Object.entries(args).map(([k,v])=>({k, v:typeof v==='object'?JSON.stringify(v):v})) }];
  // ② 退化：從事件抽（RunAccepted.payload.tool_id / Progress / Result.outputs）
  const evs = r.events||[]; const step = evs.find(e=>(e.payload||{}).tool_id);
  const out = evs.filter(e=>e.event_type==='Result').flatMap(e=>(e.payload.outputs||[]));
  return step ? [{ name:step.payload.tool_id, tool:step.payload.tool_id,
                   params:[...Object.entries(step.payload.arguments||{})…, out.length?{k:'outputs',v:out[0].path}:null] }] : [];
  // ③ 空的：返回 []，表單顯示「此 run 無可提取步驟（真機彙總事件）」，禁止儲存
}
```

> 誠實標註：現行真機事件是彙總粒度（Progress 0/1 → Result），多步拆解未接入前，提取結果是「單步 Buffer」。代碼按多步結構寫（`steps[]` 數組），等後端逐步事件接入即自動變多卡，不返工。

### 3.3 持久化：`GET|POST /api/templates` + 降級到 localStorage

後端（建議形態，仿現成 `labels.json` 模式，原子寫、cap 50）：
```
GET  /api/templates → { "templates":[ {id,name,trigger,agent,created_at,steps:[{name,tool,params:[{k,v}]}]} ] }
POST /api/templates {name,trigger,agent,steps} → { "id":"…", "ok":true }
```
前端：
```js
templates: [], tplPick:'', tplDraft:{name:'',trigger:'manual',agent:agents[0]}, tplForRun:null,
loadTemplates(){ fetch('/api/templates').then(r=>r.ok?r.json():Promise.reject())
  .then(d=>{this.templates=d.templates||[]; localStorage.setObject… })
  .catch(()=>{ this.templates = JSON.parse(localStorage.getItem('arcgis-tpl')||'[]') }) },  // file:// 演示/舊橋接
saveTemplate(){ fetch('/api/templates',{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify(this.tplDraft)}).then(()=>this.loadTemplates())
  .catch(()=>{ const t={…this.tplDraft,id:'local-'+Date.now(),created_at:new Date().toISOString()};
               this.templates.unshift(t); localStorage.setItem('arcgis-tpl',JSON.stringify(this.templates)) }) }
```
（橋接在 → 走 REST；離線演示自動落 localStorage，功能不殘廢。）

### 3.4 復用 UI（兩處入口共用一個 store）

- **手動編輯器** `editor-head`（現有「＋ 新增一步」行）右側加：
  ```html
  <select class="tpl-pick" x-model="tplPick" @change="useTemplateInEditor()">
    <option value="">從範本載入…</option>
    <option x-for="t in recentTemplates" :value="t.id" x-text="t.name" />
  </select>
  <button class="btn outline small" @click="saveStepsAsTemplate()">存為範本</button>
  ```
  `recentTemplates` = templates 按 `created_at` 前 3（「最近使用」語義內建在排序裡，不另做 UI）。
  `useTemplateInEditor()`：`this.steps = t.steps.map(s=>({name:s.name, tool:s.tool, enable:true}))` + `tplPick=''`。
- **新增工作流 tab**：現有 `saveTemplate()` 寫入本地 `templates` 陣列 → 改為呼叫 3.3 的 `saveTemplate()`；「已儲存範本」列表讀同一 store。「燒錄到編輯器」按鈕改呼叫 `useTemplateInEditor()`。三處（抽屜/手動編輯器/新增工作流）從此共用一份資料，消除舊版「兩套模板互不相通」的問題。

---

## 4. 每步反饋強化（抽屜步驟卡）

### 4.1 `stepCards` 推導（computed，~20 行）

```js
get stepCards(){
  const r=this.focusRun; if(!r) return [];
  const base = (r.steps&&r.steps.length)? r.steps : this.stepsFromRun(r).length? this.stepsFromRun(r) : [{name:'Buffer_analysis',tool:'Buffer_analysis',params:[]}];
  return base.map((s,i)=>{
    let state='wait', extra={};
    if (r.status==='succeeded') state='done';
    else if (r.status==='failed'||r.status==='cancelled'){ state = i===base.length-1?'failed':'skipped' }
    else if (r.status==='running'){ state = i===0?'active':'wait'; extra={pct:r.pct, phase:r.phase} }
    return {key:r.run_id+'-'+i, name:s.name, tool:s.tool, params:s.params||[], state, ...extra};
  });
}
```

### 4.2 卡片 UI（替換 awaiting 的純文字 `<ol class="steps">`，running 態疊加顯示）

```html
<div class="stepflow">
  <template x-for="(st,i) in stepCards" :key="st.key">
    <div class="sf-card" :class="st.state">
      <span class="led" :class="st.state==='active'?'':st.state==='done'?'':st.state==='failed'?'err':''" />
      <span class="sf-no" x-text="String(i+1).padStart(2,'0')" />
      <div class="sf-main">
        <div class="sf-name" x-text="st.name" /><div class="sf-tool" x-text="st.tool" /><div class="sf-params" x-text="kv(st.params)" />
        <div class="sf-live" x-show="st.state==='active'">
          <span x-text="'PHASE '+st.phase" /><span x-text="'PCT '+Math.round((st.pct||0)*100)+'%'" />
        </div>
      </div>
      <button class="sf-retry" x-show="st.state==='failed'" @click="retryFromStep(st)">從此步重跑</button>
    </div>
  </template>
  <div class="sf-note" x-show="stepNote" x-text="stepNote" />
</div>
```

- 狀態色：active=琥珀 LED（+現有脈衝類）、done=綠、failed=紅邊 + 卡內錯誤碼（`r.normErr`）、skipped=灰。
- active 卡內聯實時讀數（PHASE/PCT 等寬 11px，與現有儀表讀數同基因）；其餘卡只亮 LED——「當前步展開、其餘收起」，對應 GeoAIChat 每步實時反饋而不增加視覺噪音。
- `retryFromStep(st)`：以該步 params 組 arguments 送 `/api/execute`（label 帶 `↺ 重跑`），**誠實語義**：GP 非事務，「重跑」= 從該步重新下發，舊輸出保留——按鈕文案用「從此步重跑」不用「回退」，tooltip 註明「GP 操作不可撤銷，重跑將生成新輸出」。
- **降級提示** `stepNote`：當 run 事件為彙總粒度（真機現狀）時顯示「逐步事件未接入 · 顯示彙總進度」；接入後該行自動消失（判斷：events 中存在 payload 帶 `step_index` 的事件）。

---

## 5. 深色主題配色表（全部沿用現有變量，新增僅「同色系透明度疊加」）

新元素不引入任何新色相；需要的「淡色底」一律用現有語義色的低透明度疊加，與現有 `.flag`（`color-mix` 透明底）邏輯一致：

| 元素 | 字色/邊 | 底 | 說明 |
|---|---|---|---|
| 風險 badge 信息 | `--blue #6E9CC8` | `rgba(110,156,200,.12)` | 同排隊語義 |
| 風險 badge 警告 | `--amber #E8A33D` | `rgba(232,163,61,.12)` | 同待核准語義 |
| 風險 badge 危險 | `--red #E8743E` | `rgba(232,116,62,.14)` | 同失敗語義 |
| risk-tray（危險態外框） | 字 `--text` | `rgba(232,116,62,.08)` | 邊框 1px `rgba(232,116,62,.45)` |
| map-strip / map-panel | `--text-dim` / `--text` | `--panel` / `--panel-2` | 與 drawer 同表面色 |
| 重複數據源徽標 | `--amber` | `rgba(232,163,61,.12)` | |
| 找不到來源徽標 | `--red` | `rgba(232,116,62,.12)` | |
| 無坐標系徽標 | `--blue` | `rgba(110,156,200,.12)` | |
| 步驟卡 active LED/邊 | `--amber` | 無 | 複用 `.led` + 邊框 1px `--line-strong` |
| 步驟卡 failed | `--red` | `rgba(232,116,62,.08)` | 邊框 1px `rgba(232,116,62,.45)` |
| digest 展示 | `--text-faint` | 無 | 等寬 11px，與儀表讀數一致 |

實現方式：在現有 `:root` 塊末尾追加一行注釋邊界 `/* ── v2 升級新增 token ── */` + 上述 rgba 值命名（`--blue-12` 等），JS/HTML 只引變量名，日後調濃度只改一處。

---

## 6. 單檔 ≤300 行組織方案與後端接口設計

### 6.1 行數預算（新增部分，現有 1465 行不動）

| 塊 | 行數 | 內容 |
|---|---|---|
| CSS | ~55 | `.map-strip/.map-panel/.rk-*/.sf-*/.tpl-pick`（複用.btn/.led/.flag 基因，只寫差異） |
| HTML | ~85 | 條+面板、risk-tray、抽屜範本表單、editor-head 兩控件、stepflow 區塊 |
| JS | ~140 | `consoleExtras()` mixin（見 6.2）+ `dispatchChecked/approveRisk/fetchMap/loadTemplates/saveTemplate/useTemplateInEditor/stepsFromRun/retryFromStep` |
| 注釋/邊界 | ~20 | 四個 `/* ── v2 ── */` 邊界注釋 |
| **合計** | **~300** | 貼頂上限；若超，先砍 §2.4 awaiting 面板升級（非橋接演示路徑，價值最低） |

### 6.2 代碼組織（mixin 切法，最小 diff）

```js
function consoleApp(){ return Object.assign(consoleCore(), consoleExtras()); }
// consoleCore = 原函數整體改名（0 邏輯改動）；consoleExtras 為新函數，
// 只返回 { map, risk, templates, tplDraft…, fetchMap, approveRisk, … }，一個註釋塊包住
```
- 數據放置：所有新狀態掛 mixin 返回對象；**run 級附帶數據**（plan 引數）用側表 `planArgsById:{}`（與現成 `labelMap` 同模式，輪詢重建 runs 不丟失）。
- 輪詢：mapstate 獨立 60s interval（bridgeMode 守衛）；templates 只在載入/儲存後取，不輪詢。
- 模板下拉/範本表單純用現有 `.select/.form-row/.btn outline small`，零新組件樣式。

### 6.3 對現有代碼的改動點（全部 ≤10 行/處，共 6 處）

1. `<header>` 後插 `.map-strip` + `.map-panel`（純新增，不動 header）。
2. `.compose` 上方插 `.risk-tray`（純新增）。
3. compose「執行」按鈕 `@click` 從 `dispatchText()` 改 `dispatchChecked()`（1 行）。
4. 抽屜 awaiting 卡內 `<ol class="steps">` 換成 `.stepflow` 區塊（awaiting/running 兩態共用，約 12 行置換）。
5. 抽屜 `result` 操作行加「存為範本」+ 迷你表單（~15 行）。
6. `editor-head` 加範本下拉 + 「存為範本」（~6 行）；`useWorkspace('manual')` 不動。

### 6.4 後端接口設計（`service.py` / `http_api.py` 建議——**僅設計，未改動這兩檔**）

**`GET /api/mapstate`**（service.py 新增 `_probe_mapstate()`，仿 `_probe_environment()` 子行程模式，呼叫 `arcmap_mcp_server/scripts.py` 的 `build_read_state_code` / `build_list_layers_detailed_code`，TTL 60s 快取 + 後台執行緒預刷新；失敗返回 `status:'degraded'` 不拋）：

```python
# service.py 建議偽代碼（~40 行）
def mapstate(self) -> dict:
    if self._mapstate_cache and time.time() - self._mapstate_at < 60:
        return self._mapstate_cache
    try:
        raw = _run_arcpy(read_state_code + list_layers_detailed_code(include_fields=False), timeout=60)
        layers, dup = _normalize_layers(raw["layers"], raw["detailed"])   # 重複數據源=source 歸一化比對
        out = {"status": "ok", "sampled_at": _utcnow(), "cache_age_s": 0,
               "mxd": self._mxd_path, "data_frames": raw["data_frames"],
               "totals": {"layers": len(layers), "features": sum(feature_count),
                          "duplicates": len(dup)},
               "srs": _dominant_srs(layers), "layers": layers, "duplicates": dup, "error": None}
    except Exception as exc:
        out = {"status": "degraded", "error": "%s: %s" % (type(exc).__name__, exc),
               "layers": [], ...}   # 附上次成功快照 last_ok（如曾成功）
    self._mapstate_cache, self._mapstate_at = out, time.time()
    return out
# http_api.py: if path == "/api/mapstate": return self._send_json(self.bridge.mapstate())
```

**`POST /api/plan`**（~20 行：複用 `_default_job` + `orchestrator.preview` + `os.path.exists` 判級，不執行）：

```python
def plan(self, text: str) -> dict:
    job = _default_job("buffer_output_%s" % time.strftime("%H%M%S"))   # 與 dispatch 同解析
    preview = self.orchestrator.preview(job)                          # 現成，零副作用
    reasons, level = [], "info"
    if os.path.exists(job["output_path"]):
        reasons.append("輸出路徑已存在，真機閘門將拒絕執行（OUTPUT_EXISTS）"); level = "danger"
    if not os.path.exists(job["input_layer"]):
        reasons.append("輸入圖層不存在或未被暫存至 workspace"); level = "danger"
    # warn 條件（GDB 覆寫 / 要素數 ≥ 5萬 / CRS 不一致）按 mapstate 取樣補齊
    return {"digest": preview["digest"], "arguments": job,
            "risk": {"level": level, "reasons": reasons,
                     "affected_inputs": [...], "affected_outputs": [{"path": job["output_path"],
                     "exists": os.path.exists(job["output_path"])}]}}
```

**`GET|POST /api/templates`**（~35 行，完全仿現成 `labels.json` 模式：`templates.json` 原子寫、cap 50；POST 只做結構校驗 name/steps 非空）：

```python
# GET  → {"templates": [...]}（created_at 倒序）
# POST {"name","trigger","agent","steps"} → {"id": uuid4[:8], "ok": True}
# http_api.py: GET 與 POST 各 3 行路由；結構校驗放 service.templates_save()
```

三個端點合計後端新增 ~95 行，分佈不超過單檔 300 行限制；前端只消費標準 JSON，遵守「前端只走 REST」紅線（不碰 sqlite/arcpy/stdout）。

---

## 7. 落地順序與驗證要點

| 步 | 內容 | 驗證 |
|---|---|---|
| 1 | §1 地圖面板（條 → 面板 → 端點） | 斷橋接：條隱藏不報錯；降級：條琥珀 + 面板錯誤卡；手動刷新 60s TTL 生效 |
| 2 | §2 風險盤（plan 端點 → tray → 兩步確認） | 已存在輸出路徑 → danger + 第二擊才執行；digest 與 execute 後端校驗一致（拿 `OUTPUT_EXISTS` 實錘） |
| 3 | §4 步驟卡（純前端推導） | awaiting/running/failed 三態 LED 正確；failed 卡錯誤碼與 `.err-strip` 一致；彙總事件時 `sf-note` 可見 |
| 4 | §3 範本（端點 → 三處入口） | 橋接在：刷新/重啟後範本仍在；離線：localStorage 兜底；手動編輯器載入後 steps 正確還原 |
| 5 | 回歸 | 六態截圖構圖不破壞（map-strip 僅橋接模式出現）；`?state=…` 演示鏈條無 JS 錯誤；現有 QA 冒煙 `tools/` 全過 |

**誠實邊界（寫進 KNOWN_FAILURES 的建議）**：①真機 arcpy 無進度回呼，PCT 仍 0→100（現狀不變，卡片只讓「當前在哪一步」可見）；②GP 無事務回滾，「從此步重跑」是重新下發不是撤銷；③多步拆解未接入前範本提取為單步，結構已預留。


---

## 附錄：實施紀錄（2026-10-18 深夜，gstack-designer）

已按本設計改造 `gui-redesign/final/arcgis-console.html`（1465 → 1971 行，新增 ~506 行：CSS ~115 / HTML ~185 / JS `consoleExtras()` ~205）。

**代碼組織（與設計 §6.2 一致）**
- `function consoleCore()`（原 `consoleApp` 整體改名，0 邏輯改動）+ `function consoleExtras()`（新）+ `function consoleApp(){ return Object.assign(consoleCore(), consoleExtras()); }`。
- 核心最小補丁 8 處：`connectBridge` 末尾掛 `loadTemplates()+startMapPolling()`；demo `init` 末尾 `loadTemplates()`；compose `dispatch()`→`dispatchChecked()`；`runManual` 去掉 bridgeMode 早退；`openOutput/dispatchReal/cancelReal` 補 `X-ArcGIS-Bridge:1`；`saveTemplate` 改走範本 store；`useTemplate` 支援載入 steps；awaiting 場景補靜態 risk。

**掉過的坑（重要教訓）**
1. `Object.assign` 會把 getter **求值成靜態快照**——extras 的 `mapLayers/stepCards/sfNote` 必須寫成方法（模板裡帶 `()` 調用），否則 Alpine 不會響應式更新。
2. Alpine `x-show` **不阻止內部表達式求值**：容器隱藏時 `map.data.layers.length` 仍會對 null 求值報錯 → 用 `mapLayers()` 方法防護。
3. `file://` 被 playwright-cli 封鎖 → demo 模式用臨時 `python -m http.server`（非 8765 端口）驗證；`document.body._x_dataStack[0]` 是接入 Alpine 實例的調試捷徑。

**真機驗收結果（瀏覽器實測，橋接 :8765）**
- 地圖感知：條顯示 `blank_seed.mxd · 圖層 2 · 要素 4 · CRS 4326 · ⟳ hh:mm（快取 Ns）`，面板列出 TRACE_~1 / audit_points_ascii 真實圖層行，手動刷新正常；**0 JS console 錯誤**。
- info 級全鏈：dispatchChecked → plan → 風險盤（level=info, digest 1ea7b816）→ 單擊核准 → `/api/execute` → 真機 ArcMap run **succeeded**（buffer_output_102014_042.shp，15.2s）。
- run→範本：抽屜「存為範本」POST {run_id,name} → 服務端重建 steps（input_layer/output_path/distance）→ 「手動工作流」範本下拉載入編輯器成功。
- danger 兩級確認：手動適配器送 output=既有 trace_points3.shp → plan 回 **danger**（原因：輸出路徑已存在——真機閘門將拒絕執行（OUTPUT_EXISTS）或覆寫既有檔案）→ 首擊僅武裝（出現核准者+確認文字兩個輸入，未發送 execute）→ 錯誤確認文字被前端攔截、托盤保持打開 → 關閉不執行。
- demo 六態回歸：`?state=approval` 下 awaiting 卡顯示靜態風險摘要（警告/受影響/規範#）、抽屜 3 張等待態步驟卡、compose 演示鏈 registered→decomposed→awaiting 正常，地圖條/風險盤自動隱藏。
- 證據截圖：`gui-redesign/final/shots/live-v2/`（6 張）。

**與設計的偏差（如實記錄）**
1. 新增實際 ~506 行，超出設計文檔 ≤300 預算（mapstate 圖層行/風險盤/抽屜表單在單檔風格下偏長）；如需壓縮，優先合并 `.rk-*` 與 `.sf-*` 規則、HTML 模板改單行。
2. danger 級最終 execute 未在驗收中點擊（避免覆寫 trace_points3.shp 測試夹具）——只驗到武裝態+攔截；服務端 400 契約（confirm_text）由前端武裝介面與既有冒煙覆蓋。
3. editor-head「存為範本」為即存（自動命名「手動範本 · N 步」），未做表單中間態（抽屜入口有完整表單）。
4. `approveRisk` 的三個前端攔截（核准者空/確認文字錯/危險未武裝）同步寫入持久錯誤條 `.err-strip`，符合專案 S6「錯誤不能只有 2.6s toast」的既有教訓。

---

## 附錄 B · v3 UI 重設計落地（2026-10-18 下午，對應用戶反饋「UI 效果不理想」）

**檔案**：`gui-redesign/final/arcgis-console.html`（1952 → 2058 行，備份 `arcgis-console.v2-backup.html` 已留在同目錄）

**改動區塊（行號為改後）**

| 規格 | 內容 | 位置 |
|------|------|------|
| Bug fix | init() `bridge = (...) && !q.has('state')`——?state 演示態永遠優先於橋接埠 | JS init |
| A | :root 令牌重寫（三級面板 --panel/2/3、--line/--border-soft、語義色 green/red/blue + *-soft、r-lg/md/sm、sh-1/2/3） | CSS 7-21 |
| B | 卡片=10px 圓角+1px 邊+sh-1；按鈕 6px 圓角+過渡；::-webkit-scrollbar 細滾動條（10px/thumb #2E343C） | CSS 23-31 |
| C | .signal-band(52→50px) 與 .map-strip 合成一列：MAP 段移入 header（workspaces 後、band-meters 前），行內膠囊樣式；workspaces 改分段控制（膠囊容器、99px 圓角、選中琥珀底）；四 meter 改膠囊；runtime/arcpy 兩 meter 加 `x-show="!bridgeMode"` | CSS 33-54 / HTML 454-482 |
| D | Idle hero：`.empty-slot` 升級置中 hero 卡（520px、panel 底、lg 圓角、sh-2）+ 2 個範例指令膠囊；`heroExamples()/useExample()` 兩方法 + input `x-ref="cmdInput"` | CSS 58-83 / HTML 540-553 / JS extras |
| E | .risk-tray → position:fixed;inset:0;z-index:60 居中模態卡（.rk-card max-580px、12px 圓角、sh-3、等級頂邊框 3px：info 藍/warn 琥珀/danger 紅）；輸出路徑改 .rk-outpath 塊；入場動畫換 rkIn 淡入+微縮放；input focus 琥珀環；.btn.danger.solid 實心 | CSS 324-393 / HTML 1005-1050 |
| F | compose padding 14x20、input 14px、field:focus-within 琥珀邊+3px 柔環、send 8px 圓角+28px 左右距、input 右側「⏎ 送出」hint（x-show nl） | CSS 251-290 / HTML 1070-1080 |
| G | .logs max-height 238→170 且 overflow-y:auto | CSS 236 |
| H | nl 抽屜空態 `.drawer-empty`（◈ 圖示＋「尚未選定運行」＋說明） | CSS 436-440 / HTML 806-814 |
| I | editor-head 內聯琥珀長句 → `.chip-note` 徽章「真機 · plan 核准後執行」 | CSS 441-443 / HTML 712 |
| J | station.on 頂部 2px 琥珀 accent；chip 8px 圓角+hover 上浮；focus-run 10px 圓角；fhead tag 膠囊；axis/evmark 線條柔化；sf-card 左 accent 3px；toast #20262D 深色膠囊；err-strip red-soft；所有 input focus 統一琥珀環；rk-badge 換新語義色 | CSS 419-449 |

**約束遵守**：script 邏輯僅允許的兩處（init bug fix + heroExamples/useExample）；幾何常數（chip 144/focus-run 300/axis top 496/.band relative/x-ref focusPanel/toast x-transition）未動；全部鉤子 class 保留；繁體中文與琥珀主色不變；2058 行 ≤ ~2200。

**驗證結果（managed node + playwright-core）**
- `verify_responsive.js`：1280×720 / 1366×768 / 1920×1080 三視窗 `jsErrors: 0`、`hScroll: false`、`.map-strip` 仍 `offsetParent!==null`（verify_responsive 斷言通過，合併後 header 高度 50px）。
- `verify_v2_fix.js`：ALL PASS——含上一輪 dispatchReal 假受理修復複跑（抽屜「再跑一次」→ 風險盤 → 新 planDigest → run B `succeeded cd9ea233`）、mapstrip 真實圖層（`MAP blank_seed.mxd 圖層 2 要素 4`）、0 console 錯誤。
- 三點驗收（新增 `bridge/tools/accept_v3_redesign.cjs`，20 項全 PASS）：(a) `/?bridge=1` 0 pageerror、hero+範例膠囊可見、header 50px、連接 toast 留痕；(b) `/?state=approval`（橋接埠）顯示演示場景：3 runs、bridgeMode=false、MAP 隱藏、AGENT·GPT-5 顯示、無「正在連接」toast、selected=71d2 awaiting 卡；(c) 風險模態：fill+send → .risk-tray 可見且含 .rk-card、覆蓋層 rgba(8,10,12,.62)、卡片雙軸居中（560px）、等級頂邊框 3px、標題/輸出路徑在卡內、「退回修改」關閉、0 error。
- demo 六態回歸（running/approval/failed/cancelled/idle/manual）：6/6 PASS，0 pageerror。
- 靜態斷言 40/40（鉤子/幾何/令牌/規格點/dispatch 鏈）。
- 證據截圖：`gui-redesign/final/shots/live-v2/v3-bridge-hero.png`、`v3-demo-approval.png`、`v3-risk-modal.png`。

**踩坑記錄**
1. 垂直居中斷言一度 FAIL（dyCenter=7px）——非佈局問題：`.rk-card` 入場動畫 rkIn 的 `translateY(8px)` 量測時未播完；等待 400ms 後 dx/dy 均為 0。教訓：測 transform 入場動畫元素前必須等動畫幀結束。
2. 覆寫層級陷阱：v3 潤色規則初版插在原規則之前會被後定義覆蓋（如 .focus-run 3px→lg 圓角失效）——追加到 </style> 前統一收口。
3. 舊硬編 rgba 色值（232,116,62 / 110,156,200 / 217,98,43）隨新紅色 E85C5C 全局替換為 rgba(232,92,92,·)/rgba(94,155,214,·)，避免深色底上殘留色偏。
