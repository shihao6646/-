"""
数据管理层 — 负责所有本地文件的读写、备份、编码生成

功能：
  - CSV 文件读写（自动创建表头、空文件容错）
  - JSON 文件读写（损坏检测与自动恢复）
  - 每日自动备份 data/ 目录
  - 商品编码自动生成（P001、P002...）
  - 配置文件读写
"""

import os
import csv
import json
import shutil
import hashlib
import datetime


class DataManager:
    """核心数据管理器，所有文件操作均通过此类进行"""

    # 品类 CSV 表头
    CATEGORIES_HEADER = ["品类编号", "品类名称"]

    # 默认品类
    DEFAULT_CATEGORY = "冰箱贴"

    # 商品 CSV 表头（含品类）
    PRODUCTS_HEADER = [
        "商品编号", "商品名称", "规格", "分类",
        "单位", "单价", "当前库存", "最低库存预警值", "图片文件", "品类"
    ]

    # 入库 CSV 表头（含品类）
    INBOUND_HEADER = [
        "入库编号", "商品编号", "商品名称", "入库数量",
        "入库时间", "操作员", "备注", "品类"
    ]

    # 出库 CSV 表头（含品类）
    OUTBOUND_HEADER = [
        "出库编号", "商品编号", "商品名称", "出库数量",
        "出库时间", "操作员", "出库事由", "品类"
    ]

    def __init__(self, config_file="config.json"):
        """
        初始化数据管理器
        :param config_file: 配置文件路径（相对项目根目录）
        """
        # 定位项目根目录（config.json 所在目录的上一级，或当前目录）
        self.project_root = self._find_project_root(config_file)
        self.config_file = os.path.join(self.project_root, config_file)

        # 加载配置
        self.config = self._load_config()

        # 确定各目录路径
        self.data_dir = os.path.join(self.project_root, self.config.get("data_dir", "data/"))
        self.images_dir = os.path.join(self.project_root, self.config.get("images_dir", "images/"))

        # 各数据文件路径
        self.products_file = os.path.join(self.data_dir, "products.csv")
        self.inbound_file = os.path.join(self.data_dir, "inbound.csv")
        self.outbound_file = os.path.join(self.data_dir, "outbound.csv")
        self.log_file = os.path.join(self.data_dir, "log.json")
        self.categories_file = os.path.join(self.data_dir, "categories.csv")

        # 当前选中的品类
        self.current_category = ""

        # 确保目录存在
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.images_dir, exist_ok=True)

        # 初始化数据文件（若不存在则创建含表头的空文件）
        self._init_data_files()

        # 品类迁移（兼容旧数据）
        self._migrate_categories()

        # 设置默认品类
        cats = self.get_categories()
        if cats:
            self.current_category = cats[0]["品类名称"]
        elif self.DEFAULT_CATEGORY:
            # 无品类时创建默认
            self.add_category(self.DEFAULT_CATEGORY)
            self.current_category = self.DEFAULT_CATEGORY

        # 执行自动备份
        self._auto_backup()

    # ------------------------------------------------------------------
    # 路径与初始化
    # ------------------------------------------------------------------

    @staticmethod
    def _find_project_root(config_file):
        """查找项目根目录：从当前目录开始，查找含 config_file 的目录"""
        # 先看 config_file 是否已存在
        if os.path.exists(config_file):
            return os.path.dirname(os.path.abspath(config_file)) or os.getcwd()

        # 查看当前目录
        if os.path.exists(os.path.join(os.getcwd(), config_file)):
            return os.getcwd()

        # 查看当前目录的父级
        parent = os.path.dirname(os.getcwd())
        if os.path.exists(os.path.join(parent, config_file)):
            return parent

        # 都找不到则返回当前目录
        return os.getcwd()

    def _load_config(self):
        """加载配置文件，若不存在则创建默认配置"""
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                print(f"[警告] 配置文件损坏，已重置为默认配置：{e}")
                return self._create_default_config()
        else:
            return self._create_default_config()

    def _create_default_config(self):
        """创建默认配置文件"""
        default = {
            "operator": "管理员",
            "password_hash": "",
            "data_dir": "data/",
            "images_dir": "images/",
            "last_backup_date": ""
        }
        try:
            os.makedirs(os.path.dirname(self.config_file), exist_ok=True)
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(default, f, ensure_ascii=False, indent=2)
        except IOError as e:
            print(f"[警告] 无法创建配置文件：{e}")
        return default

    def save_config(self):
        """保存当前配置到文件"""
        try:
            with open(self.config_file, "w", encoding="utf-8") as f:
                json.dump(self.config, f, ensure_ascii=False, indent=2)
        except IOError as e:
            raise IOError(f"无法保存配置文件：{e}")

    # ------------------------------------------------------------------
    # 密码管理
    # ------------------------------------------------------------------

    def set_password(self, password: str):
        """
        设置管理员密码（存储 SHA256 哈希）
        传空字符串表示清除密码
        """
        if password:
            self.config["password_hash"] = hashlib.sha256(password.encode("utf-8")).hexdigest()
        else:
            self.config["password_hash"] = ""
        self.save_config()

    def verify_password(self, password: str) -> bool:
        """
        验证密码是否正确
        若未设置密码（password_hash 为空），直接返回 True（无需验证）
        """
        stored_hash = self.config.get("password_hash", "")
        if not stored_hash:
            return True  # 未设密码，直接通过
        if not password:
            return False
        input_hash = hashlib.sha256(password.encode("utf-8")).hexdigest()
        return input_hash == stored_hash

    def has_password(self) -> bool:
        """是否已设置密码"""
        return bool(self.config.get("password_hash", ""))

    def _init_data_files(self):
        """创建数据文件（若不存在），并写入表头"""
        files_headers = [
            (self.products_file, self.PRODUCTS_HEADER),
            (self.inbound_file, self.INBOUND_HEADER),
            (self.outbound_file, self.OUTBOUND_HEADER),
            (self.categories_file, self.CATEGORIES_HEADER),
        ]
        for file_path, headers in files_headers:
            if not os.path.exists(file_path):
                try:
                    with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                        writer = csv.writer(f)
                        writer.writerow(headers)
                except IOError as e:
                    print(f"[警告] 无法创建数据文件 {file_path}：{e}")

        # 初始化日志文件（JSON 数组）
        if not os.path.exists(self.log_file):
            try:
                with open(self.log_file, "w", encoding="utf-8") as f:
                    json.dump([], f, ensure_ascii=False, indent=2)
            except IOError as e:
                print(f"[警告] 无法创建日志文件：{e}")

    # ------------------------------------------------------------------
    # CSV 读写
    # ------------------------------------------------------------------

    def read_csv(self, file_path):
        """
        读取 CSV 文件，返回列表（每行为字典）
        文件不存在或为空时返回空列表
        """
        if not os.path.exists(file_path):
            return []
        try:
            with open(file_path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                rows = []
                for row in reader:
                    # 跳过完全空行
                    if any(v.strip() for v in row.values() if v):
                        # 去除键值两端的空白
                        cleaned = {k.strip(): v.strip() for k, v in row.items()}
                        rows.append(cleaned)
                return rows
        except (csv.Error, IOError) as e:
            print(f"[警告] 读取 CSV 文件出错 {file_path}：{e}")
            return []

    def write_csv(self, file_path, headers, data):
        """
        写入 CSV 文件
        :param file_path: 文件路径
        :param headers: 表头列表
        :param data: 字典列表，键需与 headers 一致
        """
        try:
            # 确保目录存在
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=headers)
                writer.writeheader()
                writer.writerows(data)
        except IOError as e:
            raise IOError(f"写入 CSV 文件失败 {file_path}：{e}")

    def append_csv(self, file_path, headers, row_dict):
        """
        追加一行到 CSV 文件
        :param file_path: 文件路径
        :param headers: 表头列表
        :param row_dict: 字典，键需与 headers 一致
        """
        try:
            # 若文件不存在则先创建含表头的文件
            if not os.path.exists(file_path):
                os.makedirs(os.path.dirname(file_path), exist_ok=True)
                with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(f, fieldnames=headers)
                    writer.writeheader()

            with open(file_path, "a", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=headers)
                writer.writerow(row_dict)
        except IOError as e:
            raise IOError(f"追加 CSV 文件失败 {file_path}：{e}")

    # ------------------------------------------------------------------
    # JSON 读写（带损坏恢复）
    # ------------------------------------------------------------------

    def read_json(self, file_path):
        """
        读取 JSON 文件，若损坏则自动备份并重置
        返回列表或字典
        """
        if not os.path.exists(file_path):
            return []
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read().strip()
                if not content:
                    return []
                return json.loads(content)
        except (json.JSONDecodeError, IOError) as e:
            # 文件损坏：备份后重置
            backup_path = file_path + ".bak." + datetime.datetime.now().strftime("%Y%m%d%H%M%S")
            try:
                shutil.copy2(file_path, backup_path)
                print(f"[警告] 文件 {file_path} 已损坏，已备份至 {backup_path}，已重置为空文件")
            except IOError:
                print(f"[警告] 文件 {file_path} 已损坏，无法备份，已重置为空文件")
            # 重置为空数据
            empty = [] if file_path.endswith(".json") else {}
            self.write_json(file_path, empty)
            return empty

    def write_json(self, file_path, data):
        """写入 JSON 文件"""
        try:
            os.makedirs(os.path.dirname(file_path), exist_ok=True)
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except IOError as e:
            raise IOError(f"写入 JSON 文件失败 {file_path}：{e}")

    # ------------------------------------------------------------------
    # 商品编码生成
    # ------------------------------------------------------------------

    def generate_product_code(self):
        """
        自动生成下一个商品编号（P001, P002 ...）
        基于现有商品的最大编码递增
        """
        products = self.read_csv(self.products_file)
        max_num = 0
        for p in products:
            code = p.get("商品编号", "")
            if code.startswith("P") and code[1:].isdigit():
                num = int(code[1:])
                if num > max_num:
                    max_num = num
        return f"P{max_num + 1:03d}"

    # ------------------------------------------------------------------
    # 单据编号生成
    # ------------------------------------------------------------------

    def generate_inbound_code(self):
        """
        生成入库编号：IN + 日期 + 3位序号
        如 IN20260703001
        """
        today = datetime.datetime.now().strftime("%Y%m%d")
        records = self.read_csv(self.inbound_file)
        max_seq = 0
        for r in records:
            code = r.get("入库编号", "")
            if code.startswith(f"IN{today}"):
                seq = int(code[-3:])
                if seq > max_seq:
                    max_seq = seq
        return f"IN{today}{max_seq + 1:03d}"

    def generate_outbound_code(self):
        """
        生成出库编号：OUT + 日期 + 3位序号
        如 OUT20260703001
        """
        today = datetime.datetime.now().strftime("%Y%m%d")
        records = self.read_csv(self.outbound_file)
        max_seq = 0
        for r in records:
            code = r.get("出库编号", "")
            if code.startswith(f"OUT{today}"):
                seq = int(code[-3:])
                if seq > max_seq:
                    max_seq = seq
        return f"OUT{today}{max_seq + 1:03d}"

    # ------------------------------------------------------------------
    # 每日自动备份
    # ------------------------------------------------------------------

    def _auto_backup(self):
        """每天首次运行时自动备份 data/ 目录"""
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        last_backup = self.config.get("last_backup_date", "")

        if last_backup != today:
            backup_dir = os.path.join(
                self.project_root,
                f"data_backup_{today.replace('-', '')}"
            )
            try:
                if os.path.exists(self.data_dir):
                    # 若备份目录已存在则先删除再复制
                    if os.path.exists(backup_dir):
                        shutil.rmtree(backup_dir)
                    shutil.copytree(self.data_dir, backup_dir)
                    self.config["last_backup_date"] = today
                    self.save_config()
                    print(f"[完成] 数据已自动备份至：{backup_dir}")
            except (IOError, shutil.Error) as e:
                print(f"[警告] 自动备份失败：{e}")

    # ------------------------------------------------------------------
    # 品类管理
    # ------------------------------------------------------------------

    def _migrate_categories(self):
        """旧数据迁移：为现有 CSV 添加 品类 字段"""
        # products.csv
        self._ensure_column(self.products_file, self.PRODUCTS_HEADER, "品类", self.DEFAULT_CATEGORY)
        # inbound.csv
        self._ensure_column(self.inbound_file, self.INBOUND_HEADER, "品类", self.DEFAULT_CATEGORY)
        # outbound.csv
        self._ensure_column(self.outbound_file, self.OUTBOUND_HEADER, "品类", self.DEFAULT_CATEGORY)

    def _ensure_column(self, file_path, headers, col_name, default_val):
        """确保 CSV 文件包含指定列，若无则添加"""
        if not os.path.exists(file_path):
            return
        try:
            with open(file_path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                if not reader.fieldnames:
                    return
                if col_name in reader.fieldnames:
                    return  # 已有该列
                rows = list(reader)
                # 表头缺少该列，重新写
                new_headers = headers
                with open(file_path, "w", newline="", encoding="utf-8-sig") as f:
                    writer = csv.DictWriter(f, fieldnames=new_headers)
                    writer.writeheader()
                    for row in rows:
                        row[col_name] = default_val
                        # 补全所有缺失列
                        for h in new_headers:
                            if h not in row:
                                row[h] = ""
                        writer.writerow(row)
        except Exception as e:
            print(f"[警告] 迁移品类字段失败 {file_path}：{e}")

    def get_categories(self):
        """获取所有品类列表"""
        return self.read_csv(self.categories_file)

    def add_category(self, name):
        """新增品类"""
        name = name.strip()
        if not name:
            return (False, "品类名称不能为空")
        cats = self.get_categories()
        for c in cats:
            if c["品类名称"] == name:
                return (False, f"品类「{name}」已存在")
        codes = [int(c["品类编号"][1:]) for c in cats if c["品类编号"].startswith("C") and c["品类编号"][1:].isdigit()]
        new_code = f"C{(max(codes) + 1) if codes else 1:03d}"
        self.append_csv(self.categories_file, self.CATEGORIES_HEADER, {
            "品类编号": new_code, "品类名称": name
        })
        return (True, f"品类「{name}」已新增")

    def update_category(self, old_name, new_name):
        """修改品类名称"""
        new_name = new_name.strip()
        if not new_name:
            return (False, "品类名称不能为空")
        cats = self.get_categories()
        found = False
        for c in cats:
            if c["品类名称"] == new_name and c["品类名称"] != old_name:
                return (False, f"品类「{new_name}」已存在")
            if c["品类名称"] == old_name:
                c["品类名称"] = new_name
                found = True
        if not found:
            return (False, f"未找到品类「{old_name}」")
        self.write_csv(self.categories_file, self.CATEGORIES_HEADER, cats)
        return (True, f"品类已重命名为「{new_name}」")

    def category_has_data(self, name):
        """检查品类下是否有商品或出入库记录"""
        for f, col in [(self.products_file, "品类"),
                        (self.inbound_file, "品类"),
                        (self.outbound_file, "品类")]:
            data = self.read_csv(f)
            for d in data:
                if d.get(col, "") == name:
                    return True
        return False

    def delete_category(self, name):
        """删除品类及其所有关联数据（商品、出入库记录、图片）"""
        cats = self.get_categories()
        new_cats = [c for c in cats if c["品类名称"] != name]
        if len(new_cats) == len(cats):
            return (False, f"未找到品类「{name}」")

        # 删除该品类下的所有商品（含图片）
        products = self.read_csv(self.products_file)
        kept_products = []
        deleted_images = 0
        for p in products:
            if p.get("品类", "") == name:
                # 删除关联图片
                img_file = p.get("图片文件", "")
                if img_file:
                    img_path = os.path.join(self.images_dir, img_file)
                    if os.path.exists(img_path):
                        try:
                            os.remove(img_path)
                            deleted_images += 1
                        except OSError:
                            pass
            else:
                kept_products.append(p)
        self.write_csv(self.products_file, self.PRODUCTS_HEADER, kept_products)

        # 删除该品类下的入库记录
        inbound = self.read_csv(self.inbound_file)
        inbound = [r for r in inbound if r.get("品类", "") != name]
        self.write_csv(self.inbound_file, self.INBOUND_HEADER, inbound)

        # 删除该品类下的出库记录
        outbound = self.read_csv(self.outbound_file)
        outbound = [r for r in outbound if r.get("品类", "") != name]
        self.write_csv(self.outbound_file, self.OUTBOUND_HEADER, outbound)

        # 删除品类本身
        self.write_csv(self.categories_file, self.CATEGORIES_HEADER, new_cats)

        # 记日志
        logs = self.read_json(self.log_file)
        logs.append({
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作类型": "删除品类",
            "操作员": self.config.get("operator", "管理员"),
            "品类": "",
            "详情": f"删除品类「{name}」及其所有关联数据",
        })
        self.write_json(self.log_file, logs)

        return (True, f"品类「{name}」及关联数据已全部删除")

    def filter_by_category(self, data, category=None):
        """按品类过滤数据列表，空品类返回全部"""
        if not category:
            return data
        return [d for d in data if d.get("品类", "") == category]
