"""公网资讯与本地政务公告采集模块：精准子栏目 + 发布日期时效过滤 + 详情页正文提取 + 跨源去重。"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import feedparser
import requests
from bs4 import BeautifulSoup

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
}

DATE_ISO_RE = re.compile(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})")
URL_DATE_RE = re.compile(r"/t(20\d{2})(\d{2})(\d{2})_")


def load_sources(config_path: Path) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _extract_date(text: str, url: str = "") -> dt.date | None:
    m = DATE_ISO_RE.search(text or "")
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            pass
    m2 = URL_DATE_RE.search(url or "")
    if m2:
        try:
            return dt.date(int(m2.group(1)), int(m2.group(2)), int(m2.group(3)))
        except ValueError:
            pass
    return None


def _fetch_detail_snippet(url: str, timeout: int = 10) -> tuple[str, dt.date | None]:
    """进入公告详情页抓取正文摘要前 320 字，并补充校验页面内的真实发布日期。"""
    try:
        resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()

        full_text = soup.get_text(" ", strip=True)
        detail_date = _extract_date(full_text[:600], url)

        paragraphs = []
        for p in soup.find_all("p"):
            txt = " ".join(p.get_text(" ", strip=True).split())
            if len(txt) < 12:
                continue
            if any(noise in txt for noise in ("当前位置", "版权所有", "主办单位", "ICP备", "公网安备", "网站标识码")):
                continue
            paragraphs.append(txt)
            if sum(len(x) for x in paragraphs) >= 340:
                break

        snippet = " ".join(paragraphs)[:320].strip()
        return snippet, detail_date
    except Exception:
        return "", None


def fetch_rss_feed(
    feed_cfg: dict[str, Any], base_date: dt.date
) -> tuple[list[dict[str, Any]], int]:
    url = (feed_cfg.get("url") or "").strip()
    if not url:
        return [], 0
    max_age = int(feed_cfg.get("max_age_days", 7))
    expired_cnt = 0
    try:
        parsed = feedparser.parse(url)
        items: list[dict[str, Any]] = []
        for entry in parsed.entries[:12]:
            pub_str = entry.get("published") or entry.get("updated") or ""
            pub_date = _extract_date(pub_str)
            age_days = (base_date - pub_date).days if pub_date else None
            if age_days is not None and (age_days > max_age or age_days < -1):
                expired_cnt += 1
                continue
            items.append(
                {
                    "source": feed_cfg.get("name", "RSS源"),
                    "title": (entry.get("title") or "").strip(),
                    "publish_date": pub_date.isoformat() if pub_date else "未知日期",
                    "age_days": age_days,
                    "snippet": re.sub(r"<[^>]+>", "", entry.get("summary") or "")[:280].strip(),
                    "url": entry.get("link") or url,
                    "date_verified": pub_date is not None,
                }
            )
        return items, expired_cnt
    except Exception as exc:
        print(f"[web_collector] RSS 抓取失败({url}): {exc}")
        return [], 0


def fetch_web_page_links(
    page_cfg: dict[str, Any], base_date: dt.date, timeout: int = 12
) -> tuple[list[dict[str, Any]], int, bool]:
    """抓取指定政务栏目列表，严格按发布日期过滤过期旧帖，并进详情页抓正文摘要。"""
    url = (page_cfg.get("url") or "").strip()
    if not url:
        return [], 0, False

    keywords = page_cfg.get("keywords", [])
    max_items = int(page_cfg.get("max_items", 6))
    max_age = int(page_cfg.get("max_age_days", 15))
    fetch_detail = bool(page_cfg.get("fetch_detail", True))

    expired_dropped = 0
    try:
        resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")

        candidates: list[dict[str, Any]] = []
        seen_urls: set[str] = set()

        # 优先按列表项 <li> 解析（能同时拿到标题和同行的发布日期）
        for container in soup.find_all(["li", "tr", "div"]):
            a_tag = container.find("a", href=True)
            if not a_tag:
                continue
            # 跳过包含大量子链接的布局容器
            if len(container.find_all("a")) > 3:
                continue
            title = " ".join(a_tag.get_text(" ", strip=True).split())
            if len(title) < 8 or len(title) > 75:
                continue
            href = urljoin(url, a_tag["href"].strip())
            if not href.startswith("http") or href in seen_urls:
                continue
            if any(skip in href for skip in ("javascript:", "mailto:", "#")):
                continue

            row_text = container.get_text(" ", strip=True)
            pub_date = _extract_date(row_text, href)
            if pub_date is None and "/xxgk/" not in href and not URL_DATE_RE.search(href):
                # 首页导航或无日期静态链接跳过，减少噪音
                continue

            seen_urls.add(href)
            if pub_date is not None:
                age_days = (base_date - pub_date).days
                if age_days > max_age or age_days < -1:
                    expired_dropped += 1
                    continue
            else:
                age_days = None

            is_priority = bool(keywords and any(kw in title for kw in keywords))
            candidates.append(
                {
                    "source": page_cfg.get("name", "本地网页"),
                    "title": title,
                    "url": href,
                    "publish_date": pub_date.isoformat() if pub_date else "待详情核实",
                    "age_days": age_days,
                    "date_verified": pub_date is not None,
                    "is_priority": is_priority,
                    "snippet": "",
                }
            )

        # 按“是否命中民生关键词 + 越新越优先”排序
        candidates.sort(
            key=lambda x: (
                0 if x["is_priority"] else 1,
                x["age_days"] if x["age_days"] is not None else 99,
            )
        )

        selected: list[dict[str, Any]] = []
        for item in candidates[: max_items + 3]:
            if fetch_detail:
                snippet, detail_date = _fetch_detail_snippet(item["url"])
                item["snippet"] = snippet
                if detail_date and not item["date_verified"]:
                    age_days = (base_date - detail_date).days
                    if age_days > max_age or age_days < -1:
                        expired_dropped += 1
                        continue
                    item["publish_date"] = detail_date.isoformat()
                    item["age_days"] = age_days
                    item["date_verified"] = True
            item.pop("is_priority", None)
            selected.append(item)
            if len(selected) >= max_items:
                break

        return selected, expired_dropped, True
    except Exception as exc:
        print(f"[web_collector] 网页抓取跳过({url}): {exc}")
        return [], expired_dropped, False


def collect_public_news(config_path: Path, base_date: dt.date) -> dict[str, Any]:
    """聚合全部启用的来凤子栏目与 RSS，执行日期核验、正文提取与跨栏目去重。"""
    cfg = load_sources(config_path)
    raw_items: list[dict[str, Any]] = []
    total_expired = 0
    checked_sources: list[str] = []
    failed_sources: list[str] = []

    for feed_cfg in cfg.get("rss_feeds", []):
        if feed_cfg.get("enabled"):
            items, exp = fetch_rss_feed(feed_cfg, base_date)
            raw_items.extend(items)
            total_expired += exp
            checked_sources.append(feed_cfg.get("name", "RSS"))

    for page_cfg in cfg.get("web_pages", []):
        if page_cfg.get("enabled"):
            items, exp, ok = fetch_web_page_links(page_cfg, base_date)
            raw_items.extend(items)
            total_expired += exp
            name = page_cfg.get("name", "本地网页")
            if ok:
                checked_sources.append(name)
            else:
                failed_sources.append(name)

    # 跨栏目按标题归一化去重
    deduped: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    for item in raw_items:
        norm = re.sub(r"\s+|[^\u4e00-\u9fa5a-zA-Z0-9]", "", item["title"])[:24]
        if norm in seen_titles:
            continue
        seen_titles.add(norm)
        deduped.append(item)

    # 按时间新旧排序
    deduped.sort(key=lambda x: x["age_days"] if x["age_days"] is not None else 99)

    return {
        "items": deduped[:10],
        "verification": {
            "checked_sources": checked_sources,
            "failed_sources": failed_sources,
            "kept_fresh_count": len(deduped[:10]),
            "expired_dropped_count": total_expired,
            "detail_extracted_count": sum(1 for x in deduped[:10] if x.get("snippet")),
        },
    }
