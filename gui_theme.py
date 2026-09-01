# -*- coding: utf-8 -*-
"""GUI 配色常數。

原本 gui_layout.py 與 gui_widgets.py 各自維護一份同值的色票，而且縮寫還不一致
（_ACC vs _ACCENT、_LIT vs _LIGHT），改配色時很容易只改到一邊。統一放這裡，
兩邊都從這裡 import。
"""

FG = "#3d2b1f"       # 主要文字
BG = "#f5efe6"       # 視窗底色
SURFACE = "#faf6ef"  # 卡片／輸入框底色
ACCENT = "#4a7c6f"   # 強調色（標題、主要按鈕）
LIGHT = "#e8dcc8"    # 次要按鈕底色／選取態
MUTED = "#7a6652"    # 說明文字
BORDER = "#b8a08a"   # 框線
DARK = "#4a3520"     # 頁首／狀態列底色
RUST = "#8b3a3a"     # 破壞性操作（清除）
MOSS = "#5a7247"
RULE = "#c9b99a"     # 分隔線
