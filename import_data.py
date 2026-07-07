"""
完整数据导入脚本 — 清空旧数据 → 从 Excel 重新导入（含图片）

功能：
  1. 清空所有现有商品、出入库记录、日志
  2. 从「出（入）库表.XLS」导入商品档案
  3. 提取 Excel 中嵌入的 39 张商品图片到 images/ 目录
  4. 导入历史出入库记录（不影响当前库存）
"""

import sys
import os
import shutil
import zipfile
import datetime
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from openpyxl import load_workbook

# 模块导入放在函数内避免循环
from modules.data_manager import DataManager
from modules.product_manager import (
    add_product, get_product_by_code, update_product, delete_product
)


# ════════════════════════════════════════════════════════════════
# 常量
# ════════════════════════════════════════════════════════════════
BASE = os.path.dirname(os.path.abspath(__file__))
SRC_XLS = os.path.join(BASE, "出（入库）表 - .XLSx")  # 注意实际后缀
SRC_XLSX = os.path.join(BASE, "temp_import.xlsx")
IMAGES_DIR = os.path.join(BASE, "images")

# openpyxl data_only 读取时 sheet 索引
SHEET_PRODUCT_IDX = 0  # 商品库存总表
SHEET_DAILY_IDX = 1    # 每日出入库明细


# ════════════════════════════════════════════════════════════════
# 辅助函数
# ════════════════════════════════════════════════════════════════

def safe_int(val, default=0):
    if val is None:
        return default
    if isinstance(val, (int, float)):
        return int(val)
    try:
        return int(float(str(val).strip()))
    except (ValueError, TypeError):
        return default


def get_category(code):
    """根据编号前缀推断统一分类"""
    return "成品"  # 所有商品都是成品


def find_xlsx():
    """找到可读的 Excel，必要时复制"""
    if os.path.exists(SRC_XLSX):
        os.remove(SRC_XLSX)
    if not os.path.exists(SRC_XLS):
        raise FileNotFoundError(f"未找到：{SRC_XLS}")
    print(f"正在复制: {SRC_XLS}")
    shutil.copy2(SRC_XLS, SRC_XLSX)
    return SRC_XLSX


# ════════════════════════════════════════════════════════════════
# 核心：提取嵌入图片 → 映射到商品编号
# ════════════════════════════════════════════════════════════════

