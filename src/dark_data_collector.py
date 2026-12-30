"""暗数据采风箱采集模块：合并 GitHub Issues 手机爆料与本地 data/dark_inbox.json。"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import requests

IMAGE_URL_RE = re.compile(r"!\[[^\]]*\]\((https?://[^)\s]+)\)|src=[\"'](https?://[^\"']+)[\"']")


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
            }
            for idx, item in enumerate(items)
            if item.get("content") or item.get("title")
        ]
    except Exception as exc:
        print(f"[dark_data] 读取本地暗数据失败: {exc}")
        return []


def fetch_github_issue_dark_data() -> list[dict[str, Any]]:
    """拉取带有 dark-data 标签且尚未归档的 Open Issues（支持手机 GitHub App 直接提交）。"""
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
            # 跳过 PR 以及已打 archived 标签的条目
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

            collected.append(
                {
                    "id": f"gh-issue-{iss['number']}",
                    "issue_number": iss["number"],
                    "channel": "github_issue",
                    "category": "手机采风爆料",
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
    """将本次已写进文章的 GitHub Issues 自动打上 archived 标签并留言，避免次日重复收录。"""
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
            # 追加评论
            requests.post(
                f"https://api.github.com/repos/{repo}/issues/{num}/comments",
                headers=headers,
                json={"body": f"✅ 本条市井暗数据已自动收录进 **{publish_date}** 期《来凤市井雷达》推文。"},
                timeout=10,
            )
            # 添加 archived 标签并关闭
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


def collect_all_dark_data(inbox_path: Path) -> list[dict[str, Any]]:
    gh_items = fetch_github_issue_dark_data()
    local_items = load_local_dark_inbox(inbox_path)
    # 优先使用新鲜的 GitHub 手机采风；若今天有新手机采风，仍可保留非示例本地条
    return gh_items + local_items
