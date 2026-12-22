from pathlib import Path
from typing import Any, Dict, List

from lib.config.config_exceptions import (
    ConfigError,
    ConfigFileError,
    ConfigNotFoundError,
)
from lib.config.config_paths import ConfigPathManager
from lib.config.config_utils import deep_get, get_env_section, load_yaml
from lib.log import logger as log


class ConfigSet:
    """配置设置类，提供对全局和环境变量的统一访问接口。单例模式: 确保每个模块只创建一个实例。"""

    _instances: Dict[str, "ConfigSet"] = {}

    def __new__(
        cls,
        name: str,
        global_settings_files: List[str],
        env_settings_files: List[str],
        env_name: str,
    ) -> "ConfigSet":
        normalized_name = name.lower()
        if normalized_name not in cls._instances:
            instance = super().__new__(cls)
            instance.__init__(name, global_settings_files, env_settings_files, env_name)
            cls._instances[normalized_name] = instance
        return cls._instances[normalized_name]

    def __init__(
        self,
        name: str,
        global_settings_files: List[str],
        env_settings_files: List[str],
        env_name: str,
    ):
        if not hasattr(self, "initialized"):
            self.name = name
            self._global_files = global_settings_files
            self._env_files = env_settings_files
            self._global_config: dict = {}
            self._env_config: dict = {}
            self._load_configs(env_name)
            self.initialized = True

    def _check_files_exist(self, files: List[str]) -> None:
        """检查配置文件是否存在"""
        for file in files:
            if not Path(file).exists():
                raise ConfigFileError(f"配置文件不存在: {file}")

    def _load_configs(self, env_name: str) -> None:
        """加载配置"""
        try:
            self._check_files_exist(self._global_files)
            self._check_files_exist(self._env_files)

            self._global_config = load_yaml(self._global_files[0])

            env_data = load_yaml(self._env_files[0])
            try:
                self._env_config = get_env_section(env_data, env_name)
            except KeyError as exc:
                raise ConfigError(f"项目 '{self.name}' 加载环境配置失败: {exc}") from exc
            except ValueError as exc:
                raise ConfigError(f"项目 '{self.name}' 环境配置格式错误: {exc}") from exc

        except ConfigFileError as e:
            log.error(f"项目 '{self.name}' 配置文件错误: {str(e)}")
            raise
        except ConfigError:
            raise
        except Exception as e:
            log.error(f"项目 '{self.name}' 加载配置失败: {str(e)}")
            raise ConfigError(f"项目 '{self.name}' 加载配置失败: {str(e)}") from e

    def get_global(self, key: str, default: Any = None) -> Any:
        """获取全局配置中的变量"""
        try:
            value = deep_get(self._global_config, key, default)

            if value is None and default is None:
                log.warning(f"全局配置项不存在: {key}")
                raise ConfigNotFoundError(f"全局配置项不存在: {key}")

            return value
        except ConfigNotFoundError:
            raise
        except Exception as e:
            log.error(f"获取全局配置失败: {key}, 错误: {str(e)}")
            raise ConfigError(f"获取全局配置失败: {key}") from e

    def get_env(self, key: str, default: Any = None) -> Any:
        """获取环境配置中的变量"""
        try:
            value = deep_get(self._env_config, key, default)

            if value is None and default is None:
                log.warning(f"环境配置项不存在: {key}")
                raise ConfigNotFoundError(f"环境配置项不存在: {key}")

            return value
        except ConfigNotFoundError:
            raise
        except Exception as e:
            log.error(f"获取环境配置失败: {key}, 错误: {str(e)}")
            raise ConfigError(f"获取环境配置失败: {key}") from e

    @classmethod
    def create(
        cls,
        name: str,
        global_settings_files: List[str],
        env_settings_files: List[str],
        env_name: str,
    ) -> "ConfigSet":
        """创建并获取ConfigSet实例"""
        return cls(name, global_settings_files, env_settings_files, env_name)

    @classmethod
    def get_instance(cls, name: str) -> "ConfigSet":
        """显式获取 ConfigSet 实例的方法"""
        normalized_name = name.lower()
        if normalized_name not in cls._instances:
            raise ConfigNotFoundError(f"名为 '{name}' 的项目配置实例不存在。请确保它已通过 ConfigPathManager 正确注册并加载。")
        return cls._instances[normalized_name]


class ConfigManager:
    """配置管理类，用于管理多个配置实例。"""

    _instance = None
    _initialized = False

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._current_env = None
        return cls._instance

    def initialize(self, env: str) -> None:
        """显式初始化配置管理器

        Args:
            env: 当前运行环境名，如 dev/test/beta/prod
        """
        if not env:
            raise ConfigError("initialize() 缺少 env 参数，请通过 cm.initialize(env=...) 显式传入环境名。")

        if self._initialized:
            log.warning("ConfigManager已经初始化过了，跳过重复初始化")
            return

        try:
            self._current_env = env
            modules = ConfigPathManager.get_biz_config_paths()

            for name, (global_files, env_files) in modules.items():
                ConfigSet.create(name, global_files, env_files, env_name=env)

            self._initialized = True
        except Exception as e:
            self._current_env = None
            log.error(f"配置初始化失败: {e}")
            raise ConfigError(f"配置初始化失败: {e}") from e

    def _check_initialized(self):
        """检查是否已初始化，如果未初始化则抛出错误"""
        if not self._initialized:
            raise ConfigError(
                "ConfigManager未初始化！请在程序入口调用 cm.initialize(env=...) 进行初始化。\n"
                "- 对于pytest测试：应在 conftest.py 的 pytest_configure 中初始化\n"
                "- 对于独立脚本：应在 if __name__ == '__main__' 中初始化"
            )

    def __getattr__(self, name: str) -> ConfigSet:
        """
        动态获取项目配置集。
        例如 cm.demo 将调用此方法，name 为 "demo"。
        """
        self._check_initialized()
        try:
            return ConfigSet.get_instance(name)
        except ConfigNotFoundError:
            raise AttributeError(f"'{self.__class__.__name__}' 对象没有属性 '{name}', 或者项目 '{name}' 的配置未加载。可用的项目配置: {list(ConfigSet._instances.keys())}")

    def get_biz(self, name: str) -> ConfigSet:
        """提供一个显式的方法来获取业务线配置，更利于静态分析和类型提示"""
        self._check_initialized()
        return ConfigSet.get_instance(name)

    def list_available_bizs(self) -> List[str]:
        """列出所有已加载的业务线配置名称"""
        self._check_initialized()
        return list(ConfigSet._instances.keys())

    def get_current_env(self) -> str:
        """获取当前运行环境

        Returns:
            str: 当前环境名称

        Raises:
            ConfigError: 当 ConfigManager 未初始化或未设置环境时
        """
        self._check_initialized()
        if not self._current_env:
            raise ConfigError(
                "当前环境未设置！请通过 cm.initialize(env=...) 显式传入环境名。"
            )
        return self._current_env


# 创建全局配置上下文实例
cm = ConfigManager()

if __name__ == "__main__":
    try:
        cm.initialize(env="test")
        print(f"可用的业务线配置: {cm.list_available_bizs()}")

        demo_config = cm.get_biz("demo")
        print(f"demo api_base_url: {demo_config.get_env('api_base_url')}")

    except AttributeError as e:
        print(f"AttributeError: {e}")
    except Exception as e:
        print(f"Other error: {e}")
