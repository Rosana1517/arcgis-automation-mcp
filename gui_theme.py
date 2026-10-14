# -*- coding: utf-8 -*-
"""GUI 設計 token —— Painting the Past「Soft Loft」柔和色卡。

設計原則：
- 低彩度、柔和、明亮的紙灰底色，卡片以微亮白浮起，靠柔和陰影分層。
- 唯一強調色＝鼠尾草綠（取自色卡 Cottage Green / Green Tea 之間），不搶眼。
- 全介面文字一律 Microsoft JhengHei。
- 版面簡潔：少裝飾、文字不越界、留白清楚。

色卡對照（Painting the Past SOFT LOFT）：
  Pure White / Old White / Monument Grey / Pearl Grey / Cape Cod Grey / Loft
  Muslin / Canvas / Hampton Grey / Lime White / Green Tea / Cottage Green

⚠️ 相容性：本檔匯出的常數名稱不可刪除（多檔 import），僅可調整色值或新增。
"""

# ── 基底色 ───────────────────────────────────────────────────────────────────
BG      = "#E7E4D7"  # 視窗底色（Old White，溫暖紙灰）
SURFACE = "#F4F2EA"  # 卡片／按鈕底色（近 Pure White，浮於背景）
PANEL   = "#F4F2EA"  # 面板
RECESS  = "#DEDBCE"  # 內凹槽底（輸入框、log）

# ── 文字色 ───────────────────────────────────────────────────────────────────
FG    = "#474C49"  # 主要文字（柔炭綠灰，非純黑）
MUTED = "#8A8F87"  # 次要文字／標籤

# ── 強調色（柔和鼠尾草綠）────────────────────────────────────────────────────
ACCENT      = "#8E9A82"  # 主要按鈕／選取態（Cottage / Green Tea 之間）
ACCENT_DARK = "#75826A"  # 按下／hover 深色
ACCENT_GLOW = "#A6B195"  # 高光

# ── 柔和陰影色（光源左上 45°）────────────────────────────────────────────────
SHADOW_LIGHT = "#FFFFFF"  # 左上高光
SHADOW_DARK  = "#CFCCBE"  # 右下柔和暖灰陰影
INSET_LIGHT  = "#FBFAF4"  # 內凹右下高光
INSET_DARK   = "#C4C1B2"  # 內凹左上陰影

# ── 深色面板（狀態列，柔和不刺眼）────────────────────────────────────────────
DARK       = "#565B54"  # 深鼠尾灰
DARK_SLATE = "#4E534E"

# ── 次要 / 分隔 / 狀態 ────────────────────────────────────────────────────────
LIGHT  = "#DEDBCE"  # 次要按鈕底色
RULE   = "#CFCCBE"  # 分隔線
BORDER = "#BDBAAB"  # 較深分隔線
RUST   = "#9C8468"  # 破壞性操作（柔和暖褐，取自 Canvas 加深）
MOSS   = "#8E9A82"  # 成功／運作中（＝鼠尾草綠）
SCREW  = "#C4C1B2"  # （保留）
LED_ON = "#8E9A82"  # 狀態燈（綠）

# ── 進度條色 ─────────────────────────────────────────────────────────────────
PROGRESS_BG   = "#DEDBCE"  # 進度槽底色
PROGRESS_FILL = "#8E9A82"  # 進度填滿色（鼠尾草綠）

# ── 字型 token（全介面統一 Microsoft JhengHei）──────────────────────────────
FONT_CJK  = "Microsoft JhengHei"
FONT_SANS = "Microsoft JhengHei"
FONT_MONO = "Microsoft JhengHei"
