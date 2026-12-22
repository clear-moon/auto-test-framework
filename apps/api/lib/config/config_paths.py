import os
from pathlib import Path
from typing import Dict, List, Tuple

from lib.config.config_exceptions import ConfigFileError
from lib.log import logger as log
from lib.path import BIZ_DIR, SHARED_CONF_DIR, get_biz_conf_dir


class ConfigPathManager:
    """配置文件路径管理器"""

    _EXCLUDED_DIR_NAMES = {"__pycache__"}

    @staticmethod
    def _iter_biz_dirs() -> List[Path]:
        """
        获取 biz/ 下所有符合扫描条件的一级子目录。

        Returns:
            List[Path]: 业务线目录路径列表
        """
        biz_root = Path(BIZ_DIR)
        if not biz_root.is_dir():
            raise ConfigFileError(f"业务线目录不存在: {biz_root}")

        biz_dirs: List[Path] = []
        for child in biz_root.iterdir():
            if not child.is_dir():
                continue

            name = child.name
            if (
                name in ConfigPathManager._EXCLUDED_DIR_NAMES
                or name.startswith(".")
                or name.startswith("__")
            ):
                continue

            biz_dirs.append(child)

        return biz_dirs

    @staticmethod
    def _get_biz_names() -> List[str]:
        """
        自动发现所有业务线名称（不含 shared）。

        Returns:
            List[str]: 业务线名称列表
        """
        biz_dirs = ConfigPathManager._iter_biz_dirs()
        regular_names: List[str] = []

        for biz_dir in biz_dirs:
            biz_name = biz_dir.name
            conf_dir = biz_dir / "conf"
            if not conf_dir.is_dir():
                # Maker 仅生成 generated/ 的休眠业务线（如 demo_cms）跳过，不参与配置加载
                log.debug(f"跳过无 conf/ 的目录（非运行时业务线）: {biz_dir}")
                continue

            regular_names.append(biz_name)

        biz_names = sorted(regular_names)
        if biz_names:
            log.debug(f"✅ 自动发现到业务线列表: {biz_names}")
        else:
            log.error(f"❌ 未能在业务线目录中发现任何可用业务线，请检查: {BIZ_DIR}")

        return biz_names

    @staticmethod
    def get_biz_config_paths() -> Dict[str, Tuple[List[str], List[str]]]:
        """
        获取所有业务线的配置文件路径。

        shared 配置显式读取 SHARED_CONF_DIR，不参与 biz 目录扫描。

        Returns:
            Dict[str, Tuple[List[str], List[str]]]:
            key: 业务线名称（含 shared）
            value: (全局配置文件列表, 环境配置文件列表)
        """
        base_template_filenames = {
            "global": ["global_settings.yaml"],
            "env": ["env_settings.yaml"],
        }

        modules: Dict[str, Tuple[List[str], List[str]]] = {}

        # shared：显式路径，与 biz 同级
        shared_conf_dir = Path(SHARED_CONF_DIR)
        if not shared_conf_dir.is_dir():
            raise ConfigFileError(f"共享配置目录不存在: {shared_conf_dir}")
        modules["shared"] = (
            [os.path.join(SHARED_CONF_DIR, filename) for filename in base_template_filenames["global"]],
            [os.path.join(SHARED_CONF_DIR, filename) for filename in base_template_filenames["env"]],
        )

        # 自动发现所有业务线名称
        biz_names = ConfigPathManager._get_biz_names()

        for biz_name in biz_names:
            biz_conf_dir = get_biz_conf_dir(biz_name)

            modules[biz_name] = (
                [os.path.join(biz_conf_dir, filename) for filename in base_template_filenames["global"]],
                [os.path.join(biz_conf_dir, filename) for filename in base_template_filenames["env"]],
            )

        return modules


if __name__ == "__main__":
    # 测试代码
    config_manager = ConfigPathManager()

    log.info("=== 测试业务线名称获取 ===")
    log.info(f"自动发现结果: {config_manager._get_biz_names()}")
    print()

    paths = config_manager.get_biz_config_paths()

    log.info("=== 业务线配置文件路径 ===")
    for biz_name, (global_files, env_files) in paths.items():
        log.info(f"\n业务线: {biz_name}")
        log.info("  全局配置文件:")
        for file in global_files:
            log.info(f"    {file}")
        log.info("  环境配置文件:")
        for file in env_files:
            log.info(f"    {file}")
