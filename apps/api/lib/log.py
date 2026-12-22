# --coding:utf-8--
import logging
import os
import sys

from loguru import logger as uru_logger

from lib.path import DEBUG_LOG_FILE_PATH, LOG_FILE_PATH

# Windows 控制台默认编码常为 GBK：把标准流切到 UTF-8，避免中文/符号日志触发表情编码错误
for _stream in (sys.stdout, sys.stderr):
    try:
        if "utf8" not in (getattr(_stream, "encoding", "") or "").lower().replace("-", ""):
            _stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - 非标准流（如已重定向对象）忽略
        pass

log_path = LOG_FILE_PATH
debug_log_path = DEBUG_LOG_FILE_PATH
flag = 0
handler_id = 1
file_log_handler_flag = 0
file_handler_id = 1
debug_file_log_handler_flag = 0
debug_file_handler_id = 1
allure_log_handler_flag = 0
allure_handler_id = 1

DEFAULT_LEVEL = "debug"


class AllureHandler(logging.Handler):
    def emit(self, record):
        logging.getLogger(record.name).handle(record)


class AutoTestLogger:
    logger = uru_logger

    # log level: TRACE < DEBUG < INFO < SUCCESS < WARNING < ERROR < CRITICAL
    def __init__(
        self,
        level: str = DEFAULT_LEVEL,
        log_file_path=log_path,
        debug_file_path=debug_log_path,
    ):
        global debug_log_path
        debug_log_path = debug_file_path
        self.stdout_handler(level="INFO")
        self.file_handler(level=level, log_file_path=log_file_path)
        self.debug_file_handler(level=level, debug_file_path=debug_file_path)
        # 多线程不开启allure日志，日志会被打乱
        self.allure_handler(level=level)

    @staticmethod
    def _ensure_log_dir(file_path: str) -> None:
        """确保日志目录存在"""
        log_dir = os.path.dirname(file_path)
        if log_dir:
            os.makedirs(log_dir, exist_ok=True)

    def stdout_handler(self, level):
        """配置控制台输出日志"""
        global flag
        # 添加控制台输出的格式,sys.stdout为输出到屏幕;
        if flag != 0:
            return
        # 清空所有设置
        self.logger.remove()
        h_id = self.logger.add(
            sys.stdout,
            level=level.upper(),
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> "  # 颜色>时间
            "<level>[{level}]</level> "  # 等级
            # "<m>[{process.name}]</m>-"  # 进程名
            # "<m>[{thread.name}]</m>-"  # 线程名
            "<cyan>[{module}</cyan>.<cyan>{function}</cyan>"  # 模块名.方法名
            ":<cyan>{line}]</cyan>:"  # 行号
            "<level>{message}</level>",  # 日志内容
        )
        flag += 1
        global handler_id
        handler_id = h_id

    def file_handler(self, level, log_file_path):
        """配置日志文件"""
        global file_log_handler_flag
        # 控制只添加一个file_handler
        if file_log_handler_flag == 0:
            self._ensure_log_dir(log_file_path)
            h_id = self.logger.add(
                log_file_path,
                level=level.upper(),
                format="{time:YYYY-MM-DD HH:mm:ss} "
                # "[{process.name}]-"
                # "[{thread.name}]-"
                "[{level}] [{module}.{function}:{line}]:{message}",
                rotation="10 MB",
                encoding="utf-8",
            )
            file_log_handler_flag += 1
            global file_handler_id
            file_handler_id = h_id

    def debug_file_handler(self, level, debug_file_path):
        """配置调试日志文件"""
        global debug_file_log_handler_flag
        if debug_file_log_handler_flag == 0:
            self._ensure_log_dir(debug_file_path)
            h_id = self.logger.add(
                debug_file_path,
                level=level.upper(),
                format="{time:YYYY-MM-DD HH:mm:ss} [{level}] [{module}.{function}:{line}]:{message}",
                rotation="10 MB",
                encoding="utf-8",
            )
            debug_file_log_handler_flag += 1
            global debug_file_handler_id
            debug_file_handler_id = h_id

    def allure_handler(self, level, is_processes=False):
        """日志输出到allure报告中"""
        global allure_log_handler_flag
        if allure_log_handler_flag == 0:
            _format = "[{module}.{function}:{line}]-[{level}]:{message}"
            if is_processes:
                _format = "[{process.name}]-[{module}.{function}:{line}]-[{level}]:{message}"

            h_id = self.logger.add(AllureHandler(), level=level.upper(), format=_format)
            allure_log_handler_flag += 1
            global allure_handler_id
            allure_handler_id = h_id

    @classmethod
    def change_level(cls, level):
        """更改stdout_handler级别"""
        global handler_id
        # 清除stdout_handler终端配置
        logger.remove(handler_id=handler_id)
        # 重新载入配置
        h_id = cls.logger.add(
            sys.stdout,
            level=level.upper(),
            format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> "  # 颜色>时间
            "<m>[{process.name}]</m>-"  # 进程名
            "<m>[{thread.name}]</m>-"  # 进程名
            "<cyan>[{module}</cyan>.<cyan>{function}</cyan>"  # 模块名.方法名
            ":<cyan>{line}]</cyan>-"  # 行号
            "<level>[{level}]</level>: "  # 等级
            "<level>{message}</level>",  # 日志内容
        )
        handler_id = h_id

    @classmethod
    def change_file_level(cls, level):
        """更改file_handler级别"""
        global file_handler_id
        # 清除file_handler配置
        logger.remove(handler_id=file_handler_id)
        # 重新载入配置
        h_id = cls.logger.add(
            log_path,
            level=level.upper(),
            format="{time:YYYY-MM-DD HH:mm:ss} [{level}] [{module}.{function}:{line}]:{message}",
            rotation="10 MB",
            encoding="utf-8",
        )
        file_handler_id = h_id

    @classmethod
    def change_debug_file_level(cls, level):
        """更改调试日志级别"""
        global debug_file_handler_id
        logger.remove(handler_id=debug_file_handler_id)
        cls._ensure_log_dir(debug_log_path)
        h_id = cls.logger.add(
            debug_log_path,
            level=level.upper(),
            format="{time:YYYY-MM-DD HH:mm:ss} [{level}] [{module}.{function}:{line}]:{message}",
            rotation="10 MB",
            encoding="utf-8",
        )
        debug_file_handler_id = h_id

    @classmethod
    def clear_debug_log(cls, debug_file_path=debug_log_path):
        """清空调试日志文件内容"""
        cls._ensure_log_dir(debug_file_path)
        with open(debug_file_path, "w", encoding="utf-8"):
            pass

    @classmethod
    def change_allure_level(cls, level, is_processes=False):
        """更改allure_handler级别"""
        global allure_handler_id
        # 清除allure_handler配置
        logger.remove(handler_id=allure_handler_id)

        _format = "[{module}.{function}:{line}]-[{level}]:{message}"
        if is_processes:
            _format = "[{process.name}]-[{module}.{function}:{line}]-[{level}]:{message}"

        # 重新载入配置
        h_id = cls.logger.add(AllureHandler(), level=level.upper(), format=_format)
        allure_handler_id = h_id

    @classmethod
    def get_level(cls, sink="<stdout>") -> int:
        """
        sink:
            控制台：<stdout>
            日志文件: 日志文件路径
        level:
            5: trace
            10: debug
            20: info
            25: success
            30: warning
            40: error
            50: critical
        """
        logger_handlers: dict = cls.logger.__dict__["_core"].__dict__["handlers"]
        for _, h_info in logger_handlers.items():
            if h_info._name == sink:
                return h_info._levelno


_default_logger = AutoTestLogger()
logger = _default_logger.logger
