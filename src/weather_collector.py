"""三源气象交叉验证采集模块：中国天气网来凤官方站(101201007) + 欧洲 ECMWF + 美国 NOAA GFS。"""

from __future__ import annotations

import re
from typing import Any

import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
CN_WEATHER_LAIFENG_URL = "http://t.weather.itboy.net/api/weather/city/101201007"

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    )
}

WMO_WEATHER_MAP = {
    0: "晴",
    1: "大部晴朗",
    2: "多云",
    3: "阴",
    45: "有雾",
    48: "冻雾",
    51: "毛毛雨",
    53: "小阵雨",
    55: "细雨",
    61: "小雨",
    63: "中雨",
    65: "大雨",
    66: "冻雨",
    67: "强冻雨",
    71: "小雪",
    73: "中雪",
    75: "大雪",
    80: "阵雨",
    81: "中阵雨",
    82: "强阵雨",
    95: "雷阵雨",
    96: "雷雨伴冰雹",
    99: "强雷雨伴冰雹",
}


def decode_wmo(code: int | None) -> str:
    if code is None:
        return "未知"
    return WMO_WEATHER_MAP.get(int(code), f"多变天气({code})")


def _parse_cn_temp(text: str) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", str(text or ""))
    return float(m.group(0)) if m else None


def _is_precip_weather(weather_text: str, rain_mm: float = 0.0) -> bool:
    if rain_mm >= 0.4:
        return True
    return any(k in (weather_text or "") for k in ("雨", "雪", "冰雹", "冻雨"))


def fetch_cn_laifeng_weather(timeout: int = 10) -> dict[str, Any]:
    """拉取中国天气网来凤县(101201007)官方城市预报。"""
    try:
        resp = requests.get(CN_WEATHER_LAIFENG_URL, headers=DEFAULT_HEADERS, timeout=timeout)
        resp.raise_for_status()
        raw = resp.json()
        if raw.get("status") != 200:
            raise ValueError(f"中国天气接口状态异常: {raw.get('status')}")
        days_by_date: dict[str, dict[str, Any]] = {}
        for item in raw.get("data", {}).get("forecast", []):
            ymd = item.get("ymd")
            if not ymd:
                continue
            t_min = _parse_cn_temp(item.get("low", ""))
            t_max = _parse_cn_temp(item.get("high", ""))
            w_type = (item.get("type") or "").strip()
            days_by_date[ymd] = {
                "source": "中国天气(来凤站)",
                "date": ymd,
                "weather": w_type,
                "temp_min": t_min,
                "temp_max": t_max,
                "rain_sum_mm": None,
                "wind": f"{item.get('fx', '')}{item.get('fl', '')}".strip(),
                "notice": item.get("notice", ""),
            }
        return {"ok": True, "source": "中国天气(来凤站)", "days_by_date": days_by_date}
    except Exception as exc:
        print(f"[weather] 中国天气来凤站暂不可用（自动降级为欧美双模型核验）: {exc}")
        return {"ok": False, "source": "中国天气(来凤站)", "error": str(exc), "days_by_date": {}}


def fetch_open_meteo_model(
    lat: float, lon: float, model_id: str, label: str, forecast_days: int = 4, timeout: int = 15
) -> dict[str, Any]:
    """拉取 Open-Meteo 单个独立数值气象模型（如 ecmwf_ifs025 或 gfs_seamless）。"""
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
        "timezone": "Asia/Shanghai",
        "forecast_days": forecast_days,
        "models": model_id,
    }
    try:
        resp = requests.get(OPEN_METEO_URL, params=params, timeout=timeout)
        resp.raise_for_status()
        daily = resp.json().get("daily", {})
        dates = daily.get("time", [])
        days_by_date: dict[str, dict[str, Any]] = {}
        for idx, d in enumerate(dates):
            code = daily.get("weather_code", [None])[idx]
            t_max = daily.get("temperature_2m_max", [None])[idx]
            t_min = daily.get("temperature_2m_min", [None])[idx]
            rain_sum = daily.get("precipitation_sum", [0])[idx]
            wind_max = daily.get("wind_speed_10m_max", [0])[idx]
            days_by_date[d] = {
                "source": label,
                "date": d,
                "weather": decode_wmo(code),
                "temp_min": round(float(t_min), 1) if t_min is not None else None,
                "temp_max": round(float(t_max), 1) if t_max is not None else None,
                "rain_sum_mm": round(float(rain_sum or 0.0), 1),
                "wind_max_kmh": round(float(wind_max or 0.0), 1),
            }
        return {"ok": True, "source": label, "days_by_date": days_by_date}
    except Exception as exc:
        print(f"[weather] {label}({lat},{lon}) 采集失败: {exc}")
        return {"ok": False, "source": label, "error": str(exc), "days_by_date": {}}


