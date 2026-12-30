"""多渠道每日成稿提醒模块（钉钉 / 飞书 / 企业微信 / QQ邮箱 SMTP，附带四层交叉核验状态）。"""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import smtplib
import time
import urllib.parse
from email.mime.text import MIMEText
from typing import Any

import requests


def _build_summary_markdown(
    publish_date: str,
    article: dict[str, Any],
    preview_url: str,
    fact_check: dict[str, Any] | None = None,
) -> str:
    titles = article.get("titles", [])
    titles_str = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(titles))
    moments = article.get("moments_copy", "")
    digest = article.get("digest", "")

    check_block = ""
    if fact_check:
        badge = fact_check.get("badge", "")
        short_lines = []
        icon_map = {"pass": "✅", "warn": "⚠️", "fail": "❌"}
        for chk in fact_check.get("checks", [])[:4]:
            short_lines.append(f"- {icon_map.get(chk['status'], '•')} {chk['name']}：{chk['detail']}")
        check_block = f"\n**🛡️ 交叉核验体检**：{badge}\n" + "\n".join(short_lines) + "\n"

    url_line = (
        f"\n👉 **打开工作台一键复制排版**：{preview_url}\n"
        if preview_url
        else "\n（请在 GitHub Pages 或仓库 docs/index.html 查看排版预览）\n"
    )
    return (
        f"### 📡 来凤市井雷达 · {publish_date} 已出稿\n"
        f"{url_line}"
        f"{check_block}\n"
        f"**备选标题：**\n{titles_str}\n\n"
        f"**文章摘要：**\n{digest}\n\n"
        f"**来凤小助手朋友圈文案：**\n> {moments}\n"
    )


def send_dingtalk(title: str, md_body: str) -> None:
    webhook = (os.getenv("DINGTALK_WEBHOOK") or "").strip()
    if not webhook:
        return
    secret = (os.getenv("DINGTALK_SECRET") or "").strip()
    url = webhook
    if secret:
        timestamp = str(round(time.time() * 1000))
        sign_str = f"{timestamp}\n{secret}".encode("utf-8")
        hmac_code = hmac.new(secret.encode("utf-8"), sign_str, digestmod=hashlib.sha256).digest()
        sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}timestamp={timestamp}&sign={sign}"

    resp = requests.post(
        url,
        json={"msgtype": "markdown", "markdown": {"title": title, "text": md_body}},
        timeout=15,
    )
    print(f"[notifier] 钉钉推送结果: {resp.status_code} | {resp.text}")


def send_feishu(title: str, md_body: str) -> None:
    webhook = (os.getenv("FEISHU_WEBHOOK") or "").strip()
    if not webhook:
        return
    resp = requests.post(
        webhook,
        json={"msg_type": "text", "content": {"text": f"{title}\n\n{md_body}"}},
        timeout=15,
    )
    print(f"[notifier] 飞书推送结果: {resp.status_code}")


def send_wecom(md_body: str) -> None:
    webhook = (os.getenv("WECOM_WEBHOOK") or "").strip()
    if not webhook:
        return
    resp = requests.post(
        webhook,
        json={"msgtype": "markdown", "markdown": {"content": md_body}},
        timeout=15,
    )
    print(f"[notifier] 企业微信推送结果: {resp.status_code}")


def send_email(title: str, md_body: str, wechat_html: str, preview_url: str) -> None:
    host = (os.getenv("SMTP_HOST") or "").strip() or "smtp.qq.com"
    port = int((os.getenv("SMTP_PORT") or "").strip() or "465")
    user = (os.getenv("SMTP_USER") or "").strip()
    pwd = (os.getenv("SMTP_PASS") or "").strip()
    to_addr = (os.getenv("SMTP_TO") or "").strip() or user
    if not (user and pwd and to_addr):
        return

    link_html = (
        f'<p><a href="{preview_url}" style="display:inline-block;padding:10px 18px;background:#198754;color:#fff;text-decoration:none;border-radius:6px;font-weight:bold;">打开在线工作台一键复制排版</a></p>'
        if preview_url
        else ""
    )
    html_mail = (
        f"<div>{link_html}<pre style='background:#f8f9fa;padding:12px;border-radius:6px;white-space:pre-wrap;font-family:sans-serif;'>{md_body}</pre>"
        f"<hr/><h3>正文排版预览（可直接全选复制粘贴进公众号）</h3>{wechat_html}</div>"
    )
    msg = MIMEText(html_mail, "html", "utf-8")
    msg["Subject"] = title
    msg["From"] = user
    msg["To"] = to_addr

    with smtplib.SMTP_SSL(host, port, timeout=20) as server:
        server.login(user, pwd)
        server.sendmail(user, [to_addr], msg.as_string())
    print(f"[notifier] 邮件已发送至 {to_addr}")


def notify_all(
    publish_date: str,
    article: dict[str, Any],
    wechat_html: str,
    fact_check: dict[str, Any] | None = None,
) -> None:
    preview_url = (os.getenv("PAGES_BASE_URL") or "").strip().rstrip("/")
    if not preview_url:
        repo = (os.getenv("GITHUB_REPOSITORY") or "").strip()
        if "/" in repo:
            owner, repo_name = repo.split("/", 1)
            preview_url = f"https://{owner}.github.io/{repo_name}/"

    title = f"来凤市井雷达 {publish_date} 已出稿：{article.get('titles', ['今日快报'])[0]}"
    md_body = _build_summary_markdown(publish_date, article, preview_url, fact_check=fact_check)

    for fn in (
        lambda: send_dingtalk(title, md_body),
        lambda: send_feishu(title, md_body),
        lambda: send_wecom(md_body),
        lambda: send_email(title, md_body, wechat_html, preview_url),
    ):
        try:
            fn()
        except Exception as exc:
            print(f"[notifier] 渠道推送异常（已跳过）: {exc}")
