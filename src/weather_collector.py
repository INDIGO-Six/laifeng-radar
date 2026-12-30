"""天气采集模块：基于免费零 Key 的 Open-Meteo API 精准抓取来凤及赶场乡镇天气。"""

from __future__ import annotations

from typing import Any
import requests

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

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


def derive_stall_weather_signal(
    t_max: float, t_min: float, rain_prob: float, rain_sum: float, wind_max: float
) -> str:
    """将气象数值翻译成摆摊与出行的一句话决策信号。"""
    tags: list[str] = []
    if rain_sum >= 5.0 or rain_prob >= 65:
        tags.append("明显降水风险，务必带雨棚/防雨布，备货转向热食、雨具、防滑鞋袜，冷饮减量")
    elif rain_sum >= 0.5 or rain_prob >= 35:
        tags.append("有局地阵雨可能，建议备好防雨罩，抓住上午雨歇窗口出摊")
    else:
        tags.append("降水概率低，适合全天正常出摊与早夜市经营")

    if t_min <= 4:
        tags.append("早晚湿冷刺骨，热汤粉面/烤红薯/保暖手套袜子/热饮最好卖")
    elif t_max >= 30:
        tags.append("午后偏热，早市和傍晚夜市黄金时段明显，冰饮/凉虾/遮阳好卖")
    elif (t_max - t_min) >= 10:
        tags.append("昼夜温差大，早市注意保暖，午后人流偏舒适")

    if wind_max >= 28:
        tags.append("阵风较大，遮阳伞和轻型货架需加重固定")

    return "；".join(tags)


def fetch_point_weather(
    name: str, lat: float, lon: float, forecast_days: int = 4, timeout: int = 15
) -> dict[str, Any]:
    """获取单个乡镇坐标的未来逐日天气。"""
    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
        "timezone": "Asia/Shanghai",
        "forecast_days": forecast_days,
    }
    try:
        resp = requests.get(OPEN_METEO_URL, params=params, timeout=timeout)
        resp.raise_for_status()
        raw = resp.json()
        daily = raw.get("daily", {})
        dates = daily.get("time", [])
        days_out: list[dict[str, Any]] = []
        for idx, d in enumerate(dates):
            code = daily.get("weather_code", [None])[idx]
            t_max = float(daily.get("temperature_2m_max", [0])[idx] or 0)
            t_min = float(daily.get("temperature_2m_min", [0])[idx] or 0)
            rain_sum = float(daily.get("precipitation_sum", [0])[idx] or 0)
            rain_prob = float(daily.get("precipitation_probability_max", [0])[idx] or 0)
            wind_max = float(daily.get("wind_speed_10m_max", [0])[idx] or 0)
            days_out.append(
                {
                    "date": d,
                    "weather": decode_wmo(code),
                    "temp_max": round(t_max, 1),
                    "temp_min": round(t_min, 1),
                    "rain_sum_mm": round(rain_sum, 1),
                    "rain_prob_pct": int(round(rain_prob)),
                    "wind_max_kmh": round(wind_max, 1),
                    "stall_signal": derive_stall_weather_signal(
                        t_max, t_min, rain_prob, rain_sum, wind_max
                    ),
                }
            )
        return {"name": name, "lat": lat, "lon": lon, "ok": True, "days": days_out}
    except Exception as exc:
        return {"name": name, "lat": lat, "lon": lon, "ok": False, "error": str(exc), "days": []}


def collect_laifeng_weather(horizon: dict[str, Any]) -> dict[str, Any]:
    """拉取来凤县城 + 明日/近期赶场重点乡镇的精准天气。"""
    forecast_days = 7 if horizon["today"]["weekday_index"] == 6 else 4
    targets: dict[str, dict[str, Any]] = {}

    # 必采：翔凤镇（来凤县城）
    for town in horizon.get("all_towns", []):
        if "翔凤镇" in town["name"]:
            targets[town["name"]] = town
            break

    # 动态追加：明天与后天要赶场的乡镇（避免重复请求过多）
    for day_info in horizon.get("schedule", [])[:3]:
        for mt in day_info.get("market_towns", []):
            targets[mt["name"]] = mt

    results: list[dict[str, Any]] = []
    for name, loc in targets.items():
        results.append(
            fetch_point_weather(
                name=name,
                lat=loc["lat"],
                lon=loc["lon"],
                forecast_days=forecast_days,
            )
        )

    return {
        "source": "Open-Meteo (Asia/Shanghai)",
        "forecast_days": forecast_days,
        "locations": results,
    }
