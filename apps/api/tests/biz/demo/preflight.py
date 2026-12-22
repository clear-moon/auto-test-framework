"""Demo 业务线预检声明。

Demo 依赖进程内 mock server：模块导入时确保 mock server 已启动（幂等；若端口已有健康
实例则复用），随后预检按 `http: ["api_base_url"]` 对本地 mock 做 HTTP 连通性探测。
"""

from __future__ import annotations

from tests.biz.demo.mock_server import DEFAULT_HOST, DEFAULT_PORT, ensure_mock_server

# 导入即确保本地 mock server 就绪，使预检的 HTTP 探活可以通过
_MOCK_SERVER = ensure_mock_server(DEFAULT_HOST, DEFAULT_PORT)

PREFLIGHT: dict[str, list[str]] = {
    "http": ["api_base_url"],
}
