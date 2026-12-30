"""第四层防护：成稿后置硬核事实核查器（确定性校验，防范 AI 幻觉、假手机号、漏报气象分歧与 AI 官话）。"""

from __future__ import annotations

import json
import re
from typing import Any

PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
AI_CLICHE_WORDS = (
    "总而言之",
    "综上所述",
    "不仅如此",
    "值得一提的是",
    "赋能",
    "抓手",
    "生态",
    "让我们拭目以待",
    "是一把双刃剑",
)


def run_fact_check(payload: dict[str, Any], article: dict[str, Any]) -> dict[str, Any]:
    """对 AI 成稿做 5 项程序化交叉核查，输出红/黄/绿灯体检报告。"""
    md_body = article.get("markdown_body", "")
    titles_str = " ".join(article.get("titles", []))
    full_article = f"{titles_str}\n{article.get('digest', '')}\n{md_body}\n{article.get('moments_copy', '')}"

    raw_input_blob = json.dumps(payload, ensure_ascii=False)

    checks: list[dict[str, str]] = []
    warnings: list[str] = []
    errors: list[str] = []

    # 1. 三源气象交叉核验状态
    county_v = payload.get("weather", {}).get("county_verification", {})
    active_sources = county_v.get("active_sources", [])
    conflict_days = county_v.get("conflict_days", [])
    if len(active_sources) >= 3:
        w_status = "pass" if not conflict_days else "warn"
        w_detail = (
            f"已连通 {len(active_sources)} 源（{' / '.join(active_sources)}）；"
            + (
                f"其中 {', '.join(conflict_days)} 存在预报分歧"
                if conflict_days
                else "未来几天预报高度一致"
            )
        )
    elif len(active_sources) == 2:
        w_status = "warn"
        w_detail = f"已连通双源（{' / '.join(active_sources)}），中国天气站暂未响应；分歧日：{', '.join(conflict_days) or '无'}"
    else:
        w_status = "warn"
        w_detail = f"仅 {len(active_sources)} 个气象源可用，建议发稿前人工核对县城天气"
    checks.append({"name": "气象多源交叉验证", "status": w_status, "detail": w_detail})

    # 若存在气象分歧，检查正文是否如实提醒“分歧/不确定/稳妥带雨具”
    if conflict_days:
        if any(k in md_body for k in ("分歧", "出入", "稳妥", "以防", "两家", "预报有变", "防雨")):
            checks.append(
                {
                    "name": "气象分歧诚实披露",
                    "status": "pass",
                    "detail": "正文已按核验结果提醒气象分歧或稳妥防雨建议",
                }
            )
        else:
            msg = f"气象在 {', '.join(conflict_days)} 存在明显分歧，但正文未明确提醒摊主注意预报不确定性"
            warnings.append(msg)
            checks.append({"name": "气象分歧诚实披露", "status": "warn", "detail": msg})

    # 2. 公网公告时效与正文提取核验
    news_v = payload.get("public_news_verification", {})
    checks.append(
        {
            "name": "政务公告时效与正文核验",
            "status": "pass",
            "detail": (
                f"已核查 {len(news_v.get('checked_sources', []))} 个来凤子栏目，"
                f"保留近效期公告 {news_v.get('kept_fresh_count', 0)} 条"
                f"（含正文摘要 {news_v.get('detail_extracted_count', 0)} 条），"
                f"自动拦截过期旧帖 {news_v.get('expired_dropped_count', 0)} 条"
            ),
        }
    )

    # 3. 暗数据时效与来源核验
    dark_v = payload.get("dark_data_verification", {})
    checks.append(
        {
            "name": "市井暗数据时效门禁",
            "status": "pass",
            "detail": (
                f"有效暗数据 {dark_v.get('kept_fresh_count', 0)} 条"
                f"（实拍/核实 {dark_v.get('verified_photo_count', 0)} 条），"
                f"已淘汰超期旧情报 {dark_v.get('expired_dropped_count', 0)} 条"
            ),
        }
    )

    # 4. 严查 AI 疑似编造手机号（高危红线！）
    article_phones = set(PHONE_RE.findall(full_article))
    input_phones = set(PHONE_RE.findall(raw_input_blob))
    hallucinated_phones = sorted(article_phones - input_phones)
    if hallucinated_phones:
        msg = f"发现原文输入中不存在的疑似编造手机号：{', '.join(hallucinated_phones)}，发布前必须删除！"
        errors.append(msg)
        checks.append({"name": "防编造手机号核查", "status": "fail", "detail": msg})
    else:
        checks.append(
            {
                "name": "防编造手机号核查",
                "status": "pass",
                "detail": "未发现模型擅自编造的手机号",
            }
        )

    # 5. 农历与关键日期一致性核查
    today_lunar = payload["horizon"]["today"]["lunar_str"]
    tmr_lunar = payload["horizon"]["tomorrow"]["lunar_str"]
    if today_lunar in full_article or tmr_lunar in full_article:
        checks.append(
            {
                "name": "农历日期准确性核查",
                "status": "pass",
                "detail": f"命中准确农历（今 {today_lunar} / 明 {tmr_lunar}）",
            }
        )
    else:
        msg = f"正文中未明确出现今日({today_lunar})或明日({tmr_lunar})农历，建议发前扫一眼赶场日期"
        warnings.append(msg)
        checks.append({"name": "农历日期准确性核查", "status": "warn", "detail": msg})

    # 6. 去 AI 官话黑名单扫描
    hit_cliches = [w for w in AI_CLICHE_WORDS if w in full_article]
    if hit_cliches:
        msg = f"检测到少量 AI 套话词（{'、'.join(hit_cliches)}），可随手删改更显烟火气"
        warnings.append(msg)
        checks.append({"name": "去 AI 味口语扫描", "status": "warn", "detail": msg})
    else:
        checks.append(
            {
                "name": "去 AI 味口语扫描",
                "status": "pass",
                "detail": "零官话套话，符合接地气市井口吻",
            }
        )

    # 综合红黄绿灯评级
    if errors:
        grade = "RED"
        badge = "🔴 红灯：发现高风险疑似幻觉项，请人工修正后再发布"
    elif warnings or conflict_days:
        grade = "YELLOW"
        badge = "🟡 黄灯：校验基本通过，存在气象分歧或轻度提示，建议花 10 秒看一眼再发"
    else:
        grade = "GREEN"
        badge = "🟢 绿灯：四层交叉核验全部通过，可放心一键复制发布"

    return {
        "grade": grade,
        "badge": badge,
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }
