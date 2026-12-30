"""来凤周期日历引擎：农历转换、乡镇赶场匹配、学校节点与黄历好日子检测。"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from lunar_python import Solar

WEEKDAY_CN = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
HOT_YI_KEYWORDS = ("嫁娶", "开市", "入宅", "安床", "移徙", "订盟")


def load_calendar_config(config_path: Path) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def analyze_date(target_date: dt.date, config: dict[str, Any]) -> dict[str, Any]:
    """计算指定公历日期的农历、赶场乡镇、学校事件和黄历商业机会。"""
    solar = Solar.fromYmd(target_date.year, target_date.month, target_date.day)
    lunar = solar.getLunar()

    lunar_day = lunar.getDay()
    lunar_tail = lunar_day % 10
    lunar_str = f"{lunar.getMonthInChinese()}月{lunar.getDayInChinese()}"
    jieqi = lunar.getJieQi() or ""

    # 匹配赶场乡镇
    market_towns: list[dict[str, Any]] = []
    for town in config.get("towns", []):
        if town.get("market_type") == "lunar_tail" and lunar_tail in town.get("lunar_days", []):
            market_towns.append(
                {
                    "name": town["name"],
                    "lat": town["lat"],
                    "lon": town["lon"],
                    "note": town.get("market_note", ""),
                    "key_spots": town.get("key_spots", []),
                }
            )

    # 匹配学校/假期节点
    date_iso = target_date.isoformat()
    school_hits = [
        ev for ev in config.get("school_events", []) if ev.get("date") == date_iso
    ]

    # 检测黄历“好日子”（关联婚庆、鲜花、代驾、喜宴零工需求）
    yi_list = list(lunar.getDayYi())
    hot_yi = [item for item in yi_list if item in HOT_YI_KEYWORDS]
    good_day_note = ""
    if "嫁娶" in hot_yi or "入宅" in hot_yi:
        good_day_note = (
            f"传统黄历宜「{'、'.join(hot_yi)}」，县城及乡镇易出现喜宴、搬家扎堆，"
            "鲜花、气球、代驾、酒席零工及烟酒副食需求上升。"
        )

    return {
        "date": date_iso,
        "weekday": WEEKDAY_CN[target_date.weekday()],
        "weekday_index": target_date.weekday(),
        "lunar_str": lunar_str,
        "lunar_day": lunar_day,
        "lunar_tail": lunar_tail,
        "jieqi": jieqi,
        "market_towns": market_towns,
        "school_events": school_hits,
        "hot_yi": hot_yi,
        "good_day_note": good_day_note,
    }


def build_radar_horizon(
    base_date: dt.date, config: dict[str, Any]
) -> dict[str, Any]:
    """构建今日、明日及未来 7 天全景日历（周日重点输出全周预测）。"""
    days_ahead = 7 if base_date.weekday() == 6 else 4
    daily_schedule = [
        analyze_date(base_date + dt.timedelta(days=offset), config)
        for offset in range(days_ahead)
    ]

    theme_map = config.get("weekly_themes", {})
    today_theme = theme_map.get(
        str(base_date.weekday()),
        {
            "name": "每日市井雷达",
            "focus": "赶场天气预测 + 本地生活避坑 + 市井活情报",
        },
    )

    return {
        "region_name": config.get("region_name", "湖北恩施·来凤"),
        "cross_border_note": config.get("cross_border_note", ""),
        "base_date": base_date.isoformat(),
        "today": daily_schedule[0],
        "tomorrow": daily_schedule[1] if len(daily_schedule) > 1 else daily_schedule[0],
        "schedule": daily_schedule,
        "today_theme": today_theme,
        "all_towns": config.get("towns", []),
    }
