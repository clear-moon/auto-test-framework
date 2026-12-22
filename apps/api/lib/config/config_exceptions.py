class ConfigError(Exception):
    """配置错误基类"""
    pass

class ConfigNotFoundError(ConfigError):
    """配置项未找到错误"""
    pass

class ConfigFileError(ConfigError):
    """配置文件错误"""
    pass
