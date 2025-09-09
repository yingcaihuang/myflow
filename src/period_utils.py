import re
from typing import Optional

PERIOD_SYNONYMS = {
    "today": ["今天", "今日", "当日", "今天的", "今日的"],
    "yesterday": ["昨天", "昨日", "昨天的", "昨日的"],
    "day_before_yesterday": ["前天", "前日", "前天的", "前日的"],
    "last3days": ["近三天", "近3天", "最近三天", "最近3天", "过去三天", "三天内", "近三日", "最近三日"],
    "last7days": ["近七天", "近7天", "最近七天", "最近7天", "近一周", "最近一周", "过去七天", "七天内", "一周内"],
}

KEYWORD_PATTERN = re.compile(
    "|".join(sorted({kw for lst in PERIOD_SYNONYMS.values() for kw in lst}, key=len, reverse=True))
)


def interpret_period(query: str) -> str:
    """Infer period token from a Chinese natural language query.
    Default: today
    """
    if not query:
        return "today"
    for token, words in PERIOD_SYNONYMS.items():
        for w in words:
            if w in query:
                return token
    return "today"


def needs_insights(query: str) -> bool:
    if not query:
        return False
    markers = ["分析", "峰值", "分布", "建议", "优化", "占比", "趋势", "瓶颈"]
    return any(m in query for m in markers)
