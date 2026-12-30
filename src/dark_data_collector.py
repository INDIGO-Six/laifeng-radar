"""暗数据采风箱采集模块：GitHub Issues 手机爆料 + 本地收件箱 + 分类时效自动淘汰 + 可信度分级。"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from pathlib import Path
from typing import Any

import requests

IMAGE_URL_RE = re.compile(
    r"!\[[^\]]*\]\((https?://[^)\s]+)\)|src=[\"'](https?://[^\"']+)[\"']"
)

# 不同类型暗数据的严格有效期（天）
CATEGORY_TTL_DAYS = {
    "菜价": 2,
    "行情": 2,
    "特产": 3,
    "停水": 3,
    "停电": 3,
    "修路": 5,
    "摆摊": 4,
    "学校": 5,
    "招工": 7,
    "转让": 7,
    "师傅": 14,
    "避坑": 14,
}


def _resolve_ttl_days(category: str, text: str) -> int:
    combined = f"{category} {text}"
    for kw, ttl in CATEGORY_TTL_DAYS.items():
        if kw in combined:
            return ttl
    return 5


def _parse_iso_date(date_str: str) -> dt.date | None:
    if not date_str:
        return None
    m = re.search(r"(20\d{2})-(\d{2})-(\d{2})", date_str)
    if not m:
        return None
    try:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _classify_trust(item: dict[str, Any]) -> str:
    """按是否有实拍图/核实标记划分可信度，提醒 AI 在文中准确措辞。"""
    images = item.get("images") or []
    content = f"{item.get('title', '')} {item.get('content', '')}"
    if item.get("verified") is True or len(images) > 0 or "实拍" in content or "实测" in content:
        return "已实拍/本人核实"
    return "爆料线索（文中须提醒老乡以现场或电话确认为准）"


def load_local_dark_inbox(inbox_path: Path) -> list[dict[str, Any]]:
    if not inbox_path.exists():
        return []
    try:
        with inbox_path.open("r", encoding="utf-8") as f:
            raw = json.load(f)
        items = raw.get("items", [])
        return [
            {
                "id": f"local-{idx}",
                "channel": "local_inbox",
                "category": item.get("category", "市井情报"),
                "title": item.get("title", ""),
                "content": item.get("content", ""),
                "source": item.get("source", "本地采风"),
                "date": item.get("date", ""),
                "images": item.get("images", []),
                "verified": item.get("verified", False),
            }
            for idx, item in enumerate(items)
            if item.get("content") or item.get("title")
        ]
    except Exception as exc:
        print(f"[dark_data] 读取本地暗数据失败: {exc}")
        return []


def fetch_github_issue_dark_data() -> list[dict[str, Any]]:
    """拉取带有 dark-data 标签且尚未归档的 Open Issues。"""
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not repo or not token:
        return []

    url = f"https://api.github.com/repos/{repo}/issues"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    params = {
        "state": "open",
        "labels": "dark-data",
        "per_page": 20,
        "sort": "created",
        "direction": "desc",
    }
    try:
        resp = requests.get(url, headers=headers, params=params, timeout=15)
        resp.raise_for_status()
        issues = resp.json()
        collected: list[dict[str, Any]] = []
        for iss in issues:
            if "pull_request" in iss:
                continue
            label_names = {lb.get("name", "") for lb in iss.get("labels", [])}
            if "archived" in label_names:
                continue

            body = iss.get("body") or ""
            images: list[str] = []
            for m in IMAGE_URL_RE.findall(body):
                img_url = m[0] or m[1]
                if img_url:
                    images.append(img_url)

            # 尝试提取 Issue Form 里的分类
            cat_match = re.search(r"###\s*情报分类\s*\n+([^\n#]+)", body)
            category = cat_match.group(1).strip() if cat_match else "手机采风爆料"

            collected.append(
                {
                    "id": f"gh-issue-{iss['number']}",
                    "issue_number": iss["number"],
                    "channel": "github_issue",
                    "category": category,
                    "title": iss.get("title", "").replace("[采风]", "").strip(),
                    "content": body.strip(),
                    "source": f"GitHub采风#{iss['number']}",
                    "date": (iss.get("created_at") or "")[:10],
                    "images": images,
                }
            )
        return collected
    except Exception as exc:
        print(f"[dark_data] 拉取 GitHub Issues 失败: {exc}")
        return []


def mark_issues_archived(items: list[dict[str, Any]], publish_date: str) -> None:
    """将本次已写进文章的 GitHub Issues 自动打上 archived 标签并关闭。"""
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    token = os.getenv("GITHUB_TOKEN", "").strip()
    if not repo or not token:
        return

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    for item in items:
        if item.get("channel") != "github_issue" or not item.get("issue_number"):
            continue
        num = item["issue_number"]
        try:
            requests.post(
                f"https://api.github.com/repos/{repo}/issues/{num}/comments",
                headers=headers,
                json={"body": f"✅ 本条市井暗数据已通过时效核验并收录进 **{publish_date}** 期《来凤市井雷达》推文。"},
                timeout=10,
            )
            requests.post(
                f"https://api.github.com/repos/{repo}/issues/{num}/labels",
                headers=headers,
                json={"labels": ["archived"]},
                timeout=10,
            )
            requests.patch(
                f"https://api.github.com/repos/{repo}/issues/{num}",
                headers=headers,
                json={"state": "closed"},
                timeout=10,
            )
        except Exception as exc:
            print(f"[dark_data] 归档 Issue #{num} 失败: {exc}")


def collect_all_dark_data(inbox_path: Path, base_date: dt.date) -> dict[str, Any]:
    """合并暗数据，执行按分类自动过期淘汰与可信度分级。"""
    raw_items = fetch_github_issue_dark_data() + load_local_dark_inbox(inbox_path)
    fresh_items: list[dict[str, Any]] = []
    expired_dropped = 0
    verified_count = 0

    for item in raw_items:
        ttl = _resolve_ttl_days(item.get("category", ""), item.get("content", ""))
        item_date = _parse_iso_date(item.get("date", ""))
        if item_date is not None:
            age_days = (base_date - item_date).days
            if age_days > ttl:
                expired_dropped += 1
                continue
        else:
            age_days = None

        trust_level = _classify_trust(item)
        if "已实拍" in trust_level:
            verified_count += 1

        item["age_days"] = age_days
        item["ttl_days"] = ttl
        item["trust_level"] = trust_level
        fresh_items.append(item)

    return {
        "items": fresh_items,
        "verification": {
            "kept_fresh_count": len(fresh_items),
            "verified_photo_count": verified_count,
            "expired_dropped_count": expired_dropped,
        },
    }
