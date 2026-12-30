"""来凤市井雷达主入口：四层交叉验证采集 -> AI 总编 -> 成稿事实核查 -> 微信排版工作台 -> 提醒推送。"""

from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .ai_editor import generate_daily_article
from .calendar_engine import build_radar_horizon, load_calendar_config
from .dark_data_collector import collect_all_dark_data, mark_issues_archived
from .fact_checker import run_fact_check
from .notifier import notify_all
from .weather_collector import collect_laifeng_weather
from .web_collector import collect_public_news
from .wechat_draft_publisher import try_push_wechat_draft
from .wechat_renderer import publish_static_site

ROOT_DIR = Path(__file__).resolve().parent.parent
BEIJING_TZ = dt.timezone(dt.timedelta(hours=8))


def get_target_date() -> dt.date:
    override = (os.getenv("TARGET_DATE") or "").strip()
    if override:
        return dt.date.fromisoformat(override)
    return dt.datetime.now(BEIJING_TZ).date()


def main() -> int:
    load_dotenv(ROOT_DIR / ".env")

    base_date = get_target_date()
    publish_date = base_date.isoformat()
    print(f"=== 来凤市井雷达启动（四层交叉验证版） | 目标日期（北京时间）: {publish_date} ===")

    # 1. 日历与赶场引擎
    calendar_cfg = load_calendar_config(ROOT_DIR / "config" / "laifeng_calendar.json")
    horizon = build_radar_horizon(base_date, calendar_cfg)
    print(
        f"[1/7] 日历匹配完成：今日农历{horizon['today']['lunar_str']}，"
        f"明日赶场乡镇 {len(horizon['tomorrow']['market_towns'])} 个"
    )

    # 2. 三源气象交叉验证（中国天气来凤站 + 欧洲ECMWF + 美国NOAA-GFS）
    weather = collect_laifeng_weather(horizon)
    cv = weather.get("county_verification", {})
    print(
        f"[2/7] 气象交叉核验完成：活跃源 {len(cv.get('active_sources', []))} 个"
        f"（{' / '.join(cv.get('active_sources', []))}），分歧日：{', '.join(cv.get('conflict_days', [])) or '无'}"
    )

    # 3. 公网资讯精准子栏目 + 时效过滤 + 正文提取
    news_bundle = collect_public_news(ROOT_DIR / "config" / "sources.json", base_date)
    public_news = news_bundle["items"]
    news_v = news_bundle["verification"]
    print(
        f"[3/7] 公网公告核验完成：保留近效期 {news_v['kept_fresh_count']} 条"
        f"（含正文 {news_v['detail_extracted_count']} 条），拦截过期旧帖 {news_v['expired_dropped_count']} 条"
    )

    # 4. 市井暗数据采风箱 + 时效过期淘汰 + 可信度分级
    dark_bundle = collect_all_dark_data(ROOT_DIR / "data" / "dark_inbox.json", base_date)
    dark_data = dark_bundle["items"]
    dark_v = dark_bundle["verification"]
    print(
        f"[4/7] 市井暗数据核验完成：有效 {dark_v['kept_fresh_count']} 条，"
        f"拦截过期 {dark_v['expired_dropped_count']} 条"
    )

    # 5. AI 总编辑撰稿
    payload = {
        "publish_date": publish_date,
        "horizon": horizon,
        "weather": weather,
        "public_news": public_news,
        "public_news_verification": news_v,
        "dark_data": dark_data,
        "dark_data_verification": dark_v,
    }
    article = generate_daily_article(payload)
    print(f"[5/7] 成稿完成（模式: {article.get('mode')}），主标题：{article.get('titles', [''])[0]}")

    # 6. 成稿后置硬核事实核查门禁
    fact_check = run_fact_check(payload, article)
    print(f"[6/7] 事实核查完成：{fact_check['badge']}")

    # 7. 渲染微信内联排版 & 更新带体检卡的 GitHub Pages 静态工作台
    site_out = publish_static_site(
        ROOT_DIR / "docs", publish_date, article, fact_check=fact_check
    )
    print(f"[7/7] 工作台页面已生成：{site_out['index_path']}")

    # 可选：自动归档本次收录的 GitHub Issues
    if (os.getenv("ARCHIVE_ISSUES") or "true").lower() == "true":
        mark_issues_archived(dark_data, publish_date)

    # 多渠道提醒（附带核验体检摘要）
    notify_all(publish_date, article, site_out["wechat_html"], fact_check=fact_check)

    # 预留：未来已认证公众号自动入草稿箱
    try_push_wechat_draft(article, site_out["wechat_html"])

    print("=== 本次雷达任务全部完成 ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
