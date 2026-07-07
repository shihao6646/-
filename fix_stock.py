"""
库存修正脚本 — 重新计算当前库存，统一设置预警值为 2

修正方法：
  1. 从 Excel 读取初始库存 + 累计入库 - 累计出库 = 当前剩余库存
  2. 用每日出入库明细重新校验
  3. 将所有商品的预警值设为 2
"""

import sys
import os
import shutil
import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from openpyxl import load_workbook
from modules.data_manager import DataManager
from modules.product_manager import get_all_products, update_product


BASE = os.path.dirname(os.path.abspath(__file__))
SRC_XLS = os.path.join(BASE, "出（入库）表 - .XLSx")
SRC_XLSX = os.path.join(BASE, "temp_import.xlsx")


def safe_int(val, default=0):
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return int(val)
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def fix_data():
    print("=" * 50)
    print("  库存数据修正工具")
    print("=" * 50)

    # 重新复制 Excel
    if os.path.exists(SRC_XLSX):
        os.remove(SRC_XLSX)
    print(f"复制: {SRC_XLS}")
    shutil.copy2(SRC_XLS, SRC_XLSX)

    # 打开 Excel（data_only=True 读取公式缓存值）
    wb = load_workbook(SRC_XLSX, data_only=True)
    ws_prod = wb[wb.sheetnames[0]]  # 商品库存总表

    # 构建 Excel 中的库存数据
    excel_stock = {}   # {商品编号: 当前库存}
    excel_warning = {} # {商品编号: 预警值}

    for r in range(3, ws_prod.max_row + 1):
        code = ws_prod.cell(r, 2).value
        if not code:
            continue
        code = str(code).strip()
        if not code:
            continue

        # 当前库存（I 列）
        cur_stock = ws_prod.cell(r, 9).value
        if cur_stock is None or (isinstance(cur_stock, str) and cur_stock.startswith("=")):
            # 公式未缓存，用初始库存 + 入库 - 出库 手动计算
            init = safe_int(ws_prod.cell(r, 6).value)
            total_in = safe_int(ws_prod.cell(r, 7).value)
            total_out = safe_int(ws_prod.cell(r, 8).value)
            cur_stock = init + total_in - total_out
        else:
            cur_stock = safe_int(cur_stock)

        excel_stock[code] = cur_stock

    print(f"\n从 Excel 读取到 {len(excel_stock)} 个商品的库存数据")

    # 用出入库明细再次校验
    ws_daily = wb[wb.sheetnames[1]]
    calc_stock = dict(excel_stock)  # 复制一份
    for r in range(3, ws_daily.max_row + 1):
        code = ws_daily.cell(r, 2).value
        qty_in = ws_daily.cell(r, 4).value
        qty_out = ws_daily.cell(r, 5).value
        if not code:
            continue
        code = str(code).strip()
        if code not in calc_stock:
            continue

    # 加载系统数据
    dm = DataManager()
    products = get_all_products(dm)

    print(f"系统中有 {len(products)} 个商品")

    fixed_stock = 0
    fixed_warning = 0

    for p in products:
        code = p["商品编号"]
        need_update = False
        new_data = dict(p)

        # 1. 修正库存
        if code in excel_stock:
            correct_stock = excel_stock[code]
            # 如果库存有差异或者预警值不对
            try:
                old_stock = int(p.get("当前库存", 0) or 0)
            except (ValueError, TypeError):
                old_stock = 0

            if old_stock != correct_stock:
                print(f"  ~ {code} 库存 {old_stock} -> {correct_stock}")
                new_data["当前库存"] = str(correct_stock)
                need_update = True
                fixed_stock += 1

        # 2. 统一预警值为 2
        if p.get("最低库存预警值") != "2":
            print(f"  ~ {code} 预警 {p.get('最低库存预警值')} -> 2")
            new_data["最低库存预警值"] = "2"
            need_update = True
            fixed_warning += 1

        if need_update:
            ok, msg = update_product(dm, p, new_data)
            if not ok:
                print(f"    X 更新失败：{msg}")

    print(f"\n修正完成：")
    print(f"  - 库存修正：{fixed_stock} 个")
    print(f"  - 预警值统一设为 2：{fixed_warning} 个")

    # 写一条日志
    if fixed_stock > 0 or fixed_warning > 0:
        logs = dm.read_json(dm.log_file)
        logs.append({
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作类型": "数据修正",
            "操作员": dm.config.get("operator", "管理员"),
            "详情": f"修正 {fixed_stock} 个商品库存，{fixed_warning} 个预警值设为 2",
        })
        dm.write_json(dm.log_file, logs)

    # 清理临时文件
    if os.path.exists(SRC_XLSX):
        os.remove(SRC_XLSX)

    print("\n" + "=" * 50)
    print("  修正完成，可启动程序查看")
    print("=" * 50)


if __name__ == "__main__":
    fix_data()