def derive_verified_stall_signal(
    t_min_low: float,
    t_max_high: float,
    any_precip: bool,
    all_precip: bool,
    has_conflict: bool,
) -> str:
    tags: list[str] = []
    if all_precip:
        tags.append("多源一致报有降水，务必带雨棚/防雨布，备货转向热食、雨具、厚袜子，冷饮减量")
    elif any_precip and has_conflict:
        tags.append("多源对是否降水有分歧，稳妥起见务必带防雨布，抓住上午雨歇窗口出摊")
    elif any_precip:
        tags.append("局地有弱降水可能，备好防雨罩，灵活调整收摊时间")
    else:
        tags.append("多源一致判断无明显降雨，适合全天正常出摊与早夜市经营")

    if t_min_low <= 5:
        tags.append("早晚偏冷，热汤粉面/烤红薯/热饮/冬季手套袜子更好卖")
    elif t_max_high >= 30:
        tags.append("午后偏热，早市和傍晚夜市人流最旺，凉饮遮阳品需求高")
    elif (t_max_high - t_min_low) >= 9:
        tags.append("昼夜温差较大，早市注意保暖防风")

    return "；".join(tags)


def merge_and_cross_verify(
    date_list: list[str], source_results: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """对多气象源按日逐项交叉比对，输出融合预报与分歧核验报告。"""
    days_out: list[dict[str, Any]] = []
    conflict_days: list[str] = []
    verified_days_count = 0

    for d in date_list:
        entries = [
            src["days_by_date"][d]
            for src in source_results
            if src.get("ok") and d in src.get("days_by_date", {})
        ]
        if not entries:
            continue

        mins = [e["temp_min"] for e in entries if e.get("temp_min") is not None]
        maxs = [e["temp_max"] for e in entries if e.get("temp_max") is not None]
        t_min_avg = round(sum(mins) / len(mins), 1) if mins else 0.0
        t_max_avg = round(sum(maxs) / len(maxs), 1) if maxs else 0.0
        t_min_spread = round(max(mins) - min(mins), 1) if len(mins) >= 2 else 0.0
        t_max_spread = round(max(maxs) - min(maxs), 1) if len(maxs) >= 2 else 0.0

        precip_flags = [
            _is_precip_weather(e.get("weather", ""), float(e.get("rain_sum_mm") or 0.0))
            for e in entries
        ]
        any_precip = any(precip_flags)
        all_precip = all(precip_flags)
        precip_conflict = any_precip and (not all_precip)

        # 优先采用中国天气网中文天气描述作为主现象，若分歧则并列展示
        cn_entry = next((e for e in entries if "中国天气" in e["source"]), None)
        primary_weather = (cn_entry["weather"] if cn_entry else entries[0]["weather"]) or "多云"

        notes: list[str] = []
        if len(entries) < 2:
            consensus_level = "单源降级"
            notes.append("仅 1 个气象源连通，建议出门前再看一眼实时雷达图")
        elif precip_conflict or t_min_spread >= 4.0 or t_max_spread >= 4.0:
            consensus_level = "存在分歧"
            conflict_days.append(d)
            if precip_conflict:
                detail = " vs ".join(f"{e['source']}:{e['weather']}" for e in entries)
                notes.append(f"降水判断有分歧（{detail}）")
            if t_min_spread >= 4.0 or t_max_spread >= 4.0:
                detail_t = " vs ".join(
                    f"{e['source']}:{e['temp_min']}~{e['temp_max']}℃" for e in entries
                )
                notes.append(f"气温跨度较大（{detail_t}）")
        else:
            consensus_level = "多源一致"
            verified_days_count += 1
            notes.append(f"{len(entries)} 源预报高度一致")

        has_conflict = consensus_level == "存在分歧"
        stall_signal = derive_verified_stall_signal(
            t_min_low=min(mins) if mins else t_min_avg,
            t_max_high=max(maxs) if maxs else t_max_avg,
            any_precip=any_precip,
            all_precip=all_precip,
            has_conflict=has_conflict,
        )

        days_out.append(
            {
                "date": d,
                "weather": primary_weather,
                "temp_min": round(min(mins), 1) if mins else t_min_avg,
                "temp_max": round(max(maxs), 1) if maxs else t_max_avg,
                "temp_min_avg": t_min_avg,
                "temp_max_avg": t_max_avg,
                "consensus_level": consensus_level,
                "sources_count": len(entries),
                "verification_note": "；".join(notes),
                "stall_signal": stall_signal,
                "raw_sources": [
                    {
                        "source": e["source"],
                        "weather": e["weather"],
                        "temp_min": e["temp_min"],
                        "temp_max": e["temp_max"],
                        "rain_sum_mm": e.get("rain_sum_mm"),
                    }
                    for e in entries
                ],
            }
        )

    summary = {
        "active_sources": [s["source"] for s in source_results if s.get("ok")],
        "failed_sources": [s["source"] for s in source_results if not s.get("ok")],
        "verified_consistent_days": verified_days_count,
        "conflict_days": conflict_days,
        "total_days": len(days_out),
    }
    return days_out, summary


def collect_laifeng_weather(horizon: dict[str, Any]) -> dict[str, Any]:
    """县城启用三源交叉验证(中国天气+ECMWF+GFS)，赶场重点乡镇启用双模型交叉验证(ECMWF+GFS)。"""
    forecast_days = 7 if horizon["today"]["weekday_index"] == 6 else 4
    date_list = [d["date"] for d in horizon.get("schedule", [])]

    cn_county = fetch_cn_laifeng_weather()

    targets: list[dict[str, Any]] = []
    seen_names: set[str] = set()

    for town in horizon.get("all_towns", []):
        if "翔凤镇" in town["name"]:
            targets.append(town)
            seen_names.add(town["name"])
            break

    # 重点赶场乡镇（今明两天）做双模型核验，控制总请求数高效稳定
    for day_info in horizon.get("schedule", [])[:2]:
        for mt in day_info.get("market_towns", []):
            if mt["name"] not in seen_names:
                targets.append(mt)
                seen_names.add(mt["name"])

    locations_out: list[dict[str, Any]] = []
    county_verification: dict[str, Any] = {}

    for loc in targets:
        ecmwf = fetch_open_meteo_model(
            loc["lat"], loc["lon"], "ecmwf_ifs025", "欧洲ECMWF", forecast_days
        )
        gfs = fetch_open_meteo_model(
            loc["lat"], loc["lon"], "gfs_seamless", "美国NOAA-GFS", forecast_days
        )
        src_list = [cn_county, ecmwf, gfs] if "翔凤镇" in loc["name"] else [ecmwf, gfs]
        merged_days, verify_meta = merge_and_cross_verify(date_list, src_list)
        if "翔凤镇" in loc["name"]:
            county_verification = verify_meta

        locations_out.append(
            {
                "name": loc["name"],
                "lat": loc["lat"],
                "lon": loc["lon"],
                "ok": len(merged_days) > 0,
                "verification": verify_meta,
                "days": merged_days,
            }
        )

    return {
        "source": "三源气象交叉核验（中国天气来凤站 101201007 + 欧洲ECMWF + 美国NOAA-GFS）",
        "forecast_days": forecast_days,
        "county_verification": county_verification,
        "locations": locations_out,
    }
