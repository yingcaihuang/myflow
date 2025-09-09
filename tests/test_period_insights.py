import sys, pathlib, math
import datetime as dt

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # noqa
    sys.path.insert(0, str(ROOT))

from src.traffic_insights import analyze_traffic  # type: ignore


def _build_points(days: int = 7):
    # Build synthetic hourly points for days with a clear peak pattern
    tz = dt.timezone.utc
    points = []
    base = dt.datetime(2025, 1, 1, 0, 0, tzinfo=tz)
    for h in range(days * 24):
        ts = base + dt.timedelta(hours=h)
        # Create a sinusoidal daily pattern plus a strong peak at hour 20 each day
        hour_in_day = h % 24
        val = 100 + 50 * math.sin(hour_in_day / 24 * 2 * math.pi)
        if hour_in_day == 20:
            val += 400  # strong peak
        points.append({"timestamp": ts.isoformat().replace('+00:00','Z'), "value": val, "unit": "bytes"})
    return points


def test_last7days_peak_hours_top():
    data = {
        "period": "last7days",
        "points": _build_points(7),
        "domain_summaries": [
            {"domain": "a.com", "total_traffic_bytes": 123456},
            {"domain": "b.com", "total_traffic_bytes": 23456},
        ],
        "total_traffic_bytes": 0,  # not used for hourly peaks; sum_intervals used
        "timezone": "Asia/Shanghai",
    }
    insights = analyze_traffic(data)
    dist = insights["distribution"]
    assert "peak_hours_top" in dist
    top_list = dist["peak_hours_top"]
    assert len(top_list) <= 5
    # Ensure ordering descending by total_bytes
    bytes_list = [x["total_bytes"] for x in top_list]
    assert bytes_list == sorted(bytes_list, reverse=True)
