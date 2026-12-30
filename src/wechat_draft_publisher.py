"""预留模块：微信公众号官方草稿箱 API（仅限后续升级企业/个体户已认证主体后启用）。"""

from __future__ import annotations

import os
from typing import Any

import requests


def get_access_token(appid: str, appsecret: str) -> str:
    resp = requests.get(
        "https://api.weixin.qq.com/cgi-bin/token",
        params={
            "grant_type": "client_credential",
            "appid": appid,
            "secret": appsecret,
        },
        timeout=15,
    )
    resp.raise_for_status()
    data = resp.json()
    if "access_token" not in data:
        raise RuntimeError(f"获取 access_token 失败: {data}")
    return data["access_token"]


def try_push_wechat_draft(article: dict[str, Any], wechat_html: str) -> None:
    """
    个人未认证订阅号无 draft/add 接口权限，默认关闭。
    未来完成个体户/企业认证并具备固定出口 IP 后，设置：
      WECHAT_AUTO_DRAFT=true
      WECHAT_APPID=...
      WECHAT_APPSECRET=...
      WECHAT_THUMB_MEDIA_ID=... (已上传的默认封面图永久素材 ID)
    """
    if os.getenv("WECHAT_AUTO_DRAFT", "false").lower() != "true":
        return

    appid = os.getenv("WECHAT_APPID", "").strip()
    appsecret = os.getenv("WECHAT_APPSECRET", "").strip()
    thumb_media_id = os.getenv("WECHAT_THUMB_MEDIA_ID", "").strip()
    if not (appid and appsecret and thumb_media_id):
        print("[wechat_draft] 已开启 WECHAT_AUTO_DRAFT，但缺少 WECHAT_APPID / WECHAT_APPSECRET / WECHAT_THUMB_MEDIA_ID，已跳过。")
        return

    token = get_access_token(appid, appsecret)
    payload = {
        "articles": [
            {
                "title": article.get("titles", ["来凤市井雷达"])[0][:64],
                "author": "来凤市井雷达",
                "digest": article.get("digest", "")[:120],
                "content": wechat_html,
                "thumb_media_id": thumb_media_id,
                "need_open_comment": 1,
                "only_fans_can_comment": 0,
            }
        ]
    }
    resp = requests.post(
        f"https://api.weixin.qq.com/cgi-bin/draft/add?access_token={token}",
        data=requests.utils.json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        timeout=20,
    )
    print(f"[wechat_draft] 草稿箱提交响应: {resp.text}")
