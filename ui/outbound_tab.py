"""
出库管理标签页 — 出库单录入、自动扣减库存、库存不足预警

布局：
  - 上半：左（表单，含图片预览） + 右（出库记录列表）
  - 下半：确认按钮 + 统计栏
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox

from modules.product_manager import get_products_by_category, get_product_by_code
from modules.inventory import do_outbound, delete_outbound_record


class OutboundTab:
    """出库管理标签页"""

    OUTBOUND_COLUMNS = ("出库编号", "商品编号", "商品名称", "出库数量", "出库时间", "操作员", "出库事由")
    OUTBOUND_COL_WIDTHS = (150, 80, 120, 80, 150, 80, 150)

    def __init__(self, parent_frame, dm):
        self.dm = dm
        self.parent = parent_frame

        for w in parent_frame.winfo_children():
            w.destroy()

        self._build_ui()
        self.refresh_data()

    # ------------------------------------------------------------------
    # 构建界面
    # ------------------------------------------------------------------

    def _build_ui(self):
        """构建界面：上（左表单+右列表）+ 下（按钮+统计）"""
        # === 上半部 ===
        top_frame = ttk.Frame(self.parent)
        top_frame.pack(fill="both", expand=True)

        # 左：表单
        left_frame = ttk.Frame(top_frame)
        left_frame.pack(side="left", fill="both", expand=True, padx=(0, 5))

        self._build_form(left_frame)

        # 右：记录列表（需先初始化统计变量）
        self.out_stats_var = tk.StringVar(value="准备就绪")
        right_frame = ttk.Frame(top_frame)
        right_frame.pack(side="right", fill="both", expand=True, padx=(5, 0))

        self._build_record_list(right_frame)

        # === 下半部：按钮 ===
        btn_frame = ttk.Frame(self.parent)
        btn_frame.pack(fill="x", pady=(8, 2))
        ttk.Button(btn_frame, text="确认出库", command=self._submit_outbound, width=12).pack(side="left", padx=3)
        ttk.Button(btn_frame, text="删除记录", command=self._delete_record, width=10).pack(side="left", padx=3)
        ttk.Button(btn_frame, text="刷新列表", command=self.refresh_data, width=10).pack(side="right", padx=5)

        # === 统计栏 ===
        stats_label = ttk.Label(
            self.parent, textvariable=self.out_stats_var,
            font=("微软雅黑", 9), foreground="#555555",
            anchor="w", padding=(5, 2),
        )
        stats_label.pack(fill="x")

    def _build_form(self, parent):
        """构建出库表单（含图片预览）"""
        title = ttk.Label(parent, text="出库登记", font=("微软雅黑", 12, "bold"))
        title.pack(anchor="w", pady=(0, 10))

        # 商品选择
        ttk.Label(parent, text="选择商品：").pack(anchor="w", pady=(3, 2))
        self.product_var = tk.StringVar()
        self.product_combo = ttk.Combobox(
            parent, textvariable=self.product_var, width=30, state="readonly"
        )
        self.product_combo.pack(anchor="w", fill="x", pady=(0, 3))

        # 当前库存提示
        self.stock_label = ttk.Label(parent, text="", foreground="blue")
        self.stock_label.pack(anchor="w", pady=(0, 3))

        # 出库数量
        ttk.Label(parent, text="出库数量：").pack(anchor="w", pady=(3, 2))
        self.quantity_entry = ttk.Entry(parent, width=32)
        self.quantity_entry.pack(anchor="w", fill="x", pady=(0, 3))

        # 操作员
        ttk.Label(parent, text="操作员：").pack(anchor="w", pady=(3, 2))
        self.operator_var = tk.StringVar(value=self.dm.config.get("operator", "管理员"))
        self.operator_entry = ttk.Entry(parent, textvariable=self.operator_var, width=32)
        self.operator_entry.pack(anchor="w", fill="x", pady=(0, 3))

        # 出库事由
        ttk.Label(parent, text="出库事由：").pack(anchor="w", pady=(3, 2))
        self.reason_text = tk.Text(parent, width=30, height=3)
        self.reason_text.pack(anchor="w", fill="x", pady=(0, 3))

        # --- 图片预览 ---
        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=5)
        self.img_preview_label = ttk.Label(
            parent, text="（选择商品后显示图片预览）",
            foreground="gray", anchor="center",
            relief="solid", padding=5,
        )
        self.img_preview_label.pack(anchor="w", fill="x", pady=(0, 3))

        # 绑定商品选择事件
        self.product_combo.bind("<<ComboboxSelected>>", self._on_product_select)

    def _build_record_list(self, parent):
        """构建出库记录列表（含 Treeview 和统计）"""
        self._record_parent = parent
        self._rebuild_record_list()

    def _rebuild_record_list(self):
        """重建记录列表（清空后重绘）"""
        parent = self._record_parent
        for w in parent.winfo_children():
            w.destroy()

        title = ttk.Label(parent, text="出库记录", font=("微软雅黑", 12, "bold"))
        title.pack(anchor="w", pady=(0, 5))

        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill="both", expand=True)

        v_scroll = ttk.Scrollbar(tree_frame, orient="vertical")
        v_scroll.pack(side="right", fill="y")

        h_scroll = ttk.Scrollbar(tree_frame, orient="horizontal")
        h_scroll.pack(side="bottom", fill="x")

        self.tree = ttk.Treeview(
            tree_frame,
            columns=self.OUTBOUND_COLUMNS,
            show="headings",
            yscrollcommand=v_scroll.set,
            xscrollcommand=h_scroll.set,
            height=18,
        )
        self.tree.pack(fill="both", expand=True)

        v_scroll.config(command=self.tree.yview)
        h_scroll.config(command=self.tree.xview)

        for col, width in zip(self.OUTBOUND_COLUMNS, self.OUTBOUND_COL_WIDTHS):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=width, minwidth=60, anchor="center")

        # 填充数据（按品类过滤）
        records = self.dm.filter_by_category(
            self.dm.read_csv(self.dm.outbound_file), self.dm.current_category
        )
        total_qty = 0
        for r in reversed(records):
            values = [r.get(col, "") for col in self.OUTBOUND_COLUMNS]
            self.tree.insert("", "end", values=values)
            try:
                total_qty += int(r.get("出库数量", 0) or 0)
            except (ValueError, TypeError):
                pass

        self.out_stats_var.set(
            f"共 {len(records)} 条出库记录  |  总出库数: {total_qty} 件"
        )

    # ------------------------------------------------------------------
    # 图片预览
    # ------------------------------------------------------------------

    def _on_product_select(self, event=None):
        """选择商品后显示当前库存和图片预览"""
        selection = self.product_var.get().strip()
        if not selection:
            return
        code = selection.split(" - ")[0].strip()
        product = get_product_by_code(self.dm, code)
        if product:
            # 显示库存
            stock = product.get("当前库存", "0")
            unit = product.get("单位", "件")
            self.stock_label.config(text=f"当前库存：{stock} {unit}")

            # 显示图片
            img_file = product.get("图片文件", "")
            if img_file:
                self._show_thumbnail(img_file)
            else:
                self.img_preview_label.config(text="（无图片）", foreground="gray")
                self.img_preview_label.image = None

    def _show_thumbnail(self, filename, max_size=(150, 120)):
        """显示商品缩略图"""
        filepath = os.path.join(self.dm.images_dir, filename)
        if not os.path.exists(filepath):
            self.img_preview_label.config(text="（图片文件不存在）", foreground="red")
            self.img_preview_label.image = None
            return

        try:
            from PIL import Image, ImageTk
            img = Image.open(filepath)
            img.thumbnail(max_size, Image.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            self.img_preview_label.config(image=photo, text="", relief="solid")
            self.img_preview_label.image = photo
        except Exception as e:
            self.img_preview_label.config(text=f"（加载失败）", foreground="red")
            self.img_preview_label.image = None

    # ------------------------------------------------------------------
    # 数据刷新
    # ------------------------------------------------------------------

    def refresh_data(self):
        """刷新商品下拉和出库记录"""
        products = get_products_by_category(self.dm)
        product_list = [f"{p['商品编号']} - {p['商品名称']}" for p in products]
        try:
            self.product_combo["values"] = product_list
            if product_list:
                self.product_combo.set("")
        except Exception:
            pass
        try:
            self.stock_label.config(text="")
        except Exception:
            pass
        # 重置图片预览（容错）
        try:
            self.img_preview_label.config(image="", text="（选择商品后显示图片预览）", foreground="gray")
        except Exception:
            pass
        try:
            self.img_preview_label.image = None
        except Exception:
            pass

        # 刷新出库记录
        try:
            for row in self.tree.get_children():
                self.tree.delete(row)
        except Exception:
            return
        records = self.dm.filter_by_category(
            self.dm.read_csv(self.dm.outbound_file), self.dm.current_category
        )
        total_qty = 0
        for r in reversed(records):
            values = [r.get(col, "") for col in self.OUTBOUND_COLUMNS]
            try:
                self.tree.insert("", "end", values=values)
            except Exception:
                pass
            try:
                total_qty += int(r.get("出库数量", 0) or 0)
            except (ValueError, TypeError):
                pass
        try:
            self.out_stats_var.set(
                f"共 {len(records)} 条出库记录  |  总出库数: {total_qty} 件"
            )
        except Exception:
            pass

    # ------------------------------------------------------------------
    # 提交出库
    # ------------------------------------------------------------------

    def _submit_outbound(self):
        """提交出库操作"""
        selection = self.product_var.get().strip()
        if not selection:
            messagebox.showwarning("提示", "请选择商品")
            return

        product_code = selection.split(" - ")[0].strip()

        quantity_str = self.quantity_entry.get().strip()
        if not quantity_str:
            messagebox.showwarning("提示", "请输入出库数量")
            return

        try:
            quantity = int(quantity_str)
        except ValueError:
            messagebox.showwarning("输入有误", "出库数量必须为整数")
            return

        if quantity <= 0:
            messagebox.showwarning("输入有误", "出库数量必须大于 0")
            return

        operator = self.operator_var.get().strip()
        if not operator:
            messagebox.showwarning("提示", "请输入操作员名称")
            return

        reason = self.reason_text.get("1.0", tk.END).strip()

        success, msg = do_outbound(self.dm, product_code, quantity, operator, reason)
        if success:
            messagebox.showinfo("出库成功", msg)
            self.quantity_entry.delete(0, tk.END)
            self.reason_text.delete("1.0", tk.END)
            self.product_combo.set("")
            self.stock_label.config(text="")
            self.img_preview_label.config(text="（选择商品后显示图片预览）", foreground="gray")
            self.img_preview_label.image = None
            # 触发全局数据变更事件（所有标签页同步刷新）
            self.parent.winfo_toplevel().event_generate("<<DataChanged>>")
        else:
            messagebox.showerror("出库失败", msg)

    def _delete_record(self):
        """删除选中的出库记录并回滚库存"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先在出库记录列表中选择要删除的记录")
            return

        item = selection[0]
        values = self.tree.item(item, "values")
        if not values or len(values) < 1:
            return

        outbound_code = values[0]
        product_name = values[2] if len(values) > 2 else ""
        quantity = values[3] if len(values) > 3 else ""

        confirm = messagebox.askyesno(
            "确认删除",
            f"确定要删除出库记录「{outbound_code}」吗？\n"
            f"商品：{product_name}  数量：{quantity}\n\n"
            f"系统将自动回滚库存，此操作不可撤销！",
            icon="warning"
        )
        if not confirm:
            return

        success, msg = delete_outbound_record(self.dm, outbound_code)
        if success:
            messagebox.showinfo("删除成功", msg)
            self.parent.after_idle(lambda: self.parent.winfo_toplevel().event_generate("<<DataChanged>>"))
        else:
            messagebox.showerror("删除失败", msg)
