"""来凤市井雷达主入口：串联采集 -> AI 交叉推理总编 -> 微信排版工作台 -> 提醒推送。"""

from __future__ import annotations

import datetime as dt
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .ai_editor import generate_daily_article
from .calendar_engine import build_radar_horizon, load_calendar_config
from .dark_data_collector import collect_all_dark_data, mark_issues_archived
from .notifier import notify_all
from .weather_collector import collect_laifeng_weather
from .web_collector import collect_public_news
from .wechat_draft_publisher import try_push_wechat_draft
from .wechat_renderer import publish_static_site

ROOT_DIR = Path(__file__).resolve().parent.parent
BEIJING_TZ = dt.timezone(dt.timedelta(hours=8))


def get_target_date() -> dt.date:
    override = os.getenv("TARGET_DATE", "").strip()
    if override:
        return dt.date.fromisoformat(override)
    return dt.datetime.now(BEIJING_TZ).date()


def main() -> int:
    load_dotenv(ROOT_DIR / ".env")

    base_date = get_target_date()
    publish_date = base_date.isoformat()
    print(f"=== 来凤市井雷达启动 | 目标日期（北京时间）: {publish_date} ===")

    # 1. 日历与赶场引擎
    calendar_cfg = load_calendar_config(ROOT_DIR / "config" / "laifeng_calendar.json")
    horizon = build_radar_horizon(base_date, calendar_cfg)
    print(
        f"[1/6] 日历匹配完成：今日农历{horizon['today']['lunar_str']}，"
        f"明日赶场乡镇 {len(horizon['tomorrow']['market_towns'])} 个"
    )

    # 2. 精准天气采集
    weather = collect_laifeng_weather(horizon)
    ok_cnt = sum(1 for loc in weather["locations"] if loc.get("ok"))
    print(f"[2/6] 天气采集完成：{ok_cnt}/{len(weather['locations'])} 个乡镇成功")

    # 3. 公网资讯与政务抓取
    public_news = collect_public_news(ROOT_DIR / "config" / "sources.json")
    print(f"[3/6] 公网动态采集完成：共 {len(public_news)} 条")

    # 4. 暗数据采风箱（GitHub Issues + 本地收件箱）
    dark_data = collect_all_dark_data(ROOT_DIR / "data" / "dark_inbox.json")
    print(f"[4/6] 市井暗数据加载完成：共 {len(dark_data)} 条")

    # 5. AI 总编辑撰稿
    payload = {
        "publish_date": publish_date,
        "horizon": horizon,
        "weather": weather,
        "public_news": public_news,
        "dark_data": dark_data,
    }
    article = generate_daily_article(payload)
    print(f"[5/6] 成稿完成（模式: {article.get('mode')}），主标题：{article.get('titles', [''])[0]}")

    # 6. 渲染微信内联排版 & 更新 GitHub Pages 静态工作台
    site_out = publish_static_site(ROOT_DIR / "docs", publish_date, article)
    print(f"[6/6] 工作台页面已生成：{site_out['index_path']}")

    # 可选：自动归档本次收录的 GitHub Issues（仅在 GitHub Actions 或明确开启时）
    if os.getenv("ARCHIVE_ISSUES", "true").lower() == "true":
        mark_issues_archived(dark_data, publish_date)

    # 可选：多渠道提醒（钉钉 / 飞书 / 企微 / 邮箱）
    notify_all(publish_date, article, site_out["wechat_html"])

    # 预留：未来已认证公众号自动入草稿箱
    try_push_wechat_draft(article, site_out["wechat_html"])

    print("=== 本次雷达任务全部完成 ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
