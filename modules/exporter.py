"""
Excel 导出模块 — 将库存、入库记录、出库记录导出为中文表头的 Excel 文件

依赖：openpyxl
"""

import os
import datetime

from modules.data_manager import DataManager
from modules.product_manager import get_all_products


EXPORT_DIR = "导出文件"


def _ensure_export_dir(dm: DataManager):
    """确保导出目录存在"""
    export_path = os.path.join(dm.project_root, EXPORT_DIR)
    os.makedirs(export_path, exist_ok=True)
    return export_path


def export_stock_to_excel(dm: DataManager) -> str:
    """
    导出全部库存到 Excel 文件
    返回保存的文件路径，失败抛出异常
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        raise ImportError("请先安装 openpyxl：pip install openpyxl")

    products = get_all_products(dm)

    wb = Workbook()
    ws = wb.active
    ws.title = "库存总览"

    # 表头样式
    header_font = Font(name="微软雅黑", bold=True, size=11)
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_font_white = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    thin_border = Border(
        left=Side(style="thin"),
        right=Side(style="thin"),
        top=Side(style="thin"),
        bottom=Side(style="thin"),
    )

    # 中文表头
    headers = ["商品编号", "商品名称", "规格", "分类", "单位", "单价", "当前库存", "最低库存预警值"]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font_white
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    # 数据行
    red_fill = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
    for row_idx, p in enumerate(products, 2):
        values = [
            p.get("商品编号", ""),
            p.get("商品名称", ""),
            p.get("规格", ""),
            p.get("分类", ""),
            p.get("单位", ""),
            p.get("单价", ""),
            p.get("当前库存", "0"),
            p.get("最低库存预警值", "0"),
        ]
        for col, val in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col, value=val)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center", vertical="center")

            # 低库存标红
            try:
                stock = float(p.get("当前库存", 0) or 0)
                warning = float(p.get("最低库存预警值", 0) or 0)
                if warning > 0 and stock < warning:
                    cell.fill = red_fill
            except (ValueError, TypeError):
                pass

    # 调整列宽
    col_widths = [12, 20, 15, 10, 8, 10, 12, 16]
    for i, width in enumerate(col_widths, 1):
        ws.column_dimensions[chr(64 + i)].width = width

    # 冻结首行
    ws.freeze_panes = "A2"

    # 保存
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    export_path = _ensure_export_dir(dm)
    filename = f"库存总览_{timestamp}.xlsx"
    filepath = os.path.join(export_path, filename)
    wb.save(filepath)
    return filepath


def export_inbound_to_excel(dm: DataManager) -> str:
    """
    导出入库记录到 Excel
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        raise ImportError("请先安装 openpyxl：pip install openpyxl")

    records = dm.read_csv(dm.inbound_file)

    wb = Workbook()
    ws = wb.active
    ws.title = "入库记录"

    header_font_white = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )

    headers = ["入库编号", "商品编号", "商品名称", "入库数量", "入库时间", "操作员", "备注"]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font_white
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    for row_idx, r in enumerate(records, 2):
        values = [r.get(h, "") for h in headers]
        for col, val in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col, value=val)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center", vertical="center")

    col_widths = [16, 12, 20, 10, 18, 10, 20]
    for i, width in enumerate(col_widths, 1):
        ws.column_dimensions[chr(64 + i)].width = width
    ws.freeze_panes = "A2"

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    export_path = _ensure_export_dir(dm)
    filename = f"入库记录_{timestamp}.xlsx"
    filepath = os.path.join(export_path, filename)
    wb.save(filepath)
    return filepath


def export_outbound_to_excel(dm: DataManager) -> str:
    """
    导出出库记录到 Excel
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except ImportError:
        raise ImportError("请先安装 openpyxl：pip install openpyxl")

    records = dm.read_csv(dm.outbound_file)

    wb = Workbook()
    ws = wb.active
    ws.title = "出库记录"

    header_font_white = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    thin_border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )

    headers = ["出库编号", "商品编号", "商品名称", "出库数量", "出库时间", "操作员", "出库事由"]
    for col, header in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col, value=header)
        cell.font = header_font_white
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin_border

    for row_idx, r in enumerate(records, 2):
        values = [r.get(h, "") for h in headers]
        for col, val in enumerate(values, 1):
            cell = ws.cell(row=row_idx, column=col, value=val)
            cell.border = thin_border
            cell.alignment = Alignment(horizontal="center", vertical="center")

    col_widths = [16, 12, 20, 10, 18, 10, 20]
    for i, width in enumerate(col_widths, 1):
        ws.column_dimensions[chr(64 + i)].width = width
    ws.freeze_panes = "A2"

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    export_path = _ensure_export_dir(dm)
    filename = f"出库记录_{timestamp}.xlsx"
    filepath = os.path.join(export_path, filename)
    wb.save(filepath)
    return filepath
