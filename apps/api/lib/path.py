# --coding:utf-8--
"""
项目路径约定（SSOT）。

布局写死在本模块，供日志、报告、配置扫描等基建模块使用。
"""
import os

# lib 基建目录
LIB_DIR = os.path.dirname(os.path.abspath(__file__))

# 项目根目录
BASE_DIR = os.path.dirname(LIB_DIR)

# 仓库根目录（apps/api 的上两级）
REPO_ROOT = os.path.dirname(os.path.dirname(BASE_DIR))

# 运行产物统一收口目录（gitignore）：<repo>/.artifacts/api
ARTIFACTS_DIR = os.path.join(REPO_ROOT, ".artifacts", "api")

# lib 配置目录
LIB_CONFIG_DIR = os.path.join(LIB_DIR, "config")

# 业务线目录（业务测试资产根）
BIZ_DIR = os.path.join(BASE_DIR, "tests", "biz")

# 共享配置目录（与 biz 同级，非业务线）
SHARED_CONF_DIR = os.path.join(BASE_DIR, "tests", "shared", "conf")

# 命名测试计划目录（python -m runner --plan <name> 读 plans/<name>.yaml）
PLANS_DIR = os.path.join(BASE_DIR, "plans")

# 日志文件路径（并行运行时按 AUTO_TEST_WORKER_ID 分文件，如 log-gw0.log）
_WORKER_ID = (os.environ.get("AUTO_TEST_WORKER_ID") or "").strip()
_LOG_SUFFIX = f"-{_WORKER_ID}" if _WORKER_ID else ""
LOG_FILE_PATH = os.path.join(ARTIFACTS_DIR, "logs", f"log{_LOG_SUFFIX}.log")
DEBUG_LOG_FILE_PATH = os.path.join(ARTIFACTS_DIR, "logs", f"debug{_LOG_SUFFIX}.log")

# 测试报告目录（Allure）
ALLURE_RESULTS_DIR = os.path.join(ARTIFACTS_DIR, "report", "allure", "allure-results")
ALLURE_HTML_DIR = os.path.join(ARTIFACTS_DIR, "report", "allure", "allure-report")
ALLURE_PARALLEL_RESULTS_DIR = os.path.join(
    ARTIFACTS_DIR, "report", "allure", "parallel-results"
)
ALLURE_AGENT_OUTPUT_DIR = os.path.join(ARTIFACTS_DIR, "report", "allure", "agent-output")

# 跑次仓（SQLite + sidecar）：运行产物，统一收口 .artifacts/api/warehouse
WAREHOUSE_DATA_DIR = os.path.join(ARTIFACTS_DIR, "warehouse")
WAREHOUSE_DB_PATH = os.path.join(WAREHOUSE_DATA_DIR, "platform.db")
WAREHOUSE_SIDECAR_DIR = os.path.join(WAREHOUSE_DATA_DIR, "sidecars")
ALLURE_RUNS_DIR = os.path.join(ARTIFACTS_DIR, "report", "allure", "runs")
ALLURERC_PATH = os.path.join(BASE_DIR, "allurerc.json")


def get_run_dir(run_id: str) -> str:
    """获取指定跑次的产物根目录。"""
    return os.path.join(ALLURE_RUNS_DIR, str(run_id))


def get_run_allure_dirs(run_id: str) -> dict[str, str]:
    """
    获取指定跑次的 Allure 相关目录。

    Returns:
        dict: results / report / junit / log 路径
    """
    run_dir = get_run_dir(run_id)
    return {
        "run_dir": run_dir,
        "results": os.path.join(run_dir, "allure-results"),
        "report": os.path.join(run_dir, "allure-report"),
        "junit": os.path.join(run_dir, "junit.xml"),
        "log": os.path.join(run_dir, "pytest.log"),
    }


def get_biz_sub_dir(biz_key: str) -> str:
    """
    获取 biz 目录下指定业务线的路径。

    Args:
        biz_key: 业务线标识

    Returns:
        str: 业务线子目录路径
    """
    return os.path.join(BIZ_DIR, biz_key.lower())


def get_biz_conf_dir(biz_key: str) -> str:
    """
    获取指定业务线在 biz 下的 conf 目录路径。

    Args:
        biz_key: 业务线标识

    Returns:
        str: 业务线配置目录路径
    """
    return os.path.join(get_biz_sub_dir(biz_key), "conf")


if __name__ == "__main__":
    print("=== lib platform paths ===")
    print(f"LIB_DIR: {LIB_DIR}")
    print(f"BASE_DIR: {BASE_DIR}")
    print(f"LIB_CONFIG_DIR: {LIB_CONFIG_DIR}")
    print()

    print("=== project layout paths ===")
    print(f"BIZ_DIR: {BIZ_DIR}")
    print(f"SHARED_CONF_DIR: {SHARED_CONF_DIR}")
    print(f"LOG_FILE_PATH: {LOG_FILE_PATH}")
    print(f"DEBUG_LOG_FILE_PATH: {DEBUG_LOG_FILE_PATH}")
    print(f"ALLURE_RESULTS_DIR: {ALLURE_RESULTS_DIR}")
    print(f"ALLURE_HTML_DIR: {ALLURE_HTML_DIR}")
    print()

    print("=== sample biz paths ===")
    print(f"demo biz dir: {get_biz_sub_dir('demo')}")
    print(f"demo conf dir: {get_biz_conf_dir('demo')}")
    print()
    print("[OK] lib.path loaded successfully")
