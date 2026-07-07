"""
系统设置标签页（可滚动） — 操作员、密码、品类管理、数据管理、存储路径
"""

import os
import shutil
import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog


class SettingsTab:
    """系统设置标签页（可滚动）"""

    def __init__(self, parent_frame, dm):
        self.dm = dm
        self.parent = parent_frame
        for w in parent_frame.winfo_children():
            w.destroy()
        self._build_scrollable_ui()

    # ================================================================
    # 可滚动容器
    # ================================================================

    def _build_scrollable_ui(self):
        """构建可滚动的设置界面"""
        canvas = tk.Canvas(self.parent, highlightthickness=0, width=1050)
        v_scroll = ttk.Scrollbar(self.parent, orient="vertical", command=canvas.yview)
        self._inner = ttk.Frame(canvas)

        self._inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self._canvas_win = canvas.create_window((0, 0), window=self._inner, anchor="nw")

        def _resize(event):
            canvas.itemconfig(self._canvas_win, width=event.width)
        canvas.bind("<Configure>", _resize)
        canvas.configure(yscrollcommand=v_scroll.set)

        canvas.pack(side="left", fill="both", expand=True)
        v_scroll.pack(side="right", fill="y")

        # 鼠标滚轮
        def _wheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        canvas.bind_all("<MouseWheel>", _wheel)
        self._canvas = canvas

        self._build_content()

    def _rebuild_all(self):
        """完全重建"""
        try:
            self._canvas.unbind_all("<MouseWheel>")
        except Exception:
            pass
        for w in self.parent.winfo_children():
            w.destroy()
        self._build_scrollable_ui()

    def _build_content(self):
        """在滚动区域构建所有设置项"""
        p = self._inner

        self._build_operator_section(p)
        ttk.Separator(p, orient="horizontal").pack(fill="x", pady=10)

        self._build_password_section(p)
        ttk.Separator(p, orient="horizontal").pack(fill="x", pady=10)

        self._build_category_section(p)
        ttk.Separator(p, orient="horizontal").pack(fill="x", pady=10)

        self._build_data_section(p)
        ttk.Separator(p, orient="horizontal").pack(fill="x", pady=10)

        self._build_path_section(p)
        ttk.Separator(p, orient="horizontal").pack(fill="x", pady=10)

        ttk.Label(
            p, text="仓库进出库管理系统 v1.0\n纯本地运行 · CSV/JSON 数据存储",
            foreground="gray", font=("", 9), justify="center",
        ).pack(pady=10)

    # ================================================================
    # 操作员
    # ================================================================

    def _build_operator_section(self, parent):
        frame = ttk.LabelFrame(parent, text="操作员设置", padding=15)
        frame.pack(fill="x", pady=5)
        ttk.Label(frame, text="当前操作员：").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.operator_var = tk.StringVar(value=self.dm.config.get("operator", "管理员"))
        ttk.Entry(frame, textvariable=self.operator_var, width=25).grid(
            row=0, column=1, padx=5, pady=5, sticky="w")
        ttk.Button(frame, text="保存", command=self._save_operator, width=10).grid(
            row=0, column=2, padx=15, pady=5)
        ttk.Label(frame, text="修改后将在下次出入库和日志记录中生效",
                  foreground="gray", font=("", 9)).grid(
            row=1, column=0, columnspan=3, padx=5, sticky="w")

    def _save_operator(self):
        name = self.operator_var.get().strip()
        if not name:
            messagebox.showwarning("提示", "操作员名称不能为空")
            return
        self.dm.config["operator"] = name
        try:
            self.dm.save_config()
            messagebox.showinfo("成功", f"操作员已修改为「{name}」")
        except IOError as e:
            messagebox.showerror("保存失败", str(e))

    # ================================================================
    # 密码
    # ================================================================

    def _build_password_section(self, parent):
        frame = ttk.LabelFrame(parent, text="密码管理", padding=15)
        frame.pack(fill="x", pady=5)

        st = "已设置" if self.dm.has_password() else "未设置"
        sc = "green" if self.dm.has_password() else "gray"
        ttk.Label(frame, text="当前状态：").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.pwd_status_label = ttk.Label(frame, text=st, foreground=sc, font=("", 9, "bold"))
        self.pwd_status_label.grid(row=0, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(frame, text="新密码：").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.pwd_entry = ttk.Entry(frame, width=25, show="*")
        self.pwd_entry.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(frame, text="确认密码：").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.pwd_confirm_entry = ttk.Entry(frame, width=25, show="*")
        self.pwd_confirm_entry.grid(row=2, column=1, padx=5, pady=5, sticky="w")

        bf = ttk.Frame(frame)
        bf.grid(row=3, column=0, columnspan=2, padx=5, pady=(10, 0), sticky="w")
        ttk.Button(bf, text="设置/修改密码", command=self._save_password, width=15).pack(side="left")
        if self.dm.has_password():
            ttk.Button(bf, text="清除密码", command=self._clear_password, width=12).pack(
                side="left", padx=(10, 0))

        ttk.Label(frame, text="密码将加密存储（SHA256），设置后启动程序需验证",
                  foreground="gray", font=("", 9)).grid(
            row=4, column=0, columnspan=2, padx=5, pady=(10, 0), sticky="w")

    def _save_password(self):
        p1 = self.pwd_entry.get()
        p2 = self.pwd_confirm_entry.get()
        if not p1:
            messagebox.showwarning("提示", "请输入密码"); return
        if p1 != p2:
            messagebox.showwarning("提示", "两次输入的密码不一致"); return
        if len(p1) < 4:
            messagebox.showwarning("提示", "密码长度不能少于 4 位"); return
        try:
            self.dm.set_password(p1)
            self._rebuild_all()
            messagebox.showinfo("成功", "密码已设置，下次启动时生效")
        except Exception as e:
            messagebox.showerror("设置失败", f"密码设置出错：\n{e}")

    def _clear_password(self):
        if not messagebox.askyesno("确认清除", "确定要清除管理员密码吗？", icon="question"):
            return
        try:
            self.dm.set_password("")
            self._rebuild_all()
            messagebox.showinfo("成功", "密码已清除，下次启动无需验证")
        except Exception as e:
            messagebox.showerror("清除失败", str(e))

    # ================================================================
    # 品类管理
    # ================================================================

    def _build_category_section(self, parent):
        frame = ttk.LabelFrame(parent, text="品类管理", padding=15)
        frame.pack(fill="x", pady=5)

        cats = self.dm.get_categories()
        cat_names = [c["品类名称"] for c in cats]
        self.cat_list_var = tk.StringVar(value=cat_names)

        ttk.Label(frame, text="已有品类：").grid(row=0, column=0, padx=5, pady=5, sticky="nw")
        self.cat_listbox = tk.Listbox(
            frame, listvariable=self.cat_list_var,
            height=4, width=30, exportselection=False)
        self.cat_listbox.grid(row=0, column=1, padx=5, pady=5, sticky="w")

        # 新增
        ttk.Label(frame, text="新增品类：").grid(row=1, column=0, padx=5, pady=5, sticky="w")
        self.new_cat_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.new_cat_var, width=25).grid(
            row=1, column=1, padx=5, pady=5, sticky="w")
        ttk.Button(frame, text="添加", command=self._add_category, width=8).grid(
            row=1, column=2, padx=5, pady=5)

        # 重命名
        ttk.Label(frame, text="重命名为：").grid(row=2, column=0, padx=5, pady=5, sticky="w")
        self.rename_cat_var = tk.StringVar()
        ttk.Entry(frame, textvariable=self.rename_cat_var, width=25).grid(
            row=2, column=1, padx=5, pady=5, sticky="w")
        ttk.Button(frame, text="重命名", command=self._rename_category, width=8).grid(
            row=2, column=2, padx=5, pady=5)

        # 删除按钮（设置为红色提示）
        del_btn = ttk.Button(
            frame, text="删除选中的品类", command=self._delete_category, width=18)
        del_btn.grid(row=3, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(
            frame, text="删除品类会同时清除该品类下所有商品和出入库记录，需验证密码",
            foreground="red", font=("", 9)
        ).grid(row=4, column=0, columnspan=3, padx=5, sticky="w")

    def _add_category(self):
        name = self.new_cat_var.get().strip()
        if not name:
            messagebox.showwarning("提示", "请输入品类名称"); return
        ok, msg = self.dm.add_category(name)
        if ok:
            messagebox.showinfo("成功", msg)
            self.new_cat_var.set("")
            self._rebuild_all()
            self.parent.winfo_toplevel().event_generate("<<CategoryChanged>>")
        else:
            messagebox.showerror("添加失败", msg)

    def _rename_category(self):
        sel = self.cat_listbox.curselection()
        if not sel:
            messagebox.showwarning("提示", "请先在列表中选择要重命名的品类"); return
        old = self.cat_listbox.get(sel[0])
        new = self.rename_cat_var.get().strip()
        if not new:
            messagebox.showwarning("提示", "请输入新的品类名称"); return
        if old == new:
            return
        ok, msg = self.dm.update_category(old, new)
        if ok:
            messagebox.showinfo("成功", msg)
            self.rename_cat_var.set("")
            self._rebuild_all()
            self.parent.winfo_toplevel().event_generate("<<CategoryChanged>>")
        else:
            messagebox.showerror("重命名失败", msg)

    def _delete_category(self):
        sel = self.cat_listbox.curselection()
        if not sel:
            messagebox.showwarning("提示", "请先在列表中选择要删除的品类"); return
        name = self.cat_listbox.get(sel[0])

        # 密码验证
        if not self._verify_password():
            return

        # 统计影响数据
        from modules.product_manager import get_all_products
        pc = len([p for p in get_all_products(self.dm) if p.get("品类") == name])
        ic = len([r for r in self.dm.read_csv(self.dm.inbound_file) if r.get("品类") == name])
        oc = len([r for r in self.dm.read_csv(self.dm.outbound_file) if r.get("品类") == name])

        msg = (f"确定要删除品类「{name}」吗？\n\n"
               f"将一并删除：\n"
               f"  · {pc} 个商品\n"
               f"  · {ic} 条入库记录\n"
               f"  · {oc} 条出库记录\n\n"
               f"此操作不可撤销！")
        if not messagebox.askyesno("确认删除", msg, icon="warning"):
            return

        ok, msg = self.dm.delete_category(name)
        if ok:
            messagebox.showinfo("成功", msg)
            self._rebuild_all()
            self.parent.winfo_toplevel().event_generate("<<CategoryChanged>>")
        else:
            messagebox.showerror("删除失败", msg)

    def _verify_password(self):
        if not self.dm.has_password():
            return True
        win = tk.Toplevel(self.parent)
        win.title("验证管理员密码")
        win.resizable(False, False)
        win.transient(self.parent)
        win.grab_set()
        w, h = 320, 140
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

        f = ttk.Frame(win, padding=20)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="请输入管理员密码以继续：", font=("微软雅黑", 10)).pack(pady=(0, 10))
        pv = tk.StringVar()
        pe = ttk.Entry(f, textvariable=pv, width=25, show="*")
        pe.pack(pady=(0, 10))
        pe.focus_set()

        result = [False]
        def ok():
            if self.dm.verify_password(pv.get()):
                result[0] = True; win.destroy()
            else:
                messagebox.showerror("密码错误", "密码不正确")
                pv.set(""); pe.focus_set()
        def cancel():
            win.destroy()

        bf = ttk.Frame(f); bf.pack()
        ttk.Button(bf, text="确认", command=ok, width=10).pack(side="left", padx=5)
        ttk.Button(bf, text="取消", command=cancel, width=10).pack(side="left", padx=5)
        pe.bind("<Return>", lambda e: ok())
        win.protocol("WM_DELETE_WINDOW", cancel)
        self.parent.wait_window(win)
        return result[0]

    # ================================================================
    # 数据管理
    # ================================================================

    def _build_data_section(self, parent):
        frame = ttk.LabelFrame(parent, text="数据管理", padding=15)
        frame.pack(fill="x", pady=5)
        ttk.Label(frame, text="重置全部数据将删除所有商品、出入库记录和日志。").pack(
            anchor="w", pady=(0, 5))
        ttk.Label(frame, text="此操作不可撤销，请提前备份！", foreground="red").pack(
            anchor="w", pady=(0, 10))
        bf = ttk.Frame(frame)
        bf.pack(anchor="w")
        ttk.Button(bf, text="重置全部数据", command=self._reset_all_data, width=15).pack(side="left")
        ttk.Button(bf, text="立即备份数据", command=self._backup_now, width=15).pack(
            side="left", padx=(15, 0))

    def _reset_all_data(self):
        c1 = messagebox.askyesno("确认重置",
            "确定要重置全部数据吗？\n\n将删除：products.csv / inbound.csv / outbound.csv / log.json\n\n此操作不可撤销！",
            icon="warning")
        if not c1: return
        if not messagebox.askyesno("再次确认", "所有数据将被清空，确定要继续吗？", icon="warning"):
            return
        try:
            for f in [self.dm.products_file, self.dm.inbound_file,
                      self.dm.outbound_file, self.dm.log_file]:
                if os.path.exists(f): os.remove(f)
            self.dm._init_data_files()
            self.dm.config["last_backup_date"] = ""
            self.dm.save_config()
            messagebox.showinfo("成功", "全部数据已重置，系统已重新初始化")
        except Exception as e:
            messagebox.showerror("重置失败", f"重置数据时出错：\n{e}")

    def _backup_now(self):
        today = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        bak = os.path.join(self.dm.project_root, f"data_backup_{today}")
        try:
            shutil.copytree(self.dm.data_dir, bak)
            messagebox.showinfo("备份成功",
                f"数据已备份至：\n{bak}\n\n共 {len(os.listdir(bak))} 个文件")
        except Exception as e:
            messagebox.showerror("备份失败", f"备份数据时出错：\n{e}")

    # ================================================================
    # 存储路径
    # ================================================================

    def _build_path_section(self, parent):
        frame = ttk.LabelFrame(parent, text="文件存储路径", padding=15)
        frame.pack(fill="x", pady=5)
        ttk.Label(frame, text="数据目录：").grid(row=0, column=0, padx=5, pady=5, sticky="w")
        self.path_var = tk.StringVar(value=os.path.abspath(self.dm.data_dir))
        ttk.Entry(frame, textvariable=self.path_var, width=50, state="readonly").grid(
            row=0, column=1, padx=5, pady=5, sticky="w")
        ttk.Button(frame, text="选择目录", command=self._change_data_path, width=10).grid(
            row=0, column=2, padx=10, pady=5)
        ttk.Label(frame, text="当前图片目录：" + os.path.abspath(self.dm.images_dir),
                  foreground="gray", font=("", 9)).grid(
            row=1, column=0, columnspan=3, padx=5, sticky="w")

    def _change_data_path(self):
        nd = filedialog.askdirectory(title="选择数据存储目录", initialdir=self.dm.data_dir)
        if not nd: return
        move = messagebox.askyesno("迁移数据",
            "是否将现有数据文件迁移到新目录？\n\n选「是」：复制现有数据到新目录\n选「否」：仅修改配置，在新目录新建空数据文件")
        old_d = self.dm.data_dir
        old_i = self.dm.images_dir
        self.dm.config["data_dir"] = nd + "/"
        self.dm.config["images_dir"] = os.path.join(nd, "images") + "/"
        self.dm.data_dir = os.path.join(self.dm.project_root, self.dm.config["data_dir"])
        self.dm.images_dir = os.path.join(self.dm.project_root, self.dm.config["images_dir"])
        self.dm.products_file = os.path.join(self.dm.data_dir, "products.csv")
        self.dm.inbound_file = os.path.join(self.dm.data_dir, "inbound.csv")
        self.dm.outbound_file = os.path.join(self.dm.data_dir, "outbound.csv")
        self.dm.log_file = os.path.join(self.dm.data_dir, "log.json")
        self.dm.categories_file = os.path.join(self.dm.data_dir, "categories.csv")
        if move:
            try:
                os.makedirs(self.dm.data_dir, exist_ok=True)
                os.makedirs(self.dm.images_dir, exist_ok=True)
                if os.path.exists(old_d):
                    for fn in os.listdir(old_d):
                        s = os.path.join(old_d, fn)
                        d = os.path.join(self.dm.data_dir, fn)
                        if os.path.isfile(s): shutil.copy2(s, d)
                if os.path.exists(old_i):
                    for fn in os.listdir(old_i):
                        s = os.path.join(old_i, fn)
                        d = os.path.join(self.dm.images_dir, fn)
                        if os.path.isfile(s): shutil.copy2(s, d)
            except Exception as e:
                messagebox.showerror("迁移失败", f"数据迁移时出错：\n{e}")
                self.dm.config["data_dir"] = old_d + "/"
                self.dm.config["images_dir"] = old_i + "/"
                return
        else:
            os.makedirs(self.dm.data_dir, exist_ok=True)
            os.makedirs(self.dm.images_dir, exist_ok=True)
            self.dm._init_data_files()
        try:
            self.dm.save_config()
            self.path_var.set(os.path.abspath(self.dm.data_dir))
            messagebox.showinfo("成功", f"数据存储路径已修改为：\n{self.dm.data_dir}")
        except IOError as e:
            messagebox.showerror("保存失败", str(e))