def extract_images(xlsx_path):
    """
    从 Excel 提取嵌入图片，按商品编号命名存入 images/

    返回: {商品编号: 图片文件名} 的映射字典
    """
    print("\n>> 提取嵌入图片...")

    # 解压 xlsx
    extract_dir = os.path.join(BASE, "_xlsx_tmp")
    if os.path.exists(extract_dir):
        shutil.rmtree(extract_dir)
    os.makedirs(extract_dir)

    with zipfile.ZipFile(xlsx_path, 'r') as z:
        z.extractall(extract_dir)

    # ── 读取 sheet1 XML → 找出每行商品编号与 DISPIMG ID 的关系 ──
    ns = {
        's': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
    }
    sheet1_path = os.path.join(extract_dir, 'xl/worksheets/sheet1.xml')
    tree = ET.parse(sheet1_path)
    root = tree.getroot()

    # 行号 → (商品编号, DISPIMG ID)
    row_to_product = {}   # {行号: 商品编号}
    row_to_image_id = {}  # {行号: DISPIMG图片ID}

    for row_elem in root.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row'):
        row_num = int(row_elem.get('r'))
        product_code = None
        image_id = None

        for cell in row_elem:
            ref = cell.get('r', '')
            # 判断列
            col_letter = ''.join(c for c in ref if c.isalpha()).upper()

            # 找 cell 里的值
            val_elem = cell.find('s:v', ns)
            # 实际上对于 formula 可能在 f 标签里
            f_elem = cell.find('s:f', ns)
            if f_elem is not None and f_elem.text:
                formula = f_elem.text
                if 'DISPIMG' in formula and 'ID_' in formula:
                    # 提取图片 ID
                    import re
                    m = re.search(r'ID_[A-F0-9]+', formula)
                    if m:
                        image_id = m.group(0)

        # 从 openpyxl 读取的行数据中我们已经知道商品编号
        # 这里用 openpyxl 来获取，因为 sharedStrings 解析太复杂
        # 我们只做图片提取，商品编号映射在后续步骤用 openpyxl 完成

    # 实际上用 openpyxl 更方便获取商品编号, 我们直接用 openpyxl 扫描
    wb = load_workbook(xlsx_path, data_only=True)
    ws = wb[wb.sheetnames[SHEET_PRODUCT_IDX]]



    # ── 一步到位扫描 sheet1 XML：行号 → (商品编号, DISPIMG ID) ──
    import re
    product_image_map = {}

    # 构建 shared strings 查找表
    ss_path = os.path.join(extract_dir, 'xl/sharedStrings.xml')
    ss_tree = ET.parse(ss_path)
    ss_root = ss_tree.getroot()
    shared_strings = []
    for si in ss_root.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si'):
        text_parts = []
        for t in si.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t'):
            if t.text:
                text_parts.append(t.text)
        shared_strings.append(''.join(text_parts))

    def get_cell_text(cell):
        """从单元格 XML 元素中提取文本值（含共享字符串解析）"""
        # 检查是否有公式
        f_elem = cell.find('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}f')
        if f_elem is not None and f_elem.text:
            return None  # 公式结果不从这里读

        v_elem = cell.find('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v')
        if v_elem is None or not v_elem.text:
            return None

        cell_type = cell.get('t', '')
        if cell_type == 's':  # shared string
            idx = int(v_elem.text)
            if 0 <= idx < len(shared_strings):
                return shared_strings[idx]
            return None
        else:
            return v_elem.text.strip()

    for row_elem in root.iter('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row'):
        row_num = int(row_elem.get('r'))
        if row_num < 3:
            continue

        code = None
        image_id = None

        for cell in row_elem:
            ref = cell.get('r', '')
            col_letter = ''.join(c for c in ref if c.isalpha()).upper()

            # B 列：商品编号
            if col_letter == 'B':
                code = get_cell_text(cell)

            # 任一列：检查 DISPIMG 公式
            f_elem = cell.find('{http://schemas.openxmlformats.org/spreadsheetml/2006/main}f')
            if f_elem is not None and f_elem.text:
                formula = f_elem.text
                if 'DISPIMG' in formula:
                    m = re.search(r'ID_[A-F0-9]+', formula)
                    if m:
                        image_id = m.group(0)

        if code and image_id:
            product_image_map[code] = image_id

    print(f"  找到 {len(product_image_map)} 个商品有图片映射")

    # ── 读取 cellimages.xml → 图片 ID → rId 映射 ──
    ci_path = os.path.join(extract_dir, 'xl/cellimages.xml')
    ci_tree = ET.parse(ci_path)
    ci_root = ci_tree.getroot()

    # 命名空间
    ns_draw = {
        'etc': 'http://www.wps.cn/officeDocument/2017/etCustomData',
        'xdr': 'http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing',
        'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
        'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    }

    image_id_to_rid = {}  # DISPIMG图片ID → rId
    for cell_img in ci_root.iter('{http://www.wps.cn/officeDocument/2017/etCustomData}cellImage'):
        pic = cell_img.find('.//xdr:pic', ns_draw)
        if pic is None:
            continue
        cNvPr = pic.find('.//xdr:cNvPr', ns_draw)
        if cNvPr is None:
            continue
        img_name = cNvPr.get('name', '')
        blip = pic.find('.//a:blip', ns_draw)
        if blip is None:
            continue
        rid = blip.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed', '')
        if img_name and rid:
            image_id_to_rid[img_name] = rid

    print(f"  cellimages.xml 中 {len(image_id_to_rid)} 个图片映射")

    # ── 读取 cellimages.xml.rels → rId → 实际图片文件 ──
    rels_path = os.path.join(extract_dir, 'xl/_rels/cellimages.xml.rels')
    rels_tree = ET.parse(rels_path)
    rels_root = rels_tree.getroot()

    rid_to_target = {}
    for rel in rels_root:
        rid = rel.get('Id', '')
        target = rel.get('Target', '')
        if rid and target:
            rid_to_target[rid] = target

    print(f"  rels 中 {len(rid_to_target)} 个文件映射")

    # ── 组装最终映射: 商品编号 → 图片文件名 ──
    result = {}
    media_dir = os.path.join(extract_dir, 'xl/media')

    for code, img_id in product_image_map.items():
        if img_id in image_id_to_rid:
            rid = image_id_to_rid[img_id]
            if rid in rid_to_target:
                rel_path = rid_to_target[rid]
                img_filename = os.path.basename(rel_path)
                src_img = os.path.join(media_dir, img_filename)
                if os.path.exists(src_img):
                    # 获取扩展名
                    ext = os.path.splitext(img_filename)[1].lower()
                    # 替换 Windows 文件名非法字符
                    safe_code = code.replace("*", "_").replace("?", "_").replace(":", "_").replace("|", "_").replace("<", "_").replace(">", "_").replace("/", "_").replace("\\", "_").replace("\"", "_")
                    dest_name = f"{safe_code}{ext}"
                    dest_path = os.path.join(IMAGES_DIR, dest_name)
                    shutil.copy2(src_img, dest_path)
                    result[code] = dest_name
                    print(f"  [OK] {code} → {dest_name}")

    # 清理临时目录
    shutil.rmtree(extract_dir)

    print(f"\n  共成功提取 {len(result)} 张商品图片")
    return result


# ════════════════════════════════════════════════════════════════
# 清空数据
# ════════════════════════════════════════════════════════════════

def clear_all_data(dm):
    """清空所有商品、出入库记录、日志"""
    print("\n>> 清空现有数据...")
    files = [dm.products_file, dm.inbound_file, dm.outbound_file, dm.log_file]
    for f in files:
        if os.path.exists(f):
            os.remove(f)

    # 清空 images 目录
    if os.path.exists(IMAGES_DIR):
        for fname in os.listdir(IMAGES_DIR):
            fpath = os.path.join(IMAGES_DIR, fname)
            if os.path.isfile(fpath):
                os.remove(fpath)

    dm._init_data_files()
    # 重置备份标记
    dm.config["last_backup_date"] = ""
    dm.save_config()
    print("  [OK] 已清空所有数据")


# ════════════════════════════════════════════════════════════════
# 主流程
# ════════════════════════════════════════════════════════════════

def import_data():
    print("=" * 60)
    print("  仓库管理系统 -- 完整数据导入（含图片）")
    print("=" * 60)

    # 1. 准备 Excel
    xlsx_path = find_xlsx()
    print(f"  文件大小：{os.path.getsize(xlsx_path) / 1024:.0f} KB")

    # 2. 初始化数据管理器
    dm = DataManager()

    # 3. 清空旧数据
    clear_all_data(dm)

    # 4. 提取图片
    image_map = extract_images(xlsx_path)

    # 5. 打开 Excel 读取数据
    wb = load_workbook(xlsx_path, data_only=True)
    ws_prod = wb[wb.sheetnames[SHEET_PRODUCT_IDX]]
    ws_daily = wb[wb.sheetnames[SHEET_DAILY_IDX]]

    # ══════════════════════════════════════════════════════════
    # 6. 导入商品档案
    # ══════════════════════════════════════════════════════════
    print("\n>> 导入商品档案...")
    added = 0
    named = 0
    imaged = 0

    for r in range(3, ws_prod.max_row + 1):
        code = ws_prod.cell(r, 2).value
        if not code:
            continue
        code = str(code).strip()
        if not code:
            continue

        # 商品名称
        raw_name = ws_prod.cell(r, 3).value
        is_img_cell = False
        if raw_name and isinstance(raw_name, str) and ("_xlfn" in raw_name or "DISPIMG" in raw_name):
            is_img_cell = True
            raw_name = f"（图片商品）{code}"
        name = str(raw_name).strip() if raw_name else code

        # 规格 = 颜色（跳过 DISPIMG 公式）
        color = ws_prod.cell(r, 4).value
        if color and isinstance(color, str) and ("_xlfn" in color or "DISPIMG" in color):
            color = ""
        spec = str(color).strip() if color else ""

        # 单位
        unit = ws_prod.cell(r, 5).value
        unit = str(unit).strip() if unit else "个"

        # 当前库存
        cur_stock = ws_prod.cell(r, 9).value
        if cur_stock is None or (isinstance(cur_stock, str) and cur_stock.startswith("=")):
            cur_stock = safe_int(ws_prod.cell(r, 6).value)
        else:
            cur_stock = safe_int(cur_stock)

        # 预警值
        warning = safe_int(ws_prod.cell(r, 10).value, 2)

        # 图片
        img_file = image_map.get(code, "")

        data = {
            "商品编号": code,
            "商品名称": name,
            "规格": spec,
            "分类": get_category(code),
            "单位": unit,
            "单价": "",
            "当前库存": str(cur_stock),
            "最低库存预警值": str(warning),
            "图片文件": img_file,
        }

        ok, msg = add_product(dm, data)
        if ok:
            added += 1
            if not is_img_cell:
                named += 1
            if img_file:
                imaged += 1
            name_display = (name[:18] + "..") if len(name) > 20 else name
            img_flag = "[IMG]" if img_file else " "
            print(f"  {img_flag} {code}  {name_display:20s}  库存{cur_stock:>3}  预警{warning}  {spec}")
        else:
            print(f"  [X] {code} 导入失败：{msg}")

    print(f"\n  商品：{added} 个（{named} 个有名称，{imaged} 个有图片）")
    not_named = added - named
    if not_named:
        print(f"  [!] {not_named} 个商品名称为占位符（图片嵌入），可手动修改")

    # ══════════════════════════════════════════════════════════
    # 7. 导入出入库记录（历史数据，不影响库存）
    # ══════════════════════════════════════════════════════════
    print("\n>> 导入历史出入库记录...")
    in_cnt = 0
    out_cnt = 0
    now = datetime.datetime.now()

    for r in range(3, ws_daily.max_row + 1):
        date_val = ws_daily.cell(r, 1).value
        code = ws_daily.cell(r, 2).value
        qty_in = ws_daily.cell(r, 4).value
        qty_out = ws_daily.cell(r, 5).value
        operator = ws_daily.cell(r, 6).value
        remark = ws_daily.cell(r, 7).value

        if not code:
            continue
        code = str(code).strip()

        if hasattr(date_val, "strftime"):
            dt_str = date_val.strftime("%Y-%m-%d %H:%M:%S")
            dt_tag = date_val.strftime("%Y%m%d")
        else:
            dt_str = now.strftime("%Y-%m-%d %H:%M:%S")
            dt_tag = now.strftime("%Y%m%d")

        op = str(operator).strip() if operator else "管理员"
        rmk = str(remark).strip() if remark else ""
        product = get_product_by_code(dm, code)
        pname = product["商品名称"] if product else code

        qty_in = safe_int(qty_in)
        if qty_in > 0:
            dm.append_csv(dm.inbound_file, dm.INBOUND_HEADER, {
                "入库编号": f"IMP{dt_tag}{(r % 1000):03d}",
                "商品编号": code,
                "商品名称": pname,
                "入库数量": str(qty_in),
                "入库时间": dt_str,
                "操作员": op,
                "备注": rmk,
            })
            in_cnt += 1

        qty_out = safe_int(qty_out)
        if qty_out > 0:
            dm.append_csv(dm.outbound_file, dm.OUTBOUND_HEADER, {
                "出库编号": f"OMP{dt_tag}{(r % 1000):03d}",
                "商品编号": code,
                "商品名称": pname,
                "出库数量": str(qty_out),
                "出库时间": dt_str,
                "操作员": op,
                "出库事由": rmk,
            })
            out_cnt += 1

    print(f"  入库 {in_cnt} 条，出库 {out_cnt} 条")

    # ── 日志 ──
    if added > 0 or in_cnt + out_cnt > 0:
        operator = dm.config.get("operator", "管理员")
        logs = dm.read_json(dm.log_file)
        logs.append({
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作类型": "数据导入",
            "操作员": operator,
            "详情": f"从Excel重新导入 {added} 个商品（{imaged} 张图片）、{in_cnt} 条入库、{out_cnt} 条出库",
        })
        dm.write_json(dm.log_file, logs)

    # 清理临时 xlsx
    if os.path.exists(SRC_XLSX):
        os.remove(SRC_XLSX)

    print("\n" + "=" * 60)
    print("  导入完成！")
    print(f"    - 商品档案：{added} 个（含 {imaged} 张图片）")
    print(f"    - 入库记录：{in_cnt} 条")
    print(f"    - 出库记录：{out_cnt} 条")
    if not_named:
        print(f"    - [!] {not_named} 个商品名称需手动补充")
    print("=" * 60)
    print("\n启动程序：python main.py")


if __name__ == "__main__":
    import_data()
