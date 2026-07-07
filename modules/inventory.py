"""
出入库业务逻辑 — 入库单/出库单处理、库存变更、日志记录

依赖：data_manager (全局单例)
"""

import datetime
from modules.data_manager import DataManager
from modules.product_manager import get_all_products, get_product_by_code


def do_inbound(dm: DataManager, product_code: str, quantity: int,
               operator: str = "", remark: str = ""):
    """
    执行入库操作
    :param dm: 数据管理器
    :param product_code: 商品编号
    :param quantity: 入库数量（正整数）
    :param operator: 操作员
    :param remark: 备注
    :return: (是否成功, 消息)
    """
    # 校验参数
    if not product_code:
        return (False, "请选择商品")

    try:
        quantity = int(quantity)
    except (ValueError, TypeError):
        return (False, "入库数量必须为整数")

    if quantity <= 0:
        return (False, "入库数量必须大于 0")

    # 查找商品
    product = get_product_by_code(dm, product_code)
    if not product:
        return (False, f"未找到商品（编号 {product_code}）")

    # 更新库存
    try:
        current_stock = int(product.get("当前库存", 0) or 0)
    except (ValueError, TypeError):
        current_stock = 0

    new_stock = current_stock + quantity

    # 更新 products.csv 中的库存
    products = get_all_products(dm)
    for p in products:
        if p["商品编号"] == product_code:
            p["当前库存"] = str(new_stock)
            break

    dm.write_csv(dm.products_file, dm.PRODUCTS_HEADER, products)

    # 添加入库记录
    inbound_code = dm.generate_inbound_code()
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    inbound_record = {
        "入库编号": inbound_code,
        "商品编号": product_code,
        "商品名称": product.get("商品名称", ""),
        "入库数量": str(quantity),
        "入库时间": now,
        "操作员": operator or dm.config.get("operator", "管理员"),
        "备注": remark,
        "品类": product.get("品类", dm.current_category),
    }
    dm.append_csv(dm.inbound_file, dm.INBOUND_HEADER, inbound_record)

    # 写日志
    op_detail = f"入库商品「{product['商品名称']}」{quantity}{product.get('单位', '件')}，备注：{remark}" if remark else f"入库商品「{product['商品名称']}」{quantity}{product.get('单位', '件')}"
    _log_operation(dm, "入库", op_detail)

    return (True, f"入库成功！「{product['商品名称']}」库存 {current_stock} → {new_stock}")


def do_outbound(dm: DataManager, product_code: str, quantity: int,
                operator: str = "", reason: str = ""):
    """
    执行出库操作
    :param dm: 数据管理器
    :param product_code: 商品编号
    :param quantity: 出库数量（正整数）
    :param operator: 操作员
    :param reason: 出库事由
    :return: (是否成功, 消息)
    """
    # 校验参数
    if not product_code:
        return (False, "请选择商品")

    try:
        quantity = int(quantity)
    except (ValueError, TypeError):
        return (False, "出库数量必须为整数")

    if quantity <= 0:
        return (False, "出库数量必须大于 0")

    # 查找商品
    product = get_product_by_code(dm, product_code)
    if not product:
        return (False, f"未找到商品（编号 {product_code}）")

    # 检查库存
    try:
        current_stock = int(product.get("当前库存", 0) or 0)
    except (ValueError, TypeError):
        current_stock = 0

    if quantity > current_stock:
        return (
            False,
            f"库存不足！商品「{product['商品名称']}」当前库存 {current_stock} "
            f"{product.get('单位', '件')}，不足出库 {quantity} {product.get('单位', '件')}"
        )

    new_stock = current_stock - quantity

    # 更新 products.csv 中的库存
    products = get_all_products(dm)
    for p in products:
        if p["商品编号"] == product_code:
            p["当前库存"] = str(new_stock)
            break

    dm.write_csv(dm.products_file, dm.PRODUCTS_HEADER, products)

    # 添加出库记录
    outbound_code = dm.generate_outbound_code()
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    outbound_record = {
        "出库编号": outbound_code,
        "商品编号": product_code,
        "商品名称": product.get("商品名称", ""),
        "出库数量": str(quantity),
        "出库时间": now,
        "操作员": operator or dm.config.get("operator", "管理员"),
        "出库事由": reason,
        "品类": product.get("品类", dm.current_category),
    }
    dm.append_csv(dm.outbound_file, dm.OUTBOUND_HEADER, outbound_record)

    # 写日志
    op_detail = f"出库商品「{product['商品名称']}」{quantity}{product.get('单位', '件')}，事由：{reason}" if reason else f"出库商品「{product['商品名称']}」{quantity}{product.get('单位', '件')}"
    _log_operation(dm, "出库", op_detail)

    return (True, f"出库成功！「{product['商品名称']}」库存 {current_stock} → {new_stock}")


