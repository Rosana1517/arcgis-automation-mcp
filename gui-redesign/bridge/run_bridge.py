# -*- coding: utf-8 -*-
"""真機聯動橋接服務（GUI ⟷ ArcMap 10.4.1）——啟動入口。

這是 GUI 與真機之間的唯一後端整合面，嚴格遵守 `GUI_BACKEND_CONTRACTS.md` 的紅線：
- 前端（HTML/Alpine）只透過這裡的 REST 查詢 / 命令，絕不直接讀 RunStore sqlite、
  不 import arcpy、不解析 worker stdout；
- 後端負責組裝 `composition_root.build_buffer_orchestrator`，並把 RunStore
  的有序事件轉成 GUI 可直接渲染的 JSON。worker 子行程跑在 ArcMap 自帶的 Python 2.7。

端點（2026-10-18 安全加固後；兩段式執行）：
  GET  /                       → 伺服 prototype 頁面（arcgis-console.html）
  GET  /vendor/alpine.min.js   → Alpine.js
  GET  /api/environment        → Q1 EnvironmentStatus（含 ArcPy 版本 / 授權，真機探測）
  GET  /api/runs               → Q5 RunState 清單 + 每個 run 的有序 events（含 spec 規格側表）
  GET  /api/runs/<rid>/events?after=<seq> → 增量 events（after=最後 seq）
  GET  /api/mapstate           → 地圖感知快照（圖層/要素數/坐標系；TTL 60s；basename 級）
  GET  /api/templates          → 工作流範本清單（純資料 JSON，reload 重校驗）
  GET  /api/diagnostics        → 排障快照（取消語義／佇列／鎖；GUI 不消費）
  POST /api/preview            → C4 preview：{arguments} → {digest, arguments}
  POST /api/plan               → 預覽+風險分級：{text?|arguments?} → {digest, arguments, risk, label}
  POST /api/execute            → C4 execute：{arguments, preview_digest, approved_by, label?,
                                approve_text?}——digest 必帶（G-A1）；danger 須 approve_text（G-A2）
  POST /api/dispatch           → 相容端點：自然語言 → 預覽+風險（不再自動執行）
  POST /api/templates          → 存範本：{run_id|name/steps, ...}（純資料契約校驗）
  POST /api/cancel             → C6 CancelRunCommand：{run_id} → {result}
  POST /api/reveal             → {path} → 在檔案總管選取輸出檔（限工作區邊界內）

護欄（security-audit-2026-10-18.md）：Host 白名單 + POST 自定義頭 X-ArcGIS-Bridge:1 +
請求體上限 1MB；執行一律兩段式（先 plan/preview 拿 digest，再 execute），危險級風險
必須帶 typed confirmation。執行在背景執行緒進行，HTTP 服務保持回應，前端以輪詢
/api/runs 取得即時事件流。分層：`jobs.py`／`probes.py`／`risk.py`／`templates.py`／
`store_meta.py`／`service.py`（業務／RunStore）＋ `http_api.py`（路由），本檔只負責啟動。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from http_api import main  # noqa: E402

if __name__ == "__main__":
    main()
