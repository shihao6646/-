"""
主窗口 — 程序主界面，包含顶部品类切换 + 6 个功能标签页
通过 tkinter 虚拟事件 <<DataChanged>> 统一协调全局刷新
"""

import tkinter as tk
from tkinter import ttk

from ui.product_tab import ProductTab
from ui.inbound_tab import InboundTab
from ui.outbound_tab import OutboundTab
from ui.query_tab import QueryTab
from ui.log_tab import LogTab
from ui.settings_tab import SettingsTab


class MainWindow:
    """主窗口类"""

    def __init__(self, dm):
        self.dm = dm
        self.root = tk.Tk()
        self.root.title("SH多品类库存管理系统1.0")
        self.root.resizable(False, False)
        self._center_window(1100, 700)

        # 设置窗口图标（兼容 PyInstaller 打包）
        try:
            import sys as _sys
            import os as _os
            if getattr(_sys, 'frozen', False):
                _base = _sys._MEIPASS
            else:
                _base = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
            _icon = _os.path.join(_base, "app_icon.ico")
            if _os.path.exists(_icon):
                self.root.iconbitmap(_icon)
        except Exception:
            pass

        style = ttk.Style()
        style.theme_use("vista")

        # === 顶部栏：品类切换 ===
        self._build_top_bar()

        # === Notebook 标签页 ===
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        self.tabs = {}
        tab_titles = [
            "商品档案",
            "入库管理",
            "出库管理",
            "库存查询",
            "操作日志",
            "系统设置",
        ]
        for title in tab_titles:
            frame = ttk.Frame(self.notebook, padding=10)
            self.notebook.add(frame, text=title)
            self.tabs[title] = frame

        # 初始化各标签页
        self._init_tabs()

        # 绑定全局数据变更事件
        self.root.bind("<<DataChanged>>", self._on_data_changed)
        # 绑定品类变更事件
        self.root.bind("<<CategoryChanged>>", self._on_category_changed)
        # 绑定标签页切换
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

    def _center_window(self, width, height):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - width) // 2
        y = (sh - height) // 2
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def _build_top_bar(self):
        """构建顶部品类切换栏"""
        top_bar = ttk.Frame(self.root)
        top_bar.pack(fill="x", padx=10, pady=(8, 2))

        ttk.Label(top_bar, text="当前品类：", font=("微软雅黑", 10)).pack(side="left")

        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(
            top_bar, textvariable=self.category_var,
            width=20, state="readonly", font=("微软雅黑", 10)
        )
        self.category_combo.pack(side="left", padx=(5, 10))
        self.category_combo.bind("<<ComboboxSelected>>", self._on_category_select)

        # 当前品类提示
        self.category_hint = ttk.Label(
            top_bar, text="", font=("微软雅黑", 9),
            foreground="#888888"
        )
        self.category_hint.pack(side="left", padx=(10, 0))

    def refresh_category_combo(self):
        """刷新品类下拉列表"""
        cats = self.dm.get_categories()
        names = [c["品类名称"] for c in cats]
        self.category_combo["values"] = names
        if self.dm.current_category and self.dm.current_category in names:
            self.category_combo.set(self.dm.current_category)
        elif names:
            self.dm.current_category = names[0]
            self.category_combo.set(names[0])
        self.category_hint.config(
            text=f"当前：{self.dm.current_category}"
        )

    def _on_category_select(self, event=None):
        """用户切换品类"""
        new_cat = self.category_var.get().strip()
        if new_cat and new_cat != self.dm.current_category:
            self.dm.current_category = new_cat
            self.category_hint.config(text=f"当前：{new_cat}")
            # 刷新所有标签页
            self._on_data_changed()

    def _init_tabs(self):
        """初始化各标签页"""
        self.product_tab = ProductTab(self.tabs["商品档案"], self.dm)
        self.inbound_tab = InboundTab(self.tabs["入库管理"], self.dm)
        self.outbound_tab = OutboundTab(self.tabs["出库管理"], self.dm)
        self.query_tab = QueryTab(self.tabs["库存查询"], self.dm)
        self.log_tab = LogTab(self.tabs["操作日志"], self.dm)
        self.settings_tab = SettingsTab(self.tabs["系统设置"], self.dm)
        # 初始化时刷新品类下拉
        self.refresh_category_combo()

    def _on_data_changed(self, event=None):
        """全局数据变更：刷新所有标签页"""
        try:
            self.product_tab._refresh_treeview()
            self.inbound_tab.refresh_data()
            self.outbound_tab.refresh_data()
            self.query_tab._refresh_data()
            self.log_tab._refresh_data()
            self.root.update_idletasks()
        except Exception:
            try:
                self.log_tab._refresh_data()
            except Exception:
                pass

    def _on_category_changed(self, event=None):
        """品类列表变更后刷新下拉"""
        self.refresh_category_combo()
        self._on_data_changed()

    def _on_tab_changed(self, event):
        tab_title = self.notebook.tab(self.notebook.select(), "text")
        if tab_title == "入库管理":
            self.inbound_tab.refresh_data()
        elif tab_title == "出库管理":
            self.outbound_tab.refresh_data()

    def run(self):
        self.root.mainloop()
