import datetime as dt
from typing import Dict, Any, List
from zoneinfo import ZoneInfo


def analyze_traffic(data: Dict[str, Any]) -> Dict[str, Any]:
    """Produce multidimensional insights & recommendations based on traffic data structure
    expected shape (subset): {
        points: [ {timestamp: str (Beijing iso), value: float, unit: 'bytes'} ],
        domain_summaries: [ {domain, total_traffic_bytes} ],
        total_traffic_bytes: float,
        timezone: 'Asia/Shanghai'
    }
    Returns dict with keys: stats, distribution, recommendations.
    """
    points: List[Dict[str, Any]] = data.get("points") or []
    domain_summaries: List[Dict[str, Any]] = data.get("domain_summaries") or []
    total = float(data.get("total_traffic_bytes") or 0.0)
    tz_name = data.get("timezone") or "Asia/Shanghai"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")

    if not points and total == 0:
        return {
            "stats": {"note": "无流量数据"},
            "distribution": {},
            "recommendations": ["当前没有可分析的流量数据（可能当日尚无访问或权限不足）"]
        }

    # Basic stats
    interval_count = len(points)
    values = [float(p.get("value") or 0.0) for p in points]
    total_series = sum(values)  # This may already equal total_traffic_bytes (approx)
    avg = total_series / interval_count if interval_count else 0.0
    peak = max(values) if values else 0.0
    peak_idx = values.index(peak) if values else -1
    peak_ts = points[peak_idx]["timestamp"] if peak_idx >= 0 else None
    peak_ratio = (peak / avg) if avg > 0 else 0.0

    # Hourly distribution (Beijing local hour-of-day aggregation)
    hourly = {h: 0.0 for h in range(24)}
    # For multi-day peak hour detection (unique date-hour)
    hourly_full: Dict[dt.datetime, float] = {}
    for p in points:
        ts = p.get("timestamp")
        val = float(p.get("value") or 0.0)
        try:
            if not ts:
                continue
            if ts.endswith("Z"):
                d = dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(tz)
            else:
                d = dt.datetime.fromisoformat(ts)
                if d.tzinfo is None:
                    d = d.replace(tzinfo=tz)
            hour = d.hour
            hourly[hour] += val
            hour_bucket = d.replace(minute=0, second=0, microsecond=0)
            hourly_full[hour_bucket] = hourly_full.get(hour_bucket, 0.0) + val
        except Exception:
            continue

    # Sort domains
    sorted_domains = sorted(domain_summaries, key=lambda x: x.get("total_traffic_bytes", 0), reverse=True)
    top_domains = []
    for d in sorted_domains[:5]:
        dom_total = float(d.get("total_traffic_bytes") or 0)
        perc = (dom_total / total) * 100 if total > 0 else 0
        top_domains.append({
            "domain": d.get("domain"),
            "total_traffic_bytes": dom_total,
            "percent_of_total": round(perc, 2)
        })

    top1_percent = top_domains[0]["percent_of_total"] if top_domains else 0
    top3_percent = sum(x["percent_of_total"] for x in top_domains[:3])

    # Low traffic hours (<20% of average hourly)
    total_hourly = sum(hourly.values())
    avg_hourly = total_hourly / 24 if total_hourly else 0
    low_hours = [h for h, v in hourly.items() if avg_hourly > 0 and v < avg_hourly * 0.2]

    recommendations: List[str] = []
    if peak_ratio > 2:
        recommendations.append(f"峰值/均值比 {peak_ratio:.2f} 偏高，考虑弹性扩容、峰前预热或缓存策略优化。")
    if top1_percent > 70:
        recommendations.append(f"单域名占比 {top1_percent:.1f}% 过高，存在流量集中风险，可评估拆分或区域调度。")
    if top3_percent > 85:
        recommendations.append(f"前三域名汇总占比 {top3_percent:.1f}% ，整体结构较集中，需关注热点域名健康。")
    if low_hours:
        window = ",".join(str(h) for h in low_hours[:8]) + ("..." if len(low_hours) > 8 else "")
        recommendations.append(f"低流量时段（小时）: {window}，可安排发布/回源校验等运维操作。")
    if not recommendations:
        recommendations.append("流量分布较均衡，暂无明显风险；可继续监控峰值与域名占比趋势。")

    distribution_extra: Dict[str, Any] = {}
    period = data.get("period")
    if period == "last7days" and hourly_full:
        # Aggregate and sort by descending bytes, take top 5 unique hour buckets across the 7-day window
        sorted_hours = sorted(hourly_full.items(), key=lambda x: x[1], reverse=True)[:5]
        peak_hours_top = []
        for h_dt, h_val in sorted_hours:
            perc = (h_val / total_series * 100) if total_series > 0 else 0
            peak_hours_top.append({
                "hour_start": h_dt.isoformat(timespec="seconds"),
                "total_bytes": h_val,
                "percent_of_total_points_sum": round(perc, 3)
            })
        distribution_extra["peak_hours_top"] = peak_hours_top

    return {
        "stats": {
            "interval_count": interval_count,
            "sum_intervals_bytes": total_series,
            "reported_total_bytes": total,
            "average_interval_bytes": avg,
            "peak_interval_bytes": peak,
            "peak_timestamp": peak_ts,
            "peak_to_avg_ratio": round(peak_ratio, 2),
        },
        "distribution": {
            "hourly_bytes": hourly,
            "top_domains": top_domains,
            "top1_percent": round(top1_percent, 2),
            "top3_percent": round(top3_percent, 2),
            "low_traffic_hours": low_hours,
            **distribution_extra,
        },
        "recommendations": recommendations,
    }
