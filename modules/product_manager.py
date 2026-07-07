"""
商品档案业务逻辑 — 封装商品的增删改查、图片管理、数据校验

依赖：data_manager (全局单例)
"""

import os
import shutil
import datetime
from modules.data_manager import DataManager


# 商品分类选项
CATEGORIES = ["原料", "成品", "配件"]

# 图片允许的扩展名
ALLOWED_IMAGE_EXT = (".jpg", ".jpeg", ".png", ".gif")


def get_all_products(dm: DataManager):
    """获取全部商品列表"""
    return dm.read_csv(dm.products_file)


def get_products_by_category(dm: DataManager, category=None):
    """获取指定品类的商品列表，默认使用当前选中品类"""
    if category is None:
        category = dm.current_category
    products = get_all_products(dm)
    if not category:
        return products
    return [p for p in products if p.get("品类", "") == category]


def get_product_by_code(dm: DataManager, code: str):
    """根据商品编号查找商品，未找到返回 None"""
    products = get_all_products(dm)
    for p in products:
        if p["商品编号"] == code:
            return p
    return None


def validate_product_data(data: dict, dm: DataManager, is_new: bool = True):
    """
    校验商品数据合法性
    返回 (是否合法, 错误消息列表)
    """
    errors = []

    # 商品编号
    code = data.get("商品编号", "").strip()
    if not code:
        errors.append("商品编号不能为空")
    if is_new:
        existing = get_product_by_code(dm, code)
        if existing:
            errors.append(f"商品编号「{code}」已存在")
    else:
        # 编辑模式：检查编号是否被其他商品占用
        products = get_all_products(dm)
        for p in products:
            if p["商品编号"] == code and p.get("_edit_original_code", "") != code:
                # 仅当编号与原始不同时才检查重复
                pass
        # 简单检查
        for p in products:
            if p["商品编号"] == code and data.get("_row_index", -1) != products.index(p):
                # 暂不处理这种场景，编辑时由调用方处理
                pass

    # 商品名称
    name = data.get("商品名称", "").strip()
    if not name:
        errors.append("商品名称不能为空")

    # 分类
    category = data.get("分类", "").strip()
    if category and category not in CATEGORIES:
        errors.append(f"分类必须是：{'/'.join(CATEGORIES)}")

    # 数字字段校验
    numeric_fields = [
        ("单价", "单价"),
        ("当前库存", "当前库存"),
        ("最低库存预警值", "最低库存预警值"),
    ]
    for field, label in numeric_fields:
        val = data.get(field, "").strip()
        if val:
            try:
                float(val)
            except ValueError:
                errors.append(f"{label}必须为有效数字")
        # 允许为空（新增时默认为0）

    return (len(errors) == 0, errors)


def add_product(dm: DataManager, data: dict):
    """
    新增商品
    data 应包含：商品编号、商品名称、规格、分类、单位、单价、当前库存、最低库存预警值
    返回 (是否成功, 消息)
    """
    # 补全缺失字段
    fields = ["商品编号", "商品名称", "规格", "分类", "单位", "单价", "当前库存", "最低库存预警值", "图片文件"]
    for f in fields:
        if f not in data or data[f] is None:
            data[f] = ""

    # 删除临时字段
    data.pop("_row_index", None)
    data.pop("_edit_original_code", None)

    # 校验
    valid, errors = validate_product_data(data, dm, is_new=True)
    if not valid:
        return (False, "；".join(errors))

    # 写入 CSV
    dm.append_csv(dm.products_file, dm.PRODUCTS_HEADER, data)

    # 写操作日志
    _log_operation(dm, "新增商品", f"新增商品「{data['商品名称']}」(编号 {data['商品编号']})")

    return (True, "商品新增成功")


