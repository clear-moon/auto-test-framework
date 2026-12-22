from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class GenerateResult:
    """API 代码生成结果汇总。"""

    success: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """判断是否全部项目生成成功。"""
        total = len(self.success) + len(self.failed)
        return total > 0 and len(self.failed) == 0

    @property
    def total_count(self) -> int:
        """参与生成的项目总数。"""
        return len(self.success) + len(self.failed)
