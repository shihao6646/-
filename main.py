"""
仓库进出库管理系统 v1.0
========================
纯本地桌面库存管理程序，使用 tkinter GUI，CSV/JSON 文件存储数据。
适用于小商家/仓库日常进出库记录管理。

运行环境：Python 3.8+
依赖安装：pip install openpyxl Pillow
"""

import sys
import os

# 确保能找到 modules/ 和 ui/ 包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from modules.data_manager import DataManager
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow


# 全局数据管理器，供各模块共享
data_manager: DataManager = None


def main():
    """程序入口"""
    global data_manager

    # 初始化数据管理器（自动创建目录、文件、执行备份）
    print("正在初始化数据...")
    try:
        data_manager = DataManager()
        print(f"数据目录：{data_manager.data_dir}")
        print(f"图片目录：{data_manager.images_dir}")
        print(f"操作员：{data_manager.config.get('operator', '管理员')}")
        print("数据初始化完成")
    except Exception as e:
        print(f"初始化失败：{e}")
        sys.exit(1)

    # 密码验证（若已设置密码则弹出登录窗口）
    login = LoginDialog(data_manager)
    if not login.result:
        print("用户取消登录，程序退出")
        sys.exit(0)

    # 启动图形界面
    print("启动界面中...")
    app = MainWindow(data_manager)
    app.run()


if __name__ == "__main__":
    main()
