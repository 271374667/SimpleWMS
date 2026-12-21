from pathlib import Path

from qfluentwidgets import (
    ConfigItem,
    FolderValidator,
    OptionsConfigItem,
    OptionsValidator,
    QConfig,
    RangeConfigItem,
    RangeValidator,
    qconfig,
)

from src.core.constant import (
    BACKUP_DIR,
    CONFIG_FILE,
    DATA_DIR,
    DATA_ROOT,
    RETRIEVE_DIR,
    STORAGE_DIR,
)


class Config(QConfig):
    # General
    email_account = ConfigItem("General", "邮箱", "", None)
    email_secret_key = ConfigItem("General", "密码", "", None)
    max_table_rows = RangeConfigItem(
        "General", "表格最大行数", 50, RangeValidator(20, 500)
    )
    home_retrieval_brand_count = OptionsConfigItem(
        "General",
        "首页出库品牌数",
        5,
        OptionsValidator([5, 10]),
    )
    statistics_time_basis = OptionsConfigItem(
        "General",
        "统计时间口径",
        "batch",
        OptionsValidator(["batch", "item"]),
    )

    # 日志
    log_rotation_days = RangeConfigItem(
        "General", "日志归档天数", 7, RangeValidator(1, 30)
    )
    log_retention_days = RangeConfigItem(
        "General", "日志保留天数", 30, RangeValidator(1, 90)
    )

    # 存储
    backup_path = ConfigItem("Storage", "备份路径", str(BACKUP_DIR), FolderValidator())
    backup_auto_enabled = ConfigItem("Storage", "启动时自动备份", True, None)
    backup_retention_count = RangeConfigItem(
        "Storage", "备份保留份数", 30, RangeValidator(3, 200)
    )
    storage_path = ConfigItem(
        "Storage", "入库文件保存路径", str(STORAGE_DIR), FolderValidator()
    )
    retrieval_path = ConfigItem(
        "Storage", "出库文件保存路径", str(RETRIEVE_DIR), FolderValidator()
    )
    auto_open_export_folder = ConfigItem("Storage", "导出后自动打开文件夹", False, None)

    # 声音
    sound_enabled = ConfigItem("Audio", "按键音效", True, None)
    voice_enabled = ConfigItem("Audio", "语音播报", True, None)
    sound_volume = RangeConfigItem("Audio", "音效音量", 70, RangeValidator(0, 100))
    voice_volume = RangeConfigItem("Audio", "语音音量", 100, RangeValidator(0, 100))
    audio_output_device = ConfigItem("Audio", "音频输出设备", "", None)

    @staticmethod
    def paths_overlap(first: str | Path, second: str | Path) -> bool:
        """判断两个路径是否相同或互为父子目录。

        Args:
            first: 第一个路径。
            second: 第二个路径。

        Returns:
            两个路径相同、互相包含时为 True。
        """
        first_path = Path(first).resolve()
        second_path = Path(second).resolve()
        return (
            first_path == second_path
            or first_path in second_path.parents
            or second_path in first_path.parents
        )

    @staticmethod
    def migrate_legacy_paths(target: "Config") -> bool:
        """把旧默认布局下的导出路径与备份路径迁移到新目录。

        导出路径从旧默认目录 data/output 迁移到 output/；
        备份路径从旧默认目录 DATA_ROOT/backup 迁移到 data/backup。

        Args:
            target: 待检查的配置对象。

        Returns:
            是否发生了路径迁移。
        """
        legacy_output_dir = DATA_DIR / "output"
        migrated = False
        for item, subdir, default_dir in (
            (target.storage_path, "storage", STORAGE_DIR),
            (target.retrieval_path, "retrieval", RETRIEVE_DIR),
        ):
            current_path = Path(str(target.get(item))).resolve()
            if current_path == (legacy_output_dir / subdir).resolve():
                target.set(item, str(default_dir))
                migrated = True
        legacy_backup_dir = DATA_ROOT / "backup"
        backup_path = Path(str(target.get(target.backup_path))).resolve()
        if backup_path == legacy_backup_dir.resolve():
            target.set(target.backup_path, str(BACKUP_DIR))
            migrated = True
        if migrated:
            target.save()
        return migrated

    @staticmethod
    def ensure_export_paths_isolated(target: "Config") -> bool:
        """确保导出目录与备份目录互不重叠，冲突时回退到默认导出目录。

        Args:
            target: 待检查的配置对象。

        Returns:
            是否发生了路径修正。
        """
        backup_path = str(target.get(target.backup_path))
        repaired = False
        for item, default_dir in (
            (target.storage_path, STORAGE_DIR),
            (target.retrieval_path, RETRIEVE_DIR),
        ):
            current_path = str(target.get(item))
            if Config.paths_overlap(current_path, backup_path):
                target.set(item, str(default_dir))
                repaired = True
        if repaired:
            target.save()
        return repaired


cfg = Config()
cfg.file = CONFIG_FILE
if not CONFIG_FILE.exists():
    cfg.save()
qconfig.load(CONFIG_FILE, cfg)
Config.migrate_legacy_paths(cfg)
Config.ensure_export_paths_isolated(cfg)
