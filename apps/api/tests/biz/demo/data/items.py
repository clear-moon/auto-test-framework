"""数据驱动用例的合成数据集。

用例文件通过 `pytest.mark.parametrize` 引用这些常量，把「数据」与「逻辑」分离。
"""

from __future__ import annotations

# 列表筛选参数化用例：每个用例给出查询参数与期望断言
LIST_FILTER_CASES = [
    {
        "case_id": "status-active",
        "status": "active",
        "expect_all_status": "active",
        "expect_min_total": 5,
    },
    {
        "case_id": "status-archived",
        "status": "archived",
        "expect_all_status": "archived",
        "expect_min_total": 2,
    },
    {
        "case_id": "status-draft",
        "status": "draft",
        "expect_all_status": "draft",
        "expect_min_total": 2,
    },
    {
        "case_id": "keyword-alpha",
        "keyword": "alpha",
        "expect_keyword": "alpha",
        "expect_min_total": 2,
    },
]

# 导出参数化用例：mode / format 与期望文件名
EXPORT_CASES = [
    {"case_id": "list-csv", "mode": "list", "format": "csv", "expect_file": "items-export.csv"},
    {"case_id": "list-xlsx", "mode": "list", "format": "xlsx", "expect_file": "items-export.xlsx"},
    {"case_id": "custom-csv", "mode": "custom", "format": "csv", "expect_file": "items-export.csv"},
    {"case_id": "custom-xlsx", "mode": "custom", "format": "xlsx", "expect_file": "items-export.xlsx"},
]

# 创建条目参数化用例
CREATE_ITEM_CASES = [
    {"case_id": "draft-general", "status": "draft", "category": "general", "name_prefix": "Demo Draft"},
    {"case_id": "active-sales", "status": "active", "category": "sales", "name_prefix": "Demo Active"},
    {"case_id": "archived-archive", "status": "archived", "category": "archive", "name_prefix": "Demo Archive"},
]
