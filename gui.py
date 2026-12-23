#!/usr/bin/env python3
"""5000choyen 中文迷因图生成器 GUI 入口（上黑下宋，透明背景输出）。

Copyright (C) 2026 LadyTequila

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""

from __future__ import annotations

import ctypes
import queue
import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from choyen import (
    DEFAULT_BOTTOM_TEXT,
    DEFAULT_TOP_TEXT,
    RES_DIR,
    save_image,
)

_INVALID_FILENAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def enable_windows_dpi_awareness() -> None:
    """在 Windows 高分屏上启用 DPI 感知，避免界面模糊。"""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def build_default_filename(top: str, bottom: str, max_length: int = 100) -> str:
    """根据输入文本拼接合法的 Windows 默认文件名（不含扩展名）。"""
    raw = f"{top.strip()}{bottom.strip()}"
    sanitized = _INVALID_FILENAME_RE.sub("_", raw).strip(" .")
    if len(sanitized) > max_length:
        sanitized = sanitized[:max_length].rstrip(" .")
    if not sanitized:
        return "5000兆元"
    if sanitized.upper() in _WINDOWS_RESERVED_NAMES:
        sanitized = f"_{sanitized}"
    return sanitized


def _default_save_dir() -> Path:
    desktop = Path.home() / "Desktop"
    return desktop if desktop.is_dir() else Path.home()


class ChoyenApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self._busy = False
        self._last_dir = _default_save_dir()
        self._result_queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self.root.title("5000choyen")
        self.root.resizable(False, False)

        icon_path = RES_DIR / "app.ico"
        if icon_path.is_file():
            try:
                self.root.iconbitmap(default=str(icon_path))
            except tk.TclError:
                pass

        self._setup_style()
        self._build_ui()
        self._center_window()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Return>", lambda _e: self._on_confirm())
        self.root.bind("<KP_Enter>", lambda _e: self._on_confirm())
        self.root.bind("<Escape>", lambda _e: self._on_close())

        self.entry_top.focus_set()
        self.entry_top.select_range(0, tk.END)

    def _setup_style(self) -> None:
        style = ttk.Style(self.root)
        if "vista" in style.theme_names():
            style.theme_use("vista")

        default_font = ("Microsoft YaHei UI", 10)
        self.root.option_add("*Font", default_font)

        style.configure("TLabel", font=default_font)
        style.configure("TRadiobutton", font=default_font)
        style.configure("TEntry", font=default_font, padding=(6, 4))
        style.configure("TButton", font=default_font, padding=(14, 5))

    def _build_ui(self) -> None:
        container = ttk.Frame(self.root, padding=(22, 18, 22, 16))
        container.grid(row=0, column=0, sticky="nsew")
        container.columnconfigure(1, weight=1)

        self.var_top = tk.StringVar(value=DEFAULT_TOP_TEXT)
        self.var_bottom = tk.StringVar(value=DEFAULT_BOTTOM_TEXT)
        self.var_align = tk.StringVar(value="default")

        ttk.Label(container, text="第一行：").grid(
            row=0, column=0, sticky="e", padx=(0, 8), pady=(0, 12)
        )
        self.entry_top = ttk.Entry(container, textvariable=self.var_top, width=32)
        self.entry_top.grid(row=0, column=1, sticky="ew", pady=(0, 12))

        ttk.Label(container, text="第二行：").grid(
            row=1, column=0, sticky="e", padx=(0, 8), pady=(0, 12)
        )
        self.entry_bottom = ttk.Entry(container, textvariable=self.var_bottom, width=32)
        self.entry_bottom.grid(row=1, column=1, sticky="ew", pady=(0, 12))

        ttk.Label(container, text="对齐：").grid(
            row=2, column=0, sticky="e", padx=(0, 8), pady=(0, 16)
        )
        align_bar = ttk.Frame(container)
        align_bar.grid(row=2, column=1, sticky="w", pady=(0, 16))

        self.align_buttons: list[ttk.Radiobutton] = []
        for idx, (label, value) in enumerate(
            (("左对齐", "left"), ("默认", "default"), ("右对齐", "right"))
        ):
            rb = ttk.Radiobutton(
                align_bar, text=label, value=value, variable=self.var_align
            )
            rb.pack(side="left", padx=(0, 16 if idx < 2 else 0))
            self.align_buttons.append(rb)

        btn_bar = ttk.Frame(container)
        btn_bar.grid(row=3, column=0, columnspan=2, sticky="e")

        self.btn_confirm = ttk.Button(
            btn_bar, text="确定", width=9, command=self._on_confirm
        )
        self.btn_confirm.pack(side="left")

    def _center_window(self) -> None:
        self.root.update_idletasks()
        w = self.root.winfo_reqwidth()
        h = self.root.winfo_reqheight()
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - w) // 2)
        y = max(0, (screen_h - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"
        self.entry_top.configure(state=state)
        self.entry_bottom.configure(state=state)
        for rb in self.align_buttons:
            rb.configure(state=state)
        self.btn_confirm.configure(state=state)
        self.root.configure(cursor="watch" if busy else "")

    def _on_close(self) -> None:
        if self._busy:
            return
        self.root.destroy()

    def _on_confirm(self) -> None:
        if self._busy:
            return

        top = self.var_top.get()
        bottom = self.var_bottom.get()
        if not top.strip() and not bottom.strip():
            messagebox.showwarning(
                "提示", "第一行和第二行不能同时为空。", parent=self.root
            )
            self.entry_top.focus_set()
            return

        default_stem = build_default_filename(top, bottom)
        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="保存图片",
            initialdir=str(self._last_dir),
            initialfile=f"{default_stem}.png",
            defaultextension=".png",
            filetypes=[
                ("PNG 图片（透明背景）", "*.png"),
                ("WebP 图片（透明背景）", "*.webp"),
            ],
        )
        if not selected:
            return

        output_path = Path(selected)
        self._last_dir = output_path.parent
        align = self.var_align.get()
        self._set_busy(True)

        worker = threading.Thread(
            target=self._run_generate,
            args=(top, bottom, align, output_path),
            daemon=True,
        )
        worker.start()
        self.root.after(30, self._poll_worker_queue)

    def _run_generate(
        self, top: str, bottom: str, align: str, output_path: Path
    ) -> None:
        try:
            saved = save_image(
                top=top, bottom=bottom, align=align, output_path=output_path
            )
        except Exception as exc:
            self._result_queue.put(("error", exc))
            return
        self._result_queue.put(("ok", saved))

    def _poll_worker_queue(self) -> None:
        try:
            status, payload = self._result_queue.get_nowait()
        except queue.Empty:
            if self._busy:
                self.root.after(30, self._poll_worker_queue)
            return

        if status == "ok":
            self._on_generate_success(payload)  # type: ignore[arg-type]
        else:
            self._on_generate_error(payload)  # type: ignore[arg-type]

    def _on_generate_success(self, saved_path: Path) -> None:
        self._set_busy(False)
        messagebox.showinfo(
            "保存成功",
            f"图片已保存到：\n{saved_path}",
            parent=self.root,
        )

    def _on_generate_error(self, exc: Exception) -> None:
        self._set_busy(False)
        messagebox.showerror(
            "生成失败",
            f"无法生成或保存图片：\n{exc}",
            parent=self.root,
        )


def main() -> int:
    enable_windows_dpi_awareness()
    root = tk.Tk()
    ChoyenApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
