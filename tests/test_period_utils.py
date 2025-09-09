import sys, pathlib
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # noqa
    sys.path.insert(0, str(ROOT))

from src.period_utils import interpret_period, needs_insights  # type: ignore

@pytest.mark.parametrize(
    "query,expected",
    [
        ("今天的流量", "today"),
        ("昨日峰值情况", "yesterday"),
        ("前天的CDN", "day_before_yesterday"),
        ("获取近三天数据", "last3days"),
        ("近七天峰值分析", "last7days"),
        ("随机一句话不含关键词", "today"),
    ],
)
def test_interpret_period(query, expected):
    assert interpret_period(query) == expected

def test_needs_insights():
    assert needs_insights("请给出优化建议") is True
    assert needs_insights("普通查询") is False