def delete_inbound_record(dm: DataManager, inbound_code: str):
    """
    删除入库记录并回滚库存
    :param dm: 数据管理器
    :param inbound_code: 入库编号
    :return: (是否成功, 消息)
    """
    if not inbound_code:
        return (False, "请选择要删除的入库记录")

    records = dm.read_csv(dm.inbound_file)
    target = None
    new_records = []

    for r in records:
        if r.get("入库编号", "") == inbound_code:
            target = r
        else:
            new_records.append(r)

    if not target:
        return (False, f"未找到入库记录（编号 {inbound_code}）")

    # 回滚库存：减去当时入库的数量
    product_code = target.get("商品编号", "")
    quantity = int(target.get("入库数量", 0) or 0)
    product = get_product_by_code(dm, product_code)

    if product:
        try:
            current_stock = int(product.get("当前库存", 0) or 0)
        except (ValueError, TypeError):
            current_stock = 0
        new_stock = max(0, current_stock - quantity)  # 不低于 0

        products = get_all_products(dm)
        for p in products:
            if p["商品编号"] == product_code:
                p["当前库存"] = str(new_stock)
                break
        dm.write_csv(dm.products_file, dm.PRODUCTS_HEADER, products)

    # 写回 CSV
    dm.write_csv(dm.inbound_file, dm.INBOUND_HEADER, new_records)

    # 写日志
    product_name = target.get("商品名称", "")
    _log_operation(dm, "删除入库",
                   f"删除入库记录「{inbound_code}」{product_name} x{quantity}，已回滚库存")
    return (True, f"入库记录已删除，库存已回滚")


def delete_outbound_record(dm: DataManager, outbound_code: str):
    """
    删除出库记录并回滚库存
    :param dm: 数据管理器
    :param outbound_code: 出库编号
    :return: (是否成功, 消息)
    """
    if not outbound_code:
        return (False, "请选择要删除的出库记录")

    records = dm.read_csv(dm.outbound_file)
    target = None
    new_records = []

    for r in records:
        if r.get("出库编号", "") == outbound_code:
            target = r
        else:
            new_records.append(r)

    if not target:
        return (False, f"未找到出库记录（编号 {outbound_code}）")

    # 回滚库存：加回当时出库的数量
    product_code = target.get("商品编号", "")
    quantity = int(target.get("出库数量", 0) or 0)
    product = get_product_by_code(dm, product_code)

    if product:
        try:
            current_stock = int(product.get("当前库存", 0) or 0)
        except (ValueError, TypeError):
            current_stock = 0
        new_stock = current_stock + quantity

        products = get_all_products(dm)
        for p in products:
            if p["商品编号"] == product_code:
                p["当前库存"] = str(new_stock)
                break
        dm.write_csv(dm.products_file, dm.PRODUCTS_HEADER, products)

    # 写回 CSV
    dm.write_csv(dm.outbound_file, dm.OUTBOUND_HEADER, new_records)

    # 写日志
    product_name = target.get("商品名称", "")
    _log_operation(dm, "删除出库",
                   f"删除出库记录「{outbound_code}」{product_name} x{quantity}，已回滚库存")
    return (True, f"出库记录已删除，库存已回滚")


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
    if len(logs) > 10000:
        logs = logs[-10000:]
    dm.write_json(dm.log_file, logs)
