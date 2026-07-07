"""
登录验证窗口 — 启动时若已设置密码则弹出验证

布局：
  - 图标/标题
  - 密码输入框
  - 确认 / 退出 按钮
"""

import tkinter as tk
from tkinter import ttk, messagebox


class LoginDialog:
    """登录验证对话框"""

    def __init__(self, dm):
        self.dm = dm
        self.result = False  # 验证结果

        # 若未设置密码，直接通过
        if not dm.has_password():
            self.result = True
            return

        self._build_dialog()

    def _build_dialog(self):
        """构建登录窗口"""
        self.dialog = tk.Tk()
        self.dialog.title("SH多品类库存管理系统1.0 — 登录验证")
        self.dialog.resizable(False, False)

        # 窗口尺寸和居中
        width, height = 380, 220
        sw = self.dialog.winfo_screenwidth()
        sh = self.dialog.winfo_screenheight()
        x = (sw - width) // 2
        y = (sh - height) // 2
        self.dialog.geometry(f"{width}x{height}+{x}+{y}")

        # 主框架
        frame = ttk.Frame(self.dialog, padding=30)
        frame.pack(fill="both", expand=True)

        # 标题
        title = ttk.Label(
            frame, text="仓库进出库管理系统",
            font=("微软雅黑", 14, "bold"),
        )
        title.pack(pady=(0, 5))

        subtitle = ttk.Label(
            frame, text="请输入管理员密码登录",
            font=("微软雅黑", 10),
            foreground="gray",
        )
        subtitle.pack(pady=(0, 20))

        # 密码输入
        pwd_frame = ttk.Frame(frame)
        pwd_frame.pack(fill="x", pady=(0, 15))

        ttk.Label(pwd_frame, text="密  码：", font=("微软雅黑", 11)).pack(side="left")

        self.password_var = tk.StringVar()
        self.password_entry = ttk.Entry(
            pwd_frame, textvariable=self.password_var,
            width=22, show="*", font=("", 11)
        )
        self.password_entry.pack(side="left", padx=(10, 0))
        self.password_entry.focus_set()
        self.password_entry.bind("<Return>", lambda e: self._do_login())

        # 按钮
        btn_frame = ttk.Frame(frame)
        btn_frame.pack(fill="x", pady=(5, 0))

        ttk.Button(
            btn_frame, text="登  录", command=self._do_login, width=12
        ).pack(side="left", padx=(40, 10))

        ttk.Button(
            btn_frame, text="退出", command=self._do_quit, width=12
        ).pack(side="left")

        # 拦截窗口关闭按钮
        self.dialog.protocol("WM_DELETE_WINDOW", self._do_quit)

        # 进入事件循环
        self.dialog.mainloop()

    def _do_login(self):
        """验证密码"""
        password = self.password_var.get()
        if self.dm.verify_password(password):
            self.result = True
            self.dialog.destroy()
        else:
            messagebox.showerror("登录失败", "密码错误，请重新输入")
            self.password_var.set("")
            self.password_entry.focus_set()

    def _do_quit(self):
        """退出程序"""
        self.result = False
        self.dialog.destroy()
