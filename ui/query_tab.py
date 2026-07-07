"""
库存查询标签页 — 库存总览、模糊搜索、低库存预警标红、Excel 导出

布局：
  - 顶部：搜索栏（关键词 + 分类筛选 + 搜索/重置按钮）
  - 中部：库存总览 Treeview（低库存标红）
  - 底部：导出按钮（导出库存 / 导出入库 / 导出出库）
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox

from modules.product_manager import CATEGORIES, search_products
from modules.exporter import (
    export_stock_to_excel, export_inbound_to_excel, export_outbound_to_excel
)


class QueryTab:
    """库存查询标签页"""

    STOCK_COLUMNS = ("商品编号", "商品名称", "规格", "分类", "单位", "单价", "当前库存", "最低库存预警值")
    STOCK_COL_WIDTHS = (80, 120, 100, 60, 50, 70, 80, 100)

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
        # 顶部：搜索栏
        self._build_search_bar()

        # 中部：库存列表
        self._build_stock_list()

        # 统计栏
        self._build_stats_bar()

        # 底部：导出按钮
        self._build_export_buttons()

    def _build_search_bar(self):
        """构建搜索栏"""
        search_frame = ttk.LabelFrame(self.parent, text="搜索筛选", padding=10)
        search_frame.pack(fill="x", pady=(0, 10))

        # 关键词
        ttk.Label(search_frame, text="关键词：").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.keyword_var = tk.StringVar()
        self.keyword_entry = ttk.Entry(search_frame, textvariable=self.keyword_var, width=25)
        self.keyword_entry.grid(row=0, column=1, padx=5, pady=5, sticky="w")
        self.keyword_entry.bind("<Return>", lambda e: self._do_search())

        # 分类筛选
        ttk.Label(search_frame, text="分类：").grid(row=0, column=2, padx=5, pady=5, sticky="w")
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(
            search_frame, textvariable=self.category_var,
            values=["全部"] + CATEGORIES, width=10, state="readonly"
        )
        self.category_combo.grid(row=0, column=3, padx=5, pady=5, sticky="w")
        self.category_combo.set("全部")

        # 按钮
        ttk.Button(search_frame, text="搜索", command=self._do_search, width=8).grid(
            row=0, column=4, padx=10
        )
        ttk.Button(search_frame, text="重置", command=self._reset_search, width=8).grid(
            row=0, column=5
        )

    def _build_stock_list(self):
        """构建库存列表 Treeview"""
        list_frame = ttk.Frame(self.parent)
        list_frame.pack(fill="both", expand=True)

        v_scroll = ttk.Scrollbar(list_frame, orient="vertical")
        v_scroll.pack(side="right", fill="y")

        h_scroll = ttk.Scrollbar(list_frame, orient="horizontal")
        h_scroll.pack(side="bottom", fill="x")

        self.tree = ttk.Treeview(
            list_frame,
            columns=self.STOCK_COLUMNS,
            show="headings",
            yscrollcommand=v_scroll.set,
            xscrollcommand=h_scroll.set,
            height=22,
        )
        self.tree.pack(fill="both", expand=True)

        v_scroll.config(command=self.tree.yview)
        h_scroll.config(command=self.tree.xview)

        for col, width in zip(self.STOCK_COLUMNS, self.STOCK_COL_WIDTHS):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=width, minwidth=60, anchor="center")

        # 配置低库存标红样式
        self.tree.tag_configure("low_stock", foreground="red")

    def _build_stats_bar(self):
        """构建底部统计栏"""
        self.stats_var = tk.StringVar(value="准备就绪")
        stats_bar = ttk.Label(
            self.parent,
            textvariable=self.stats_var,
            font=("微软雅黑", 9),
            foreground="#555555",
            anchor="w",
            padding=(5, 5),
        )
        stats_bar.pack(fill="x", pady=(5, 0))

    def _build_export_buttons(self):
        """构建导出按钮"""
        btn_frame = ttk.Frame(self.parent)
        btn_frame.pack(fill="x", pady=(10, 0))

        ttk.Button(
            btn_frame, text="导出全部库存（Excel）",
            command=self._export_stock, width=20
        ).pack(side="left", padx=5)
        ttk.Button(
            btn_frame, text="导出入库记录（Excel）",
            command=self._export_inbound, width=20
        ).pack(side="left", padx=5)
        ttk.Button(
            btn_frame, text="导出出库记录（Excel）",
            command=self._export_outbound, width=20
        ).pack(side="left", padx=5)

    # ------------------------------------------------------------------
    # 搜索
    # ------------------------------------------------------------------

    def _do_search(self):
        """执行搜索"""
        keyword = self.keyword_var.get().strip()
        category = self.category_var.get().strip()
        if category == "全部":
            category = ""

        products = search_products(self.dm, keyword, category)

        # 刷新 Treeview
        for row in self.tree.get_children():
            self.tree.delete(row)

        total_stock = 0
        low_count = 0

        for p in products:
            values = [p.get(col, "") for col in self.STOCK_COLUMNS]
            item_id = self.tree.insert("", "end", values=values)

            # 低库存标红
            try:
                stock_val = float(p.get("当前库存", 0) or 0)
                total_stock += stock_val
                warning = float(p.get("最低库存预警值", 0) or 0)
                if warning > 0 and stock_val < warning:
                    self.tree.item(item_id, tags=("low_stock",))
                    low_count += 1
            except (ValueError, TypeError):
                pass

        # 更新统计栏
        cat_name = self.dm.current_category or "全部"
        self.stats_var.set(
            f"品类: {cat_name}  |  共 {len(products)} 个商品  |  总库存: {int(total_stock)} 件  |  "
            f"低库存预警: {low_count} 个  |  库存充足: {len(products) - low_count} 个"
        )

    def _reset_search(self):
        """重置搜索"""
        self.keyword_var.set("")
        self.category_combo.set("全部")
        self._refresh_data()

    # ------------------------------------------------------------------
    # 刷新
    # ------------------------------------------------------------------

    def _refresh_data(self):
        """刷新全部数据（等同无关键词搜索）"""
        self._do_search()

    # ------------------------------------------------------------------
    # 导出
    # ------------------------------------------------------------------

    def _export_stock(self):
        """导出库存到 Excel"""
        try:
            filepath = export_stock_to_excel(self.dm)
            messagebox.showinfo("导出成功", f"库存数据已导出至：\n{filepath}")
        except ImportError as e:
            messagebox.showerror("导出失败", str(e))
        except Exception as e:
            messagebox.showerror("导出失败", f"导出过程中出现错误：\n{e}")

    def _export_inbound(self):
        """导出入库记录到 Excel"""
        try:
            filepath = export_inbound_to_excel(self.dm)
            messagebox.showinfo("导出成功", f"入库记录已导出至：\n{filepath}")
        except ImportError as e:
            messagebox.showerror("导出失败", str(e))
        except Exception as e:
            messagebox.showerror("导出失败", f"导出过程中出现错误：\n{e}")

    def _export_outbound(self):
        """导出出库记录到 Excel"""
        try:
            filepath = export_outbound_to_excel(self.dm)
            messagebox.showinfo("导出成功", f"出库记录已导出至：\n{filepath}")
        except ImportError as e:
            messagebox.showerror("导出失败", str(e))
        except Exception as e:
            messagebox.showerror("导出失败", f"导出过程中出现错误：\n{e}")
