"""阶梯加压曲线：让并发按档位上台阶，用于定位「TPS 不再上涨」的拐点。

用法：与主脚本一起加载
    uv run locust -f locustfile.py,stairs.py --host http://127.0.0.1:8000 --headless --csv ../../.artifacts/perf/stairs

档位设计：每档 60 秒，并发 10 → 30 → 60 → 100 → 150 → 200 → 300。
靶机默认容量约 100 TPS，正常情况下 100 并发附近开始出现排队，200 之后大面积 503。
"""

from __future__ import annotations

from locust import LoadTestShape


class StairsShape(LoadTestShape):
    """按档位线性增长的加压曲线。

    继承 Locust 的 LoadTestShape，Locust 每秒调用一次 tick() 取当前档位。
    """

    # 每档持续秒数
    step_duration = 60
    # 各档并发用户数；到最后一档结束后返回 None 即自动停止
    stages = [10, 30, 60, 100, 150, 200, 300]
    # 每档的加压速率（每秒新增用户数），取大一点让台阶更陡、便于读数
    spawn_rate = 20

    def tick(self):
        """返回当前档位的 (用户数, 加压速率)，全部档位走完返回 None 结束测试。"""
        run_time = self.get_run_time()
        index = int(run_time // self.step_duration)

        if index >= len(self.stages):
            return None

        users = self.stages[index]
        # 最后一档保持住，避免刚加完就结束
        return users, self.spawn_rate
