"""AI 总编辑模块：将日历、天气、公网公告与市井暗数据交叉推理，生成接地气的来凤推文与朋友圈文案。"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

SYSTEM_PROMPT = """你是公众号【来凤市井雷达】（以湖北恩施来凤县为起点，辐射周边龙山双城）的总编辑。
你的核心理念是“后台 AI 化，前台微信化”——把 AI 藏在背后，只给来凤老乡、流动摊主、小店老板和宝妈提供能直接省钱、赚钱、少跑腿的实用情报。

【严苛写作要求】
1. 语气：像一个天天在来凤凤翔大道、中心菜市场溜达的热心本地老乡，说大白话、接地气、有烟火气。
2. 严禁 AI 腔：绝对禁止使用“总而言之、综上所述、不仅如此、值得一提的是、赋能、抓手、生态、助力、让我们拭目以待”等官话套话。
3. 核心亮点——交叉推理：必须把“赶场日历/学校节点/黄历好日子”与“未来 48 小时天气气温降雨”结合推理，给出摊主和小生意人具体到“该多备什么货、少备什么货、几点出摊/收摊”的实操建议。
4. 绝对真实防幻觉：严禁编造输入数据中不存在的手机号、具体停水路段或虚假菜价。如果某类暗数据标记为示例或为空，就在文中顺带号召老乡在后台/加小助手爆料领福利，绝不瞎编。
5. 结构清晰易读：多用短句、小标题（## / ###）、无序列表和 Markdown 表格，方便摊主在户外阳光下用手机 1 分钟扫完重点。

