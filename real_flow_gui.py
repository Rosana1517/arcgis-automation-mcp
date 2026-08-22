"""可攜式 GUI 冒煙測試入口：tkinter 對話框，供 PyInstaller 打包成獨立 exe 用。

補上 real_flow_cli.py 的坑：console 用 `set /p` 接中文字在不同 codepage 之間
會亂碼（已實測踩到），tkinter 的文字框走 Unicode，不受 console codepage 影響，
是更可靠的輸入管道。跟 real_flow_cli.py 一樣不是 v1 正式對外介面，只服務
「把核心流程搬到另一台機器上、給不熟命令列的人手動驗證」這個具體需求。

跑法（開發機，未打包）：
    python real_flow_gui.py

打包成 exe：見 build_exe.ps1（用 --windowed，雙擊不會跳出 console 黑窗）。
"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext

from real_flow_core import run_flow


class SmokeTestGUI:
    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._log_queue: queue.Queue[str] = queue.Queue()
        self._worker: threading.Thread | None = None

        root.title("ArcGIS 自動化")
        root.geometry("720x560")

        self._project_path_var = tk.StringVar()
        self._image_path_var = tk.StringVar()

        self._build_input_row("目標 .mxd / .aprx 路徑：", self._project_path_var, self._browse_project)
        self._build_input_row("範例圖面路徑（可留空）：", self._image_path_var, self._browse_image)

        tk.Label(root, text="需求描述文字：").pack(anchor="w", padx=8)
        self._text_box = tk.Text(root, height=4)
        self._text_box.pack(fill="x", padx=8, pady=(0, 8))

        self._run_button = tk.Button(root, text="執行", command=self._on_run_clicked)
        self._run_button.pack(pady=(0, 8))

        tk.Label(root, text="執行紀錄：").pack(anchor="w", padx=8)
        self._log_box = scrolledtext.ScrolledText(root, state="disabled")
        self._log_box.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        self._poll_log_queue()

    def _build_input_row(self, label: str, var: tk.StringVar, browse_cmd) -> None:
        frame = tk.Frame(self._root)
        frame.pack(fill="x", padx=8, pady=(8, 0))
        tk.Label(frame, text=label, width=22, anchor="w").pack(side="left")
        tk.Entry(frame, textvariable=var).pack(side="left", fill="x", expand=True)
        tk.Button(frame, text="瀏覽...", command=browse_cmd).pack(side="left", padx=(4, 0))

    def _browse_project(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("ArcGIS 專案檔", "*.mxd *.aprx"), ("所有檔案", "*.*")])
        if path:
            self._project_path_var.set(path)

    def _browse_image(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("圖片", "*.png *.jpg *.jpeg"), ("所有檔案", "*.*")])
        if path:
            self._image_path_var.set(path)

    def _on_run_clicked(self) -> None:
        project_path = self._project_path_var.get().strip()
        text = self._text_box.get("1.0", "end").strip()
        image = self._image_path_var.get().strip() or None

        if not project_path:
            messagebox.showerror("缺少輸入", "請填目標 .mxd / .aprx 路徑。")
            return
        if not text and not image:
            messagebox.showerror("缺少輸入", "需求描述文字與範例圖面至少要給一個。")
            return

        self._set_running(True)
        self._clear_log()
        self._worker = threading.Thread(
            target=self._run_in_background, args=(project_path, text or None, image), daemon=True
        )
        self._worker.start()

    def _run_in_background(self, project_path: str, text: str | None, image: str | None) -> None:
        try:
            run_flow(project_path, text, image, log=self._log_queue.put)
        except Exception as exc:  # noqa: BLE001 — GUI 要能顯示任何未預期例外，不能整支崩潰消失
            self._log_queue.put(f"[未預期的錯誤] {exc!r}")
        finally:
            self._log_queue.put("__DONE__")

    def _poll_log_queue(self) -> None:
        try:
            while True:
                line = self._log_queue.get_nowait()
                if line == "__DONE__":
                    self._set_running(False)
                else:
                    self._append_log(line)
        except queue.Empty:
            pass
        self._root.after(100, self._poll_log_queue)

    def _append_log(self, line: str) -> None:
        self._log_box.configure(state="normal")
        self._log_box.insert("end", line + "\n")
        self._log_box.see("end")
        self._log_box.configure(state="disabled")

    def _clear_log(self) -> None:
        self._log_box.configure(state="normal")
        self._log_box.delete("1.0", "end")
        self._log_box.configure(state="disabled")

    def _set_running(self, running: bool) -> None:
        self._run_button.configure(state="disabled" if running else "normal", text="執行中..." if running else "執行")


def main() -> None:
    root = tk.Tk()
    SmokeTestGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