def update_product(dm: DataManager, old_data: dict, new_data: dict):
    """
    编辑商品（整行替换）
    old_data: 修改前的原始数据
    new_data: 修改后的数据
    """
    # 保留图片文件字段
    if "图片文件" in old_data and not new_data.get("图片文件"):
        new_data["图片文件"] = old_data.get("图片文件", "")

    # 移除临时字段
    new_data.pop("_row_index", None)
    new_data.pop("_edit_original_code", None)

    # 校验（编辑模式下检查编号重复需排除自身）
    code = new_data.get("商品编号", "").strip()
    products = get_all_products(dm)
    for i, p in enumerate(products):
        if p["商品编号"] == old_data.get("商品编号", ""):
            products[i] = new_data
            break

    valid, errors = validate_product_data(new_data, dm, is_new=False)
    if not valid:
        return (False, "；".join(errors))

    # 检查编号是否与其他商品冲突
    for i, p in enumerate(get_all_products(dm)):
        if p["商品编号"] == old_data.get("商品编号", ""):
            continue
        if p["商品编号"] == code:
            return (False, f"商品编号「{code}」已被其他商品使用")

    # 全量重写 CSV
    all_products = get_all_products(dm)
    updated = False
    for i, p in enumerate(all_products):
        if p["商品编号"] == old_data.get("商品编号", ""):
            all_products[i] = new_data
            updated = True
            break

    if not updated:
        # 按图片文件名匹配（兜底）
        old_img = old_data.get("图片文件", "")
        for i, p in enumerate(all_products):
            if p.get("图片文件", "") == old_img and old_img:
                all_products[i] = new_data
                updated = True
                break

    if not updated:
        return (False, "未找到要修改的商品")

    dm.write_csv(dm.products_file, dm.PRODUCTS_HEADER, all_products)

    # 写日志
    _log_operation(dm, "修改商品", f"修改商品「{new_data['商品名称']}」(编号 {new_data['商品编号']})")

    return (True, "商品修改成功")


def delete_product(dm: DataManager, product: dict):
    """
    删除商品（同时删除关联图片文件）
    """
    code = product.get("商品编号", "")
    name = product.get("商品名称", "")
    img_file = product.get("图片文件", "")

    # 从 CSV 中移除
    all_products = get_all_products(dm)
    new_products = [p for p in all_products if p["商品编号"] != code]

    if len(new_products) == len(all_products):
        return (False, f"未找到要删除的商品（编号 {code}）")

    dm.write_csv(dm.products_file, dm.PRODUCTS_HEADER, new_products)

    # 删除关联图片
    if img_file:
        img_path = os.path.join(dm.images_dir, img_file)
        if os.path.exists(img_path):
            try:
                os.remove(img_path)
            except IOError as e:
                print(f"[警告] 删除图片文件失败：{e}")

    # 写日志
    _log_operation(dm, "删除商品", f"删除商品「{name}」(编号 {code})")

    return (True, "商品删除成功")


def search_products(dm: DataManager, keyword: str = "", category: str = "",
                    filter_category: str = None):
    """
    搜索商品
    :param keyword: 按编号或名称模糊搜索（空字符串返回全部）
    :param category: 按商品分类筛选（原料/成品/配件，空字符串不筛选）
    :param filter_category: 按品类筛选（默认当前选中品类，None=当前品类）
    """
    if filter_category is None:
        products = get_products_by_category(dm)
    else:
        products = get_all_products(dm)
        if filter_category:
            products = [p for p in products if p.get("品类", "") == filter_category]

    if keyword:
        keyword = keyword.strip().lower()
        products = [
            p for p in products
            if keyword in p.get("商品编号", "").lower()
            or keyword in p.get("商品名称", "").lower()
            or keyword in p.get("规格", "").lower()
        ]

    if category:
        products = [p for p in products if p.get("分类", "") == category]

    return products


def copy_image_to_repo(dm: DataManager, source_path: str, product_code: str) -> str:
    """
    将图片复制到 images/ 目录，并以商品编号命名
    返回存储在 images/ 中的文件名，失败返回空字符串
    """
    if not source_path or not os.path.exists(source_path):
        return ""

    ext = os.path.splitext(source_path)[1].lower()
    if ext not in ALLOWED_IMAGE_EXT:
        raise ValueError(f"不支持的图片格式，仅允许：{'/'.join(ALLOWED_IMAGE_EXT)}")

    # 目标文件名：商品编号 + 原扩展名
    dest_filename = f"{product_code}{ext}"
    dest_path = os.path.join(dm.images_dir, dest_filename)

    try:
        shutil.copy2(source_path, dest_path)
        return dest_filename
    except IOError as e:
        raise IOError(f"复制图片失败：{e}")


def delete_image_file(dm: DataManager, filename: str):
    """删除 images/ 下的图片文件"""
    if not filename:
        return
    path = os.path.join(dm.images_dir, filename)
    if os.path.exists(path):
        try:
            os.remove(path)
        except IOError as e:
            print(f"[警告] 删除图片失败：{e}")


def _log_operation(dm: DataManager, op_type: str, detail: str):
    """记录操作日志"""
    operator = dm.config.get("operator", "管理员")
    log_entry = {
        "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "操作类型": op_type,
        "操作员": operator,
        "品类": dm.current_category,
        "详情": detail,
    }
    logs = dm.read_json(dm.log_file)
    logs.append(log_entry)
    # 限制日志条目数，防止文件过大（最多保留 10000 条）
    if len(logs) > 10000:
        logs = logs[-10000:]
    dm.write_json(dm.log_file, logs)