【输出格式要求】
必须严格返回一个合法 JSON 对象（不要用多余文字包裹），字段如下：
{
  "titles": ["备选标题1（直击痛点/利益，22字内）", "备选标题2（带地域+悬念/实用）", "备选标题3（接地气口语）"],
  "digest": "公众号摘要，60~100字，直接点出今天最值钱的信息",
  "markdown_body": "完整公众号正文（Markdown格式，不包含主标题，直接从开篇导语和二级标题开始，总字数 900~1500 字）",
  "moments_copy": "给【来凤小助手】个人微信号发朋友圈的口语化转发语，45~75字，像熟人聊天，末尾带👇",
  "cover_prompt": "用于生成 2.35:1 公众号头图的画面描述（中文）"
}
"""


def _extract_json_block(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def build_fallback_article(payload: dict[str, Any]) -> dict[str, Any]:
    """当未配置 LLM_API_KEY 或接口暂时不可用时，使用确定性规则引擎生成完整可用草稿。"""
    horizon = payload["horizon"]
    weather = payload["weather"]
    public_news = payload["public_news"]
    dark_data = payload["dark_data"]

    today = horizon["today"]
    tomorrow = horizon["tomorrow"]
    theme = horizon["today_theme"]

    # 提取县城天气
    county_weather = None
    for loc in weather.get("locations", []):
        if "翔凤镇" in loc["name"] and loc.get("ok"):
            county_weather = loc["days"]
            break

    tmr_weather_str = "天气数据待更新"
    tmr_signal = "建议出门前看一眼实时雷达图，带好雨具防晒。"
    if county_weather and len(county_weather) >= 2:
        w1 = county_weather[1]
        tmr_weather_str = f"{w1['weather']}，{w1['temp_min']}℃～{w1['temp_max']}℃，降水概率 {w1['rain_prob_pct']}%"
        tmr_signal = w1["stall_signal"]

    tmr_markets = [m["name"] for m in tomorrow.get("market_towns", [])]
    market_line = "、".join(tmr_markets) if tmr_markets else "县城各大农贸市场正常早市（乡镇无集中农历尾数大场）"

    lines: list[str] = [
        f"> 早上好，来凤的老乡！今天是 **{today['date']}（{today['weekday']} · 农历{today['lunar_str']}）**，本期栏目：**{theme['name']}**。",
        "",
        "## 一、明日赶场与摆摊天气雷达",
        "",
        f"- **明日日期**：{tomorrow['date']}（{tomorrow['weekday']} · 农历{tomorrow['lunar_str']}）",
        f"- **重点赶场乡镇**：{market_line}",
        f"- **县城明日天气**：{tmr_weather_str}",
        f"- **出摊备货建议**：{tmr_signal}",
        "",
    ]

    # 未来 3~7 天赶场与天气总表
    lines.append("### 近期全县赶场与天气速查表")
    lines.append("")
    lines.append("| 日期 | 农历 | 赶场乡镇 | 县城天气 / 气温 |")
    lines.append("| :--- | :--- | :--- | :--- |")
    weather_by_date = {d["date"]: d for d in (county_weather or [])}
    for day in horizon.get("schedule", []):
        m_names = "、".join(m["name"] for m in day.get("market_towns", [])) or "县城日常早夜市"
        wd = weather_by_date.get(day["date"])
        w_text = f"{wd['weather']} {wd['temp_min']}~{wd['temp_max']}℃" if wd else "待更新"
        lines.append(f"| {day['date'][5:]} {day['weekday']} | {day['lunar_str']} | {m_names} | {w_text} |")
    lines.append("")

    # 学校与黄历商机
    lines.append("## 二、校园人流与本地好日子提醒")
    lines.append("")
    has_special = False
    for day in horizon.get("schedule", [])[:3]:
        for ev in day.get("school_events", []):
            has_special = True
            lines.append(f"- **{day['date'][5:]} · {ev['school']}**：{ev['event']}。💡 {ev['stall_tip']}")
        if day.get("good_day_note"):
            has_special = True
            lines.append(f"- **{day['date'][5:]}（农历{day['lunar_str']}）**：{day['good_day_note']}")
    if not has_special:
        lines.append("- 近 3 天暂无额外标注的学校集中大考或节假日节点，建议紧盯早市（06:30-10:00）与傍晚接娃放学窗口。")
    lines.append("")

    # 暗数据板块
    lines.append("## 三、来凤市井活情报（早市菜价 / 招工 / 爆料）")
    lines.append("")
    if dark_data:
        for item in dark_data[:8]:
            cat = item.get("category", "情报")
            title = item.get("title", "本地动态")
            content = item.get("content", "").replace("\n", " ")
            lines.append(f"- **【{cat}】{title}**：{content}")
    else:
        lines.append("- 今日暂无新入库的街头爆料，欢迎老乡把店门口招工纸条、早市便宜菜发给我们，免费帮发！")
    lines.append("")

    # 公网公告板块
    lines.append("## 四、本地最新政务与便民动态")
    lines.append("")
    if public_news:
        for news in public_news[:6]:
            lines.append(f"- {news['title']}（来源：{news['source']}）")
    else:
        lines.append("- 暂未抓取到新的突发停水/停电/修路通告，出行前建议留意社区网格群最新消息。")
    lines.append("")

    lines.extend(
        [
            "---",
            "",
            "### 📢 实用小提示",
            "如果你在来凤开小店、摆摊，或者门口贴了招工/门面转让纸条，直接拍张照发给【来凤小助手】，我们免费帮你在下期汇总里发出去，顺带还能免费帮你用 AI 出几条朋友圈带货文案！",
        ]
    )

    short_market = tmr_markets[0] if tmr_markets else "来凤城区"
    return {
        "mode": "fallback_rule_engine",
        "titles": [
            f"明天{short_market}赶场！{tmr_weather_str.split('，')[0]}，摆摊老乡备货看这一篇",
            f"来凤每日雷达｜{tomorrow['date'][5:]}赶场天气+早市行情与城区招工速递",
            f"明天出门摆摊先看一眼！来凤及周边最新赶场表与天气提醒",
        ],
        "digest": f"明天农历{tomorrow['lunar_str']}，{market_line}；县城{tmr_weather_str}，附最新市井招工与早市行情。",
        "markdown_body": "\n".join(lines),
        "moments_copy": f"刚把明天的来凤赶场和天气整理好了，{short_market}那边{tmr_weather_str.split('，')[0]}，摆摊的老板看下备货提醒，顺带整理了几条城区招工和菜价👇",
        "cover_prompt": "清晨薄雾中的湖北恩施来凤县城早市集市，热气腾腾的早餐摊与新鲜蔬菜，温暖接地气的写实摄影风格，横版 2.35:1",
    }


def generate_daily_article(payload: dict[str, Any]) -> dict[str, Any]:
    """调用 OpenAI 兼容大模型生成文章；若未配置 Key 或请求失败则自动降级。"""
    api_key = (os.getenv("LLM_API_KEY") or "").strip()
    base_url = (os.getenv("LLM_BASE_URL") or "").strip().rstrip("/") or "https://api.deepseek.com/v1"
    model = (os.getenv("LLM_MODEL") or "").strip() or "deepseek-chat"

    if not api_key:
        print("[ai_editor] 未检测到 LLM_API_KEY，启用内置规则引擎兜底成稿。")
        return build_fallback_article(payload)

    user_prompt = (
        "请基于以下今日自动采集到的恩施来凤实时结构化情报，撰写今天的公众号推送文章与朋友圈转发文案：\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )

    try:
        resp = requests.post(
            f"{base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "temperature": 0.65,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
            },
            timeout=90,
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        parsed = _extract_json_block(content)

        # 基础字段校验
        if not parsed.get("markdown_body") or not parsed.get("titles"):
            raise ValueError("模型返回 JSON 缺少关键字段 titles 或 markdown_body")

        parsed["mode"] = f"llm:{model}"
        return parsed
    except Exception as exc:
        print(f"[ai_editor] 大模型调用失败({exc})，自动切换至规则引擎兜底成稿。")
        fallback = build_fallback_article(payload)
        fallback["fallback_reason"] = str(exc)
        return fallback
