"""runner 相位过滤：纯函数分组 + 内嵌 pytest 反选验证。"""

from __future__ import annotations

from runner.phase_plugin import (
    PHASE_PARALLEL,
    PHASE_SERIAL,
    select_by_phase,
)


def test_select_by_phase_parallel_drops_serial() -> None:
    """并行段保留未标记用例，反选 serial 用例。"""
    keep, drop = select_by_phase([False, True, False], PHASE_PARALLEL)
    assert keep == [0, 2]
    assert drop == [1]


def test_select_by_phase_serial_keeps_only_serial() -> None:
    """串行尾段只保留 serial 用例。"""
    keep, drop = select_by_phase([False, True, False], PHASE_SERIAL)
    assert keep == [1]
    assert drop == [0, 2]


def test_select_by_phase_unknown_phase_noop() -> None:
    """未设置相位时不干预，全部保留。"""
    keep, drop = select_by_phase([False, True], "")
    assert keep == [0, 1]
    assert drop == []


def test_parallel_phase_deselects_serial(pytester, monkeypatch) -> None:
    """并行段：serial 用例被反选，未标记用例正常执行。"""
    monkeypatch.setenv("AUTO_TEST_PHASE", PHASE_PARALLEL)
    pytester.makepyfile(
        test_demo="""
        import pytest

        def test_open():
            pass

        @pytest.mark.serial
        def test_locked():
            pass
        """
    )
    result = pytester.runpytest("-p", "runner.phase_plugin", "-q")
    result.assert_outcomes(passed=1, deselected=1)


def test_serial_phase_keeps_only_serial(pytester, monkeypatch) -> None:
    """串行尾段：只跑 serial 用例（含类级标记继承）。"""
    monkeypatch.setenv("AUTO_TEST_PHASE", PHASE_SERIAL)
    pytester.makepyfile(
        test_demo="""
        import pytest

        def test_open():
            pass

        @pytest.mark.serial
        class TestLocked:
            def test_a(self):
                pass
        """
    )
    result = pytester.runpytest("-p", "runner.phase_plugin", "-q")
    result.assert_outcomes(passed=1, deselected=1)


def test_no_phase_env_runs_everything(pytester, monkeypatch) -> None:
    """未设置相位（普通 pytest / --no-tail）：不干预，全部执行。"""
    monkeypatch.delenv("AUTO_TEST_PHASE", raising=False)
    pytester.makepyfile(
        test_demo="""
        import pytest

        def test_open():
            pass

        @pytest.mark.serial
        def test_locked():
            pass
        """
    )
    result = pytester.runpytest("-p", "runner.phase_plugin", "-q")
    result.assert_outcomes(passed=2)