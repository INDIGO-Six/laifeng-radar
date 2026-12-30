"""公网资讯与本地政务公告采集模块（含超时降级保护）。"""

from __future__ import annotations

import json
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


def load_sources(config_path: Path) -> dict[str, Any]:
    with config_path.open("r", encoding="utf-8") as f:
        return json.load(f)


def fetch_rss_feed(feed_cfg: dict[str, Any], max_items: int = 8) -> list[dict[str, Any]]:
    url = (feed_cfg.get("url") or "").strip()
    if not url:
        return []
    try:
        parsed = feedparser.parse(url)
        items: list[dict[str, Any]] = []
        for entry in parsed.entries[:max_items]:
            items.append(
                {
                    "source": feed_cfg.get("name", "RSS源"),
                    "title": (entry.get("title") or "").strip(),
                    "summary": (entry.get("summary") or "")[:240].strip(),
                    "url": entry.get("link") or url,
                    "published": entry.get("published") or "",
                }
            )
        return items
    except Exception as exc:
        print(f"[web_collector] RSS 抓取失败({url}): {exc}")
        return []


def fetch_web_page_links(page_cfg: dict[str, Any], timeout: int = 12) -> list[dict[str, Any]]:
    """从地方政务或本地门户首页提取高相关度通知链接，失败时自动降级返回空列表。"""
    url = (page_cfg.get("url") or "").strip()
    if not url:
        return []
    keywords = page_cfg.get("keywords", [])
    max_items = int(page_cfg.get("max_items", 8))

    try:
        resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        soup = BeautifulSoup(resp.text, "html.parser")

        seen: set[str] = set()
        priority_hits: list[dict[str, Any]] = []
        general_hits: list[dict[str, Any]] = []

        for a_tag in soup.find_all("a", href=True):
            title = " ".join(a_tag.get_text(" ", strip=True).split())
            if len(title) < 8 or len(title) > 70:
                continue
            href = urljoin(url, a_tag["href"].strip())
            if not href.startswith("http") or title in seen:
                continue
            seen.add(title)

            record = {
                "source": page_cfg.get("name", "本地网页"),
                "title": title,
                "summary": "",
                "url": href,
                "published": "",
            }
            if keywords and any(kw in title for kw in keywords):
                priority_hits.append(record)
            else:
                general_hits.append(record)

        combined = priority_hits[:max_items]
        if len(combined) < max_items:
            combined.extend(general_hits[: max_items - len(combined)])
        return combined
    except Exception as exc:
        print(f"[web_collector] 网页抓取跳过({url}): {exc}")
        return []


def collect_public_news(config_path: Path) -> list[dict[str, Any]]:
    """聚合全部启用的 RSS 与本地网页公告。"""
    cfg = load_sources(config_path)
    results: list[dict[str, Any]] = []

    for feed_cfg in cfg.get("rss_feeds", []):
        if feed_cfg.get("enabled"):
            results.extend(fetch_rss_feed(feed_cfg))

    for page_cfg in cfg.get("web_pages", []):
        if page_cfg.get("enabled"):
            results.extend(fetch_web_page_links(page_cfg))

    return results
