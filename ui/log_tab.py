"""
操作日志标签页 — 查看所有日志、清空日志、按品类筛选

布局：
  - 顶部：品类筛选下拉 + 刷新/清空按钮
  - 中部：日志列表 Treeview（时间、操作类型、操作员、品类、详情）
"""

import tkinter as tk
from tkinter import ttk, messagebox


class LogTab:
    """操作日志标签页"""

    LOG_COLUMNS = ("时间", "操作类型", "操作员", "品类", "详情")
    LOG_COL_WIDTHS = (150, 90, 80, 80, 400)

    def __init__(self, parent_frame, dm):
        self.dm = dm
        self.parent = parent_frame

        for w in parent_frame.winfo_children():
            w.destroy()

        self._build_ui()
        self._refresh_data()

    # ------------------------------------------------------------------
    # 构建界面
    # ------------------------------------------------------------------

    def _build_ui(self):
        """构建界面"""
        title = ttk.Label(self.parent, text="操作日志", font=("微软雅黑", 12, "bold"))
        title.pack(anchor="w", pady=(0, 5))

        # 筛选栏
        filter_frame = ttk.Frame(self.parent)
        filter_frame.pack(fill="x", pady=(0, 8))
        ttk.Label(filter_frame, text="按品类筛选：").pack(side="left")
        self.cat_filter_var = tk.StringVar(value="全部")
        self.cat_filter_combo = ttk.Combobox(
            filter_frame, textvariable=self.cat_filter_var,
            width=15, state="readonly"
        )
        self.cat_filter_combo.pack(side="left", padx=(5, 0))
        self.cat_filter_combo.bind("<<ComboboxSelected>>", lambda e: self._refresh_data())

        # Treeview 框架
        tree_frame = ttk.Frame(self.parent)
        tree_frame.pack(fill="both", expand=True)

        v_scroll = ttk.Scrollbar(tree_frame, orient="vertical")
        v_scroll.pack(side="right", fill="y")

        h_scroll = ttk.Scrollbar(tree_frame, orient="horizontal")
        h_scroll.pack(side="bottom", fill="x")

        self.tree = ttk.Treeview(
            tree_frame,
            columns=self.LOG_COLUMNS,
            show="headings",
            yscrollcommand=v_scroll.set,
            xscrollcommand=h_scroll.set,
            height=25,
        )
        self.tree.pack(fill="both", expand=True)

        v_scroll.config(command=self.tree.yview)
        h_scroll.config(command=self.tree.xview)

        for col, width in zip(self.LOG_COLUMNS, self.LOG_COL_WIDTHS):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=width, minwidth=60, anchor="w")

        # 按钮
        btn_frame = ttk.Frame(self.parent)
        btn_frame.pack(fill="x", pady=(10, 0))

        ttk.Button(
            btn_frame, text="刷新日志", command=self._refresh_data, width=12
        ).pack(side="left", padx=5)
        ttk.Button(
            btn_frame, text="清空日志", command=self._clear_logs, width=12
        ).pack(side="right", padx=5)

    # ------------------------------------------------------------------
    # 数据操作
    # ------------------------------------------------------------------

    def _refresh_data(self):
        """刷新日志列表"""
        # 刷新品类筛选下拉
        cats = self.dm.get_categories()
        cat_names = ["全部"] + [c["品类名称"] for c in cats]
        self.cat_filter_combo["values"] = cat_names
        if not self.cat_filter_var.get() or self.cat_filter_var.get() not in cat_names:
            self.cat_filter_combo.set("全部")

        selected_cat = self.cat_filter_var.get()

        for row in self.tree.get_children():
            self.tree.delete(row)

        logs = self.dm.read_json(self.dm.log_file)
        # 按品类筛选
        if selected_cat and selected_cat != "全部":
            logs = [log for log in logs if log.get("品类", "") == selected_cat]

        # 倒序显示（最新在顶部）
        for log in reversed(logs):
            values = [
                log.get("时间", ""),
                log.get("操作类型", ""),
                log.get("操作员", ""),
                log.get("品类", ""),
                log.get("详情", ""),
            ]
            self.tree.insert("", "end", values=values)

        # 显示总条数
        cols_count = len(self.LOG_COLUMNS)
        summary = [""] * cols_count
        summary[0] = f"共 {len(logs)} 条记录"
        self.tree.insert("", "end", values=tuple(summary))
        self.tree.item(self.tree.get_children()[-1], tags=("summary",))
        self.tree.tag_configure("summary", foreground="gray")

    def _clear_logs(self):
        """清空所有日志"""
        confirm = messagebox.askyesno(
            "确认清空",
            "确定要清空所有操作日志吗？\n此操作不可撤销！",
            icon="warning"
        )
        if not confirm:
            return

        proceed = messagebox.askyesno(
            "再次确认",
            "清空后日志将永久丢失，确定要继续吗？",
            icon="warning"
        )
        if not proceed:
            return

        self.dm.write_json(self.dm.log_file, [])
        self._refresh_data()
        messagebox.showinfo("成功", "所有操作日志已清空")
