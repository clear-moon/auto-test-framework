"""Locust 压测脚本：演示「登录态 + 业务权重 + 业务断言 + 思考时间」四件套。

运行方式（在 apps/perf 目录下）
-------------------------------
1. 先起靶机：  uv run uvicorn server.app:app --port 8000
2. Web UI 模式：uv run locust -f locustfile.py --host http://127.0.0.1:8000
   然后浏览器打开 http://localhost:8089，填并发数与加压速率。
3. 无头模式（适合出报告，推荐）：
   uv run locust -f locustfile.py --host http://127.0.0.1:8000 \
       -u 100 -r 10 -t 3m --headless --html ../../.artifacts/perf/report.html \
       --csv ../../.artifacts/perf/result

关键点说明
----------
- wait_time：模拟用户思考时间。不写它，压出来的 TPS 会虚高且无参考价值。
- catch_response=True：HTTP 200 但业务 code != 0 时手动标失败，
  这是「接口能通」和「业务正确」的分界，也是自动化转性能测试最容易漏的一步。
- @task(weight)：按权重模拟真实业务比例，而不是把所有接口压成 1:1。
"""

from __future__ import annotations

import random

from locust import HttpUser, between, task


class DemoUser(HttpUser):
    """模拟一位登录后的演示用户。"""

    # 思考时间 1~3 秒：不设会让并发数与 TPS 的关系失真
    wait_time = between(1, 3)

    def on_start(self) -> None:
        """每个虚拟用户启动时先登录，拿到 token 放进会话头。

        登录失败时直接抛异常，该用户不再发业务请求，
        避免把「401 大量失败」误判成业务接口性能问题。
        """
        self.keyword_pool = ["alpha", "beta", "gamma", "delta", "zeta"]
        resp = self.client.post(
            "/api/login",
            json={"username": f"perf_user_{random.randint(1, 9999)}", "password": "demopassword"},
            name="/api/login",
        )
        payload = resp.json()
        if resp.status_code != 200 or payload.get("code") != 0:
            raise RuntimeError(f"登录失败，后续业务请求无意义: {resp.status_code} {payload}")
        self.client.headers.update({"Authorization": f"Bearer {payload['data']['token']}"})

    @task(6)
    def search(self) -> None:
        """列表检索：主链路，权重最高，模拟用户 60% 的操作。"""
        keyword = random.choice(self.keyword_pool)
        with self.client.get(
            "/api/search",
            params={"keyword": keyword, "page": random.randint(1, 3), "size": 10},
            name="/api/search",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}")
                return
            body = resp.json()
            if body.get("code") != 0:
                resp.failure(f"业务码异常: {body.get('code')} {body.get('msg')}")

    @task(3)
    def detail(self) -> None:
        """详情查询：轻量高频，模拟用户点开某条记录。"""
        with self.client.get(
            f"/api/detail/{random.randint(1, 200)}",
            name="/api/detail/{id}",
            catch_response=True,
        ) as resp:
            body = resp.json() if resp.status_code == 200 else {}
            # 记录不存在属业务正常分支，不计失败；其余异常才计失败
            if resp.status_code != 200 or body.get("code") not in (0, 1002):
                resp.failure(f"异常响应: {resp.status_code} {body}")

    @task(1)
    def export(self) -> None:
        """导出：重接口，权重低但耗时高，是压出瓶颈的关键请求。"""
        with self.client.get(
            "/api/export",
            name="/api/export",
            catch_response=True,
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"HTTP {resp.status_code}")
                return
            if resp.json().get("code") != 0:
                resp.failure("导出业务失败")
