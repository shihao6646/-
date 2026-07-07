"""
商品档案标签页 — 商品的增删改查、图片上传与预览

布局：
  - 左半：商品信息表单（编号、名称、规格、分类、单位、单价、库存、预警值、图片）
  - 右半：商品列表 Treeview
  - 底部：新增 / 编辑 / 删除 按钮
"""

import os
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from modules.product_manager import (
    CATEGORIES, ALLOWED_IMAGE_EXT,
    get_all_products, get_products_by_category, add_product, update_product, delete_product,
    copy_image_to_repo, delete_image_file, get_product_by_code
)


class ProductTab:
    """商品档案标签页"""

    # 商品 Treeview 列定义
    TREE_COLUMNS = ("商品编号", "商品名称", "规格", "分类", "单位", "单价", "当前库存", "最低库存预警值")
    TREE_COL_WIDTHS = (80, 120, 100, 60, 50, 70, 80, 100)

    def __init__(self, parent_frame, dm):
        self.dm = dm
        self.parent = parent_frame
        self.current_product = None  # 当前选中的商品（编辑用）
        self.selected_image_path = ""  # 用户选择的图片原路径

        # 清空父框架原有占位内容，重建布局
        for w in parent_frame.winfo_children():
            w.destroy()

        self._build_ui()
        # 加载已有数据到列表，并自动生成商品编号
        self._refresh_treeview()
        self._clear_form()

    # ------------------------------------------------------------------
    # 构建界面
    # ------------------------------------------------------------------

    def _build_ui(self):
        """构建完整界面"""
        # 主容器：左（表单） + 右（列表）
        main_paned = ttk.PanedWindow(self.parent, orient="horizontal")
        main_paned.pack(fill="both", expand=True)

        # ------ 左侧：表单区域 ------
        left_frame = ttk.Frame(main_paned)
        main_paned.add(left_frame, weight=1)

        self._build_form(left_frame)

        # ------ 右侧：列表区域 ------
        right_frame = ttk.Frame(main_paned)
        main_paned.add(right_frame, weight=1)

        self._build_treeview(right_frame)

        # ------ 底部：按钮区域 ------
        self._build_buttons()

    def _build_form(self, parent):
        """构建左侧表单输入区域"""
        # 使用 Canvas + Scrollbar 实现滚动（当表单内容多时）
        canvas = tk.Canvas(parent, width=400, highlightthickness=0)
        scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        scroll_frame = ttk.Frame(canvas)

        scroll_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # 表单标题
        title = ttk.Label(scroll_frame, text="商品信息", font=("微软雅黑", 12, "bold"))
        title.grid(row=0, column=0, columnspan=3, pady=(0, 10), sticky="w")

        # 表单项
        row = 1
        self.form_fields = {}

        field_defs = [
            ("商品编号：", "商品编号", True, "自动生成，可手动修改"),
            ("商品名称：", "商品名称", True, "必填"),
            ("规格：", "规格", False, "如 25kg/袋"),
            ("单位：", "单位", False, "如 袋、瓶、个"),
            ("单价：", "单价", False, "数字，如 120.00"),
            ("当前库存：", "当前库存", False, "数字，初始库存量"),
            ("最低库存预警值：", "最低库存预警值", False, "低于此值标红"),
        ]

        for label_text, field_key, required, hint in field_defs:
            lbl = ttk.Label(scroll_frame, text=label_text)
            lbl.grid(row=row, column=0, sticky="w", pady=3, padx=(0, 5))

            entry = ttk.Entry(scroll_frame, width=25)
            entry.grid(row=row, column=1, sticky="w", pady=3)
            self.form_fields[field_key] = entry

            if required:
                flag = ttk.Label(scroll_frame, text="*", foreground="red")
                flag.grid(row=row, column=2, sticky="w", padx=(2, 0))
            elif hint:
                hint_lbl = ttk.Label(scroll_frame, text=hint, foreground="gray", font=("", 8))
                hint_lbl.grid(row=row, column=2, sticky="w", padx=(5, 0))

            row += 1

        # 分类下拉
        lbl = ttk.Label(scroll_frame, text="分类：")
        lbl.grid(row=row, column=0, sticky="w", pady=3)
        self.category_var = tk.StringVar()
        self.category_combo = ttk.Combobox(
            scroll_frame, textvariable=self.category_var,
            values=CATEGORIES, width=22, state="readonly"
        )
        self.category_combo.grid(row=row, column=1, sticky="w", pady=3)
        self.form_fields["分类"] = self.category_combo
        row += 1

        # 图片选择区域
        sep = ttk.Separator(scroll_frame, orient="horizontal")
        sep.grid(row=row, column=0, columnspan=3, sticky="ew", pady=10)
        row += 1

        img_title = ttk.Label(scroll_frame, text="商品图片", font=("微软雅黑", 10))
        img_title.grid(row=row, column=0, columnspan=3, sticky="w", pady=(0, 5))
        row += 1

        btn_frame = ttk.Frame(scroll_frame)
        btn_frame.grid(row=row, column=0, columnspan=3, pady=5, sticky="w")
        self.select_img_btn = ttk.Button(
            btn_frame, text="选择图片", command=self._select_image
        )
        self.select_img_btn.pack(side="left")
        self.clear_img_btn = ttk.Button(
            btn_frame, text="清除图片", command=self._clear_image
        )
        self.clear_img_btn.pack(side="left", padx=(10, 0))
        self.img_filename_label = ttk.Label(btn_frame, text="未选择图片", foreground="gray")
        self.img_filename_label.pack(side="left", padx=(10, 0))
        row += 1

        # 图片缩略图预览
        self.img_preview_label = ttk.Label(scroll_frame, relief="solid", anchor="center")
        self.img_preview_label.grid(row=row, column=0, columnspan=3, pady=5, sticky="w")
        # 占位尺寸 120x120
        self.img_preview_label.configure(text="(图片预览区\n120x120)")

    def _build_treeview(self, parent):
        """构建右侧商品列表"""
        title = ttk.Label(parent, text="商品列表", font=("微软雅黑", 12, "bold"))
        title.pack(anchor="w", pady=(0, 5))

        # Treeview 框架
        tree_frame = ttk.Frame(parent)
        tree_frame.pack(fill="both", expand=True)

        # 垂直滚动条
        v_scroll = ttk.Scrollbar(tree_frame, orient="vertical")
        v_scroll.pack(side="right", fill="y")

        # 水平滚动条
        h_scroll = ttk.Scrollbar(tree_frame, orient="horizontal")
        h_scroll.pack(side="bottom", fill="x")

        self.tree = ttk.Treeview(
            tree_frame,
            columns=self.TREE_COLUMNS,
            show="headings",
            yscrollcommand=v_scroll.set,
            xscrollcommand=h_scroll.set,
            height=25,
        )
        self.tree.pack(fill="both", expand=True)

        v_scroll.config(command=self.tree.yview)
        h_scroll.config(command=self.tree.xview)

        # 设置列
        for col, width in zip(self.TREE_COLUMNS, self.TREE_COL_WIDTHS):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=width, minwidth=60, anchor="center")

        # 绑定事件
        self.tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self.tree.bind("<Double-1>", self._on_tree_double_click)

    def _build_buttons(self):
        """构建底部按钮"""
        btn_bar = ttk.Frame(self.parent)
        btn_bar.pack(fill="x", pady=(10, 0))

        ttk.Button(btn_bar, text="新增商品", command=self._add_product, width=12).pack(side="left", padx=5)
        ttk.Button(btn_bar, text="编辑商品", command=self._edit_product, width=12).pack(side="left", padx=5)
        ttk.Button(btn_bar, text="删除商品", command=self._delete_product, width=12).pack(side="left", padx=5)

        ttk.Button(btn_bar, text="清空表单", command=self._clear_form, width=10).pack(side="right", padx=5)

    # ------------------------------------------------------------------
    # 图片处理
    # ------------------------------------------------------------------

    def _select_image(self):
        """选择图片文件"""
        file_path = filedialog.askopenfilename(
            title="选择商品图片",
            filetypes=[("图片文件", "*.jpg *.jpeg *.png *.gif"), ("所有文件", "*.*")]
        )
        if not file_path:
            return

        ext = os.path.splitext(file_path)[1].lower()
        if ext not in ALLOWED_IMAGE_EXT:
            messagebox.showwarning("格式错误", f"不支持的图片格式，仅允许：{'/'.join(ALLOWED_IMAGE_EXT)}")
            return

        self.selected_image_path = file_path
        # 显示文件名
        self.img_filename_label.config(text=os.path.basename(file_path), foreground="black")
        # 显示缩略图
        self._show_thumbnail(file_path)

    def _clear_image(self):
        """清除图片选择"""
        self.selected_image_path = ""
        self.img_filename_label.config(text="未选择图片", foreground="gray")
        self.img_preview_label.configure(image="", text="(图片预览区\n120x120)")

    def _show_thumbnail(self, file_path, max_size=(120, 120)):
        """在预览区显示图片缩略图"""
        try:
            from PIL import Image, ImageTk
            img = Image.open(file_path)
            img.thumbnail(max_size, Image.LANCZOS)
            photo = ImageTk.PhotoImage(img)
            self.img_preview_label.configure(image=photo, text="")
            self.img_preview_label.image = photo  # 保持引用
        except ImportError:
            self.img_preview_label.configure(text="(需安装 Pillow\n以显示图片)", foreground="red")
        except Exception as e:
            self.img_preview_label.configure(text=f"(加载失败\n{str(e)[:20]})", foreground="red")

    def _show_thumbnail_from_file(self, filename, max_size=(120, 120)):
        """从 images/ 目录加载缩略图"""
        if not filename:
            self._clear_image()
            return
        file_path = os.path.join(self.dm.images_dir, filename)
        if os.path.exists(file_path):
            self._show_thumbnail(file_path, max_size)
            self.img_filename_label.config(text=filename, foreground="black")
        else:
            self.img_preview_label.configure(text="(图片文件\n不存在)", foreground="red")

    # ------------------------------------------------------------------
    # 表单操作
    # ------------------------------------------------------------------

    def _get_form_data(self):
        """收集表单数据为字典"""
        data = {}
        for key, widget in self.form_fields.items():
            if isinstance(widget, ttk.Combobox):
                data[key] = self.category_var.get()
            else:
                data[key] = widget.get().strip()
        return data

    def _set_form_data(self, data: dict):
        """将字典数据填入表单"""
        for key, widget in self.form_fields.items():
            val = data.get(key, "")
            if isinstance(widget, ttk.Combobox):
                self.category_var.set(val)
            else:
                widget.delete(0, tk.END)
                widget.insert(0, val)

    def _clear_form(self):
        """清空表单"""
        for key, widget in self.form_fields.items():
            if isinstance(widget, ttk.Combobox):
                self.category_var.set("")
            else:
                widget.delete(0, tk.END)
        self.current_product = None
        self._clear_image()
        # 自动生成新编号
        self.form_fields["商品编号"].delete(0, tk.END)
        self.form_fields["商品编号"].insert(0, self.dm.generate_product_code())

    def _refresh_treeview(self):
        """刷新商品列表"""
        # 清空现有行
        for row in self.tree.get_children():
            self.tree.delete(row)

        products = get_products_by_category(self.dm)
        for p in products:
            values = [p.get(col, "") for col in self.TREE_COLUMNS]
            item_id = self.tree.insert("", "end", values=values)

            # 低库存标红
            try:
                stock = float(p.get("当前库存", 0) or 0)
                warning = float(p.get("最低库存预警值", 0) or 0)
                if warning > 0 and stock < warning:
                    self.tree.tag_configure("low_stock", foreground="red")
                    self.tree.item(item_id, tags=("low_stock",))
            except (ValueError, TypeError):
                pass

    # ------------------------------------------------------------------
    # 事件处理
    # ------------------------------------------------------------------

    def _on_tree_select(self, event):
        """点击 Treeview 行时，将数据填入表单"""
        selection = self.tree.selection()
        if not selection:
            return
        item = selection[0]
        values = self.tree.item(item, "values")
        if not values:
            return

        # 构造数据字典
        data = {}
        for i, col in enumerate(self.TREE_COLUMNS):
            data[col] = values[i] if i < len(values) else ""

        # 补充获取图片文件信息（不在 Treeview 中显示的列）
        code = data.get("商品编号", "")
        product = get_product_by_code(self.dm, code)
        if product:
            data["图片文件"] = product.get("图片文件", "")

        self._set_form_data(data)

        # 显示图片
        img_file = data.get("图片文件", "")
        if img_file:
            self._show_thumbnail_from_file(img_file)
        else:
            self._clear_image()

        self.current_product = data

    def _on_tree_double_click(self, event):
        """双击行触发编辑"""
        self._edit_product()

    # ------------------------------------------------------------------
    # CRUD 操作
    # ------------------------------------------------------------------

    def _add_product(self):
        """新增商品"""
        data = self._get_form_data()
        data["品类"] = self.dm.current_category  # 标记当前品类

        # 处理图片
        if self.selected_image_path:
            code = data.get("商品编号", "")
            try:
                img_filename = copy_image_to_repo(self.dm, self.selected_image_path, code)
                if img_filename:
                    data["图片文件"] = img_filename
            except (ValueError, IOError) as e:
                messagebox.showerror("图片上传失败", str(e))
                return

        success, msg = add_product(self.dm, data)
        if success:
            messagebox.showinfo("成功", msg)
            self._clear_form()
            self._refresh_treeview()
        else:
            messagebox.showerror("新增失败", msg)

    def _edit_product(self):
        """编辑商品"""
        data = self._get_form_data()
        if not self.current_product:
            # 尝试从选中行获取
            selection = self.tree.selection()
            if not selection:
                messagebox.showwarning("提示", "请先在列表中选择要修改的商品")
                return
            self._on_tree_select(None)
            data = self._get_form_data()

        old_data = self.current_product
        if not old_data:
            messagebox.showwarning("提示", "请先在列表中选择要修改的商品")
            return

        # 处理图片变更
        code = data.get("商品编号", "")
        old_img = old_data.get("图片文件", "")
        if self.selected_image_path:
            # 用户选择了新图片
            try:
                # 删除旧图片
                if old_img:
                    delete_image_file(self.dm, old_img)
                img_filename = copy_image_to_repo(self.dm, self.selected_image_path, code)
                if img_filename:
                    data["图片文件"] = img_filename
            except (ValueError, IOError) as e:
                messagebox.showerror("图片上传失败", str(e))
                return
        else:
            # 保留原图片
            data["图片文件"] = old_img

        success, msg = update_product(self.dm, old_data, data)
        if success:
            messagebox.showinfo("成功", msg)
            self._clear_form()
            self._refresh_treeview()
        else:
            messagebox.showerror("修改失败", msg)

    def _delete_product(self):
        """删除商品"""
        selection = self.tree.selection()
        if not selection:
            messagebox.showwarning("提示", "请先在列表中选择要删除的商品")
            return

        item = selection[0]
        values = self.tree.item(item, "values")

        code = values[0] if values else ""
        name = values[1] if len(values) > 1 else ""

        if not code:
            return

        # 确认弹窗
        confirm = messagebox.askyesno(
            "确认删除",
            f"确定要删除商品「{name}」(编号 {code}) 吗？\n此操作不可撤销！",
            icon="warning"
        )
        if not confirm:
            return

        product = get_product_by_code(self.dm, code)
        if not product:
            messagebox.showerror("错误", "未找到该商品")
            return

        success, msg = delete_product(self.dm, product)
        if success:
            messagebox.showinfo("成功", msg)
            self._clear_form()
            self._refresh_treeview()
        else:
            messagebox.showerror("删除失败", msg)
