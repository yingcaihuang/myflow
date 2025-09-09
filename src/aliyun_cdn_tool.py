import os
import csv
import datetime as dt
from pathlib import Path
from typing import Optional, List, Dict, Any
from zoneinfo import ZoneInfo

from alibabacloud_tea_openapi import models as open_api_models
from alibabacloud_cdn20180510.client import Client as Cdn20180510Client
from alibabacloud_cdn20180510 import models as cdn_models


def _build_client() -> Cdn20180510Client:
    """Builds an Alibaba Cloud CDN client from environment variables.

    Required envs:
    - ALIBABA_CLOUD_ACCESS_KEY_ID
    - ALIBABA_CLOUD_ACCESS_KEY_SECRET

    Optional envs:
    - ALIBABA_CLOUD_REGION_ID (default cn-hangzhou)
    - ALIBABA_CLOUD_SECURITY_TOKEN (STS)
    """
    access_key_id = os.getenv("ALIBABA_CLOUD_ACCESS_KEY_ID")
    access_key_secret = os.getenv("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
    if not access_key_id or not access_key_secret:
        raise RuntimeError("Missing Alibaba Cloud credentials. Set ALIBABA_CLOUD_ACCESS_KEY_ID and ALIBABA_CLOUD_ACCESS_KEY_SECRET.")

    region_id = os.getenv("ALIBABA_CLOUD_REGION_ID", "cn-hangzhou")
    security_token = os.getenv("ALIBABA_CLOUD_SECURITY_TOKEN")
    config = open_api_models.Config(
        access_key_id=access_key_id,
        access_key_secret=access_key_secret,
        region_id=region_id,
        security_token=security_token,
    )
    # Endpoint can be overridden via env if needed
    endpoint = os.getenv("ALIBABA_CLOUD_CDN_ENDPOINT", "cdn.aliyuncs.com")
    config.endpoint = endpoint

    return Cdn20180510Client(config)


def _iso8601_utc(dt_obj: dt.datetime) -> str:
    return dt_obj.strftime("%Y-%m-%dT%H:%M:%SZ")


def get_today_traffic(
    domain: Optional[str] = None,
    interval: Optional[str] = None,
    output_csv: bool = True,
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Query today's real-time traffic for Aliyun CDN.

    - domain: optional, a single accelerated domain to filter. If None, aggregates all domains under account.
    - interval: optional data granularity minutes as string, Aliyun decides based on range; you can hint with '1', '5', '60'.

    Returns a dict with:
      {
        'start_time': str,
        'end_time': str,
        'domain': Optional[str],
        'interval': str,
        'points': List[{ 'timestamp': str, 'value': float }],
        'total_traffic': float
      }
    Value unit: bytes per second aggregated per interval by API field Value; we additionally compute approximate bytes by value*buckets if possible.
    """
    client = _build_client()

    # Determine "today" in desired local timezone (default Asia/Shanghai), convert to UTC ISO8601
    tz_name = os.getenv("CDN_TIMEZONE", "Asia/Shanghai")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")

    now_local = dt.datetime.now(tz=tz)
    start_local = dt.datetime(year=now_local.year, month=now_local.month, day=now_local.day, tzinfo=tz)
    end_local = now_local
    # Convert to UTC for API
    start = start_local.astimezone(ZoneInfo("UTC"))
    end = end_local.astimezone(ZoneInfo("UTC"))
    start_bj = start_local.isoformat(timespec="seconds")
    end_bj = end_local.isoformat(timespec="seconds")

    def _fetch_one(dom: str) -> Dict[str, Any]:
        req = cdn_models.DescribeDomainRealTimeTrafficDataRequest(
            start_time=_iso8601_utc(start),
            end_time=_iso8601_utc(end),
            domain_name=dom,
        )
        if interval:
            req.interval = interval
        r = client.describe_domain_real_time_traffic_data(req).body
        modules = r.real_time_traffic_data_per_interval.data_module or []
        pts: List[Dict[str, Any]] = []
        total = 0.0
        for m in modules:
            ts = getattr(m, 'time_stamp', None) or getattr(m, 'timeStamp', None)
            val_str = getattr(m, 'value', '0') or '0'
            try:
                val = float(val_str)
            except Exception:
                val = 0.0
            # Convert timestamp to Beijing time for output, keep original UTC
            ts_bj = ts
            try:
                if ts and isinstance(ts, str):
                    ts_iso = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
                    d = dt.datetime.fromisoformat(ts_iso)
                    if d.tzinfo is None:
                        d = d.replace(tzinfo=ZoneInfo("UTC"))
                    ts_bj = d.astimezone(tz).isoformat(timespec="seconds")
            except Exception:
                ts_bj = ts
            pts.append({
                "timestamp": ts_bj,
                "timestamp_utc": ts,
                "value": val,
                "unit": "bytes",
            })
            total += val
        return {
            "start_time": r.start_time,
            "end_time": r.end_time,
            "domain": dom,
            "interval": r.data_interval,
            "points": pts,
            "total_traffic_bytes": total,
        }

    if domain:
        one = _fetch_one(domain)
        # Build summary and optional CSV
        domain_summaries = [
            {"domain": one["domain"], "total_traffic_bytes": one["total_traffic_bytes"]}
        ]
        csv_path = None
        if output_csv:
            out_dir = Path(output_dir or "outputs")
            out_dir.mkdir(parents=True, exist_ok=True)
            csv_path = out_dir / f"cdn_traffic_summary_{now_local.strftime('%Y%m%d')}_beijing.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=["domain", "total_traffic_bytes", "start_time_beijing", "end_time_beijing"],
                )
                writer.writeheader()
                for row in domain_summaries:
                    writer.writerow({
                        **row,
                        "start_time_beijing": start_bj,
                        "end_time_beijing": end_bj,
                    })
        one.update({
            "start_time_beijing": start_bj,
            "end_time_beijing": end_bj,
            "timezone": tz.key if hasattr(tz, 'key') else str(tz),
            "domain_summaries": domain_summaries,
        })
        if csv_path:
            one["csv_path"] = str(csv_path)
        return one

    # No domain specified: list all domains and aggregate
    domains: List[str] = []
    page = 1
    page_size = 50
    while True:
        list_req = cdn_models.DescribeUserDomainsRequest(page_number=page, page_size=page_size)
        list_resp = client.describe_user_domains(list_req).body
        page_data = getattr(list_resp.domains, 'page_data', []) or []
        for d in page_data:
            dom_name = getattr(d, 'domain_name', None) or getattr(d, 'DomainName', None)
            if dom_name:
                domains.append(dom_name)
        total_count = getattr(list_resp, 'total_count', None)
        if total_count is None:
            # Fallback: break when less than a full page
            if len(page_data) < page_size:
                break
        else:
            if page * page_size >= int(total_count):
                break
        page += 1

    if not domains:
        return {
            "start_time": _iso8601_utc(start),
            "end_time": _iso8601_utc(end),
            "start_time_beijing": start_bj,
            "end_time_beijing": end_bj,
            "domain": None,
            "interval": interval or "",
            "points": [],
            "total_traffic_bytes": 0.0,
            "timezone": tz.key if hasattr(tz, 'key') else str(tz),
            "domain_summaries": [],
            "note": "No CDN domains found under the account.",
        }

    # Aggregate points by timestamp across domains
    aggregated: Dict[str, float] = {}
    first_interval = ""
    agg_start = _iso8601_utc(start)
    agg_end = _iso8601_utc(end)
    domain_summaries: List[Dict[str, Any]] = []
    for dom in domains:
        try:
            one = _fetch_one(dom)
        except Exception:
            # Skip domains that fail to query
            continue
        domain_summaries.append({"domain": dom, "total_traffic_bytes": one.get("total_traffic_bytes", 0.0)})
        if not first_interval:
            first_interval = one.get("interval", "")
        # Normalize time range to overall min/max
        s = one.get("start_time")
        e = one.get("end_time")
        if s and s > agg_start:
            agg_start = s
        if e and e < agg_end:
            agg_end = e
        for p in one.get("points", []):
            ts = p.get("timestamp")  # already Beijing time string
            val = float(p.get("value", 0) or 0)
            if not ts:
                continue
            aggregated[ts] = aggregated.get(ts, 0.0) + val

    points = [
        {"timestamp": ts, "value": val, "unit": "bytes"}
        for ts, val in sorted(aggregated.items(), key=lambda x: x[0])
    ]
    # Optional CSV export (domain-wise summary only)
    csv_path = None
    if output_csv:
        out_dir = Path(output_dir or "outputs")
        out_dir.mkdir(parents=True, exist_ok=True)
        csv_path = out_dir / f"cdn_traffic_summary_{now_local.strftime('%Y%m%d')}_beijing.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["domain", "total_traffic_bytes", "start_time_beijing", "end_time_beijing"],
            )
            writer.writeheader()
            for row in domain_summaries:
                writer.writerow({
                    **row,
                    "start_time_beijing": start_bj,
                    "end_time_beijing": end_bj,
                })

    result = {
        "start_time": agg_start,
        "end_time": agg_end,
        "start_time_beijing": start_bj,
        "end_time_beijing": end_bj,
        "domain": None,
        "interval": first_interval,
        "points": points,
        "total_traffic_bytes": sum(v for v in aggregated.values()),
        "aggregated_domains_count": len(domains),
        "timezone": tz.key if hasattr(tz, 'key') else str(tz),
        "domain_summaries": domain_summaries,
    }
    if csv_path:
        result["csv_path"] = str(csv_path)
    return result


def _compute_period_range(period: str, tz: ZoneInfo) -> tuple[dt.datetime, dt.datetime, str]:
    """Return (start_local, end_local, label) for supported period keywords.
    Supported periods:
      - today
      - yesterday
      - day_before_yesterday
      - last3days  (含今天共3天)
      - last7days  (含今天共7天)
    """
    now_local = dt.datetime.now(tz=tz)
    today_start = dt.datetime(year=now_local.year, month=now_local.month, day=now_local.day, tzinfo=tz)
    if period == "today":
        return today_start, now_local, "today"
    if period == "yesterday":
        y_start = today_start - dt.timedelta(days=1)
        y_end = today_start - dt.timedelta(seconds=1)
        return y_start, y_end, "yesterday"
    if period == "day_before_yesterday":
        d_start = today_start - dt.timedelta(days=2)
        d_end = today_start - dt.timedelta(days=1, seconds=1)
        return d_start, d_end, "day_before_yesterday"
    if period == "last3days":  # 包含今天
        s = today_start - dt.timedelta(days=2)
        return s, now_local, "last3days"
    if period == "last7days":  # 包含今天
        s = today_start - dt.timedelta(days=6)
        return s, now_local, "last7days"
    raise ValueError(f"Unsupported period: {period}")


def get_period_traffic(
    period: str,
    domain: Optional[str] = None,
    output_csv: bool = True,
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Get traffic for a specified period (multi-day supported).

    Uses DescribeDomainTrafficData (historical) for date ranges > 24h or full past days.
    Fallback: if period == today -> delegates to get_today_traffic for better real-time granularity.
    """
    period = period.lower()
    if period == "today":
        return get_today_traffic(domain=domain, output_csv=output_csv, output_dir=output_dir)

    client = _build_client()
    tz_name = os.getenv("CDN_TIMEZONE", "Asia/Shanghai")
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    start_local, end_local, label = _compute_period_range(period, tz)

    # Convert to UTC ISO8601 expected by API (YYYY-MM-DDTHH:MM:SSZ)
    start_utc = start_local.astimezone(ZoneInfo("UTC"))
    end_utc = end_local.astimezone(ZoneInfo("UTC"))
    start_iso = _iso8601_utc(start_utc)
    end_iso = _iso8601_utc(end_utc)
    start_bj = start_local.isoformat(timespec="seconds")
    end_bj = end_local.isoformat(timespec="seconds")

    def _fetch_hist(dom: str) -> Dict[str, Any]:
        # Historical traffic data API
        try:
            req = cdn_models.DescribeDomainTrafficDataRequest(
                start_time=start_iso,
                end_time=end_iso,
                domain_name=dom,
            )
        except Exception as e:  # attribute mismatch fallback
            raise RuntimeError(f"构建请求失败(可能 SDK 版本不匹配): {e}")
        # interval let API decide
        resp = client.describe_domain_traffic_data(req).body
        modules = getattr(resp, 'traffic_data_per_interval', None)
        if modules:
            data_mods = getattr(modules, 'data_module', []) or []
        else:
            data_mods = []
        pts: List[Dict[str, Any]] = []
        total = 0.0
        for m in data_mods:
            ts = getattr(m, 'time_stamp', None) or getattr(m, 'timeStamp', None)
            val_str = getattr(m, 'value', None) or getattr(m, 'Value', None) or '0'
            try:
                val = float(val_str)
            except Exception:
                val = 0.0
            # Local timestamp
            ts_bj = ts
            try:
                if ts and isinstance(ts, str):
                    ts_iso = ts.replace("Z", "+00:00") if ts.endswith("Z") else ts
                    d = dt.datetime.fromisoformat(ts_iso)
                    if d.tzinfo is None:
                        d = d.replace(tzinfo=ZoneInfo("UTC"))
                    ts_bj = d.astimezone(tz).isoformat(timespec="seconds")
            except Exception:
                ts_bj = ts
            pts.append({
                "timestamp": ts_bj,
                "timestamp_utc": ts,
                "value": val,
                "unit": "bytes",
            })
            total += val
        interval_val = getattr(resp, 'data_interval', '')
        return {
            "domain": dom,
            "interval": interval_val,
            "points": pts,
            "total_traffic_bytes": total,
        }

    if domain:
        one = _fetch_hist(domain)
        domain_summaries = [{"domain": one["domain"], "total_traffic_bytes": one["total_traffic_bytes"]}]
        csv_path = None
        if output_csv:
            out_dir_p = Path(output_dir or "outputs")
            out_dir_p.mkdir(parents=True, exist_ok=True)
            csv_path = out_dir_p / f"cdn_traffic_summary_{label}_{start_local.strftime('%Y%m%d')}_{end_local.strftime('%Y%m%d')}_beijing.csv"
            with csv_path.open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=["domain", "total_traffic_bytes", "start_time_beijing", "end_time_beijing", "period"],
                )
                    
                writer.writeheader()
                writer.writerow({
                    "domain": one["domain"],
                    "total_traffic_bytes": one["total_traffic_bytes"],
                    "start_time_beijing": start_bj,
                    "end_time_beijing": end_bj,
                    "period": label,
                })
        result = {
            "period": label,
            "start_time": start_iso,
            "end_time": end_iso,
            "start_time_beijing": start_bj,
            "end_time_beijing": end_bj,
            "domain": one["domain"],
            "interval": one.get("interval", ""),
            "points": one["points"],
            "total_traffic_bytes": one["total_traffic_bytes"],
            "domain_summaries": domain_summaries,
            "timezone": tz.key if hasattr(tz, 'key') else str(tz),
        }
        if csv_path:
            result["csv_path"] = str(csv_path)
        return result

    # enumerate domains and aggregate
    domains: List[str] = []
    page = 1
    page_size = 50
    while True:
        list_req = cdn_models.DescribeUserDomainsRequest(page_number=page, page_size=page_size)
        list_resp = client.describe_user_domains(list_req).body
        page_data = getattr(list_resp.domains, 'page_data', []) or []
        for d in page_data:
            dom_name = getattr(d, 'domain_name', None) or getattr(d, 'DomainName', None)
            if dom_name:
                domains.append(dom_name)
        total_count = getattr(list_resp, 'total_count', None)
        if total_count is None:
            if len(page_data) < page_size:
                break
        else:
            if page * page_size >= int(total_count):
                break
        page += 1

    if not domains:
        return {
            "period": label,
            "start_time": start_iso,
            "end_time": end_iso,
            "start_time_beijing": start_bj,
            "end_time_beijing": end_bj,
            "domain": None,
            "interval": "",
            "points": [],
            "total_traffic_bytes": 0.0,
            "timezone": tz.key if hasattr(tz, 'key') else str(tz),
            "domain_summaries": [],
            "note": "No CDN domains found under the account.",
        }

    aggregated: Dict[str, float] = {}
    first_interval = ""
    domain_summaries: List[Dict[str, Any]] = []
    for dom in domains:
        try:
            one = _fetch_hist(dom)
        except Exception:
            continue
        domain_summaries.append({"domain": dom, "total_traffic_bytes": one.get("total_traffic_bytes", 0.0)})
        if not first_interval:
            first_interval = one.get("interval", "")
        for p in one.get("points", []):
            ts = p.get("timestamp")
            val = float(p.get("value", 0) or 0)
            if not ts:
                continue
            aggregated[ts] = aggregated.get(ts, 0.0) + val

    points = [
        {"timestamp": ts, "value": val, "unit": "bytes"}
        for ts, val in sorted(aggregated.items(), key=lambda x: x[0])
    ]

    csv_path = None
    if output_csv:
        out_dir_p = Path(output_dir or "outputs")
        out_dir_p.mkdir(parents=True, exist_ok=True)
        csv_path = out_dir_p / f"cdn_traffic_summary_{label}_{start_local.strftime('%Y%m%d')}_{end_local.strftime('%Y%m%d')}_beijing.csv"
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=["domain", "total_traffic_bytes", "start_time_beijing", "end_time_beijing", "period"],
            )
            writer.writeheader()
            for row in domain_summaries:
                writer.writerow({
                    **row,
                    "start_time_beijing": start_bj,
                    "end_time_beijing": end_bj,
                    "period": label,
                })

    result = {
        "period": label,
        "start_time": start_iso,
        "end_time": end_iso,
        "start_time_beijing": start_bj,
        "end_time_beijing": end_bj,
        "domain": None,
        "interval": first_interval,
        "points": points,
        "total_traffic_bytes": sum(v for v in aggregated.values()),
        "aggregated_domains_count": len(domains),
        "timezone": tz.key if hasattr(tz, 'key') else str(tz),
        "domain_summaries": domain_summaries,
    }
    if csv_path:
        result["csv_path"] = str(csv_path)
    return result
