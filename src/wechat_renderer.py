"""微信内联 HTML 排版渲染器 + 带四层交叉核验体检卡的 GitHub Pages 工作台生成器。"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import markdown
from bs4 import BeautifulSoup

WECHAT_STYLES = {
    "wrapper": (
        "font-family:-apple-system,BlinkMacSystemFont,'Helvetica Neue','PingFang SC','Microsoft YaHei',sans-serif;"
        "font-size:16px;line-height:1.85;color:#2c3e50;letter-spacing:0.4px;padding:4px 2px;"
    ),
    "h2": (
        "font-size:18px;font-weight:700;color:#0f5132;background:#eef8f2;"
        "border-left:4px solid #198754;padding:8px 12px;margin:24px 0 14px 0;"
        "border-radius:0 6px 6px 0;line-height:1.45;"
    ),
    "h3": (
        "font-size:16px;font-weight:700;color:#d9531e;margin:18px 0 10px 0;"
        "padding-left:8px;border-left:3px solid #f08c00;line-height:1.45;"
    ),
    "p": "margin:0 0 14px 0;font-size:16px;line-height:1.85;color:#2c3e50;",
    "blockquote": (
        "margin:14px 0 18px 0;padding:12px 14px;background:#fff8eb;"
        "border-left:4px solid #f59f00;border-radius:4px;color:#5c4316;font-size:15px;line-height:1.75;"
    ),
    "ul": "margin:0 0 16px 0;padding-left:20px;color:#2c3e50;",
    "ol": "margin:0 0 16px 0;padding-left:20px;color:#2c3e50;",
    "li": "margin:6px 0;font-size:15.5px;line-height:1.8;",
    "strong": "color:#c92a2a;font-weight:700;",
    "hr": "border:none;border-top:1px dashed #ced4da;margin:22px 0;",
    "table": (
        "width:100%;border-collapse:collapse;margin:14px 0 18px 0;font-size:14px;"
        "border:1px solid #dee2e6;"
    ),
    "th": (
        "background:#0f5132;color:#ffffff;font-weight:700;padding:8px 6px;"
        "text-align:left;border:1px solid #0f5132;"
    ),
    "td": "padding:8px 6px;border:1px solid #dee2e6;color:#2c3e50;vertical-align:top;",
}

FOOTER_CARD_HTML = """
<section style="margin:24px 0 8px 0;padding:14px 16px;background:#f8f9fa;border:1px solid #d3e5db;border-radius:8px;">
  <p style="margin:0 0 6px 0;font-size:15px;font-weight:700;color:#0f5132;">📍 来凤市井雷达 · 免费便民共创</p>
  <p style="margin:0;font-size:14px;line-height:1.75;color:#495057;">
    觉得有用请点个<strong>「赞」</strong>和<strong>「在看」</strong>，转发给身边的摊主或家人！<br/>
    有招工转让、早市便宜菜、或想免费体验<strong>拍照生成朋友圈文案 / 大白话看体检单</strong>，欢迎在公众号后台留言或添加【来凤小助手】微信。
  </p>
</section>
"""


def render_wechat_html(md_text: str) -> str:
    raw_html = markdown.markdown(
        md_text,
        extensions=["tables", "nl2br", "sane_lists"],
    )
    soup = BeautifulSoup(raw_html, "html.parser")

    for tag_name, style in WECHAT_STYLES.items():
        if tag_name == "wrapper":
            continue
        for tag in soup.find_all(tag_name):
            tag["style"] = style

    for tbody in soup.find_all("tbody"):
        for idx, tr in enumerate(tbody.find_all("tr")):
            if idx % 2 == 1:
                tr["style"] = "background:#f8fbf9;"

    return f'<section style="{WECHAT_STYLES["wrapper"]}">{str(soup)}{FOOTER_CARD_HTML}</section>'


def _render_fact_check_panel(fact_check: dict[str, Any] | None) -> str:
    if not fact_check:
        return ""
    grade = fact_check.get("grade", "YELLOW")
    badge = html.escape(fact_check.get("badge", "已完成基础核验"))
    bg_map = {"GREEN": "#e6fcf5", "YELLOW": "#fff9db", "RED": "#fff5f5"}
    bd_map = {"GREEN": "#63e6be", "YELLOW": "#ffd43b", "RED": "#ffa8a8"}
    fg_map = {"GREEN": "#087f5b", "YELLOW": "#7c5c00", "RED": "#c92a2a"}

    rows = []
    icon_map = {"pass": "✅", "warn": "⚠️", "fail": "❌"}
    for chk in fact_check.get("checks", []):
        ic = icon_map.get(chk.get("status", "warn"), "•")
        rows.append(
            f'<li><strong>{ic} {html.escape(chk["name"])}</strong>：{html.escape(chk["detail"])}</li>'
        )

    return f"""
    <div style="background:{bg_map.get(grade, '#fff9db')};border:1px solid {bd_map.get(grade, '#ffd43b')};
                border-radius:10px;padding:12px 14px;margin-bottom:14px;">
      <div style="font-size:14px;font-weight:700;color:{fg_map.get(grade, '#7c5c00')};margin-bottom:8px;">
        🛡️ {badge}
      </div>
      <ul style="margin:0;padding-left:18px;font-size:12.5px;line-height:1.7;color:#343a40;">
        {''.join(rows)}
      </ul>
    </div>
    """


def build_workbench_page(
    publish_date: str,
    article: dict[str, Any],
    wechat_html: str,
    archive_list: list[dict[str, Any]],
    fact_check: dict[str, Any] | None = None,
    is_archive_page: bool = False,
) -> str:
    titles = article.get("titles", ["来凤市井雷达今日快报"])
    digest = article.get("digest", "")
    moments = article.get("moments_copy", "")
    cover_prompt = article.get("cover_prompt", "")
    mode = article.get("mode", "unknown")

    titles_buttons = []
    for idx, t in enumerate(titles):
        escaped_t = html.escape(t)
        titles_buttons.append(
            f'<button class="title-chip" onclick="copyPlainText({json.dumps(t, ensure_ascii=False)}, this)">'
            f'<span class="badge">备选 {idx + 1}</span> {escaped_t}</button>'
        )

    prefix = "../" if is_archive_page else ""
    archive_links = []
    for item in archive_list[:14]:
        d = item["date"]
        t = html.escape(item["title"])
        href = f"{prefix}archive/{d}.html"
        archive_links.append(f'<li><a href="{href}"><strong>{d}</strong> · {t}</a></li>')

    back_home = '<a class="back-link" href="../index.html">← 返回最新一期</a>' if is_archive_page else ""
    fact_panel_html = _render_fact_check_panel(fact_check)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(publish_date)} · 来凤市井雷达工作台</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0; padding: 16px; background: #f2f5f3;
      font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif;
      color: #1f2d3d;
    }}
    .container {{ max-width: 980px; margin: 0 auto; display: grid; grid-template-columns: 1fr; gap: 18px; }}
    @media (min-width: 840px) {{ .container {{ grid-template-columns: 370px 1fr; align-items: start; }} }}
    .card {{
      background: #ffffff; border-radius: 12px; padding: 18px;
      box-shadow: 0 2px 12px rgba(15, 81, 50, 0.08);
    }}
    .header {{ margin-bottom: 14px; }}
    .header h1 {{ margin: 0 0 6px 0; font-size: 20px; color: #0f5132; }}
    .meta {{ font-size: 13px; color: #6c757d; }}
    .back-link {{ display: inline-block; margin-bottom: 10px; color: #0f5132; text-decoration: none; font-size: 14px; }}
    .btn-primary {{
      width: 100%; border: none; border-radius: 8px; padding: 13px 16px;
      font-size: 16px; font-weight: 700; color: #fff; background: #198754;
      cursor: pointer; margin-bottom: 10px; transition: opacity .15s;
    }}
    .btn-primary:hover {{ opacity: 0.92; }}
    .btn-orange {{ background: #e8590c; }}
    .btn-gray {{ background: #495057; font-size: 14px; padding: 10px 14px; }}
    .section-label {{ font-size: 13px; font-weight: 700; color: #495057; margin: 14px 0 8px 0; }}
    .title-chip {{
      width: 100%; text-align: left; background: #f8fbf9; border: 1px solid #cfe3d8;
      border-radius: 8px; padding: 10px 12px; margin-bottom: 8px; font-size: 14px;
      color: #1f2d3d; cursor: pointer; line-height: 1.5;
    }}
    .title-chip:hover {{ background: #e8f5ee; }}
    .badge {{
      display: inline-block; background: #0f5132; color: #fff; font-size: 11px;
      padding: 1px 6px; border-radius: 4px; margin-right: 6px;
    }}
    .box {{
      background: #fff9db; border: 1px solid #ffe066; border-radius: 8px;
      padding: 10px 12px; font-size: 14px; line-height: 1.65; color: #493800;
      margin-bottom: 10px; white-space: pre-wrap;
    }}
    .phone-frame {{
      max-width: 480px; margin: 0 auto; background: #fff; border: 1px solid #e9ecef;
      border-radius: 14px; padding: 18px 16px;
    }}
    .phone-title {{ font-size: 20px; font-weight: 700; line-height: 1.4; margin: 0 0 8px 0; color: #111; }}
    .phone-sub {{ font-size: 13px; color: #868e96; margin-bottom: 16px; }}
    .archive-list {{ padding-left: 18px; margin: 0; font-size: 13.5px; line-height: 1.9; }}
    .archive-list a {{ color: #0f5132; text-decoration: none; }}
    .toast {{
      position: fixed; bottom: 24px; left: 50%; transform: translateX(-50%);
      background: rgba(15, 81, 50, 0.95); color: #fff; padding: 10px 20px;
      border-radius: 99px; font-size: 14px; opacity: 0; pointer-events: none;
      transition: opacity .25s; z-index: 999;
    }}
    .toast.show {{ opacity: 1; }}
  </style>
</head>
<body>
  <div class="container">
    <aside class="card">
      {back_home}
      <div class="header">
        <h1>📡 来凤市井雷达</h1>
        <div class="meta">日期：{html.escape(publish_date)} · 引擎：{html.escape(mode)}</div>
      </div>

      {fact_panel_html}

      <button class="btn-primary" onclick="copyWechatRichText()">🟢 一键复制公众号排版正文</button>
      <button class="btn-primary btn-orange" onclick="copyPlainText({json.dumps(moments, ensure_ascii=False)})">🟠 一键复制小助手朋友圈文案</button>
      <button class="btn-primary btn-gray" onclick="copyPlainText({json.dumps(digest, ensure_ascii=False)})">📋 复制文章摘要</button>

      <div class="section-label">🔵 备选标题（点哪条复制哪条）</div>
      {''.join(titles_buttons)}

      <div class="section-label">💬 个人号「来凤小助手」朋友圈转发语</div>
      <div class="box">{html.escape(moments)}</div>

      <div class="section-label">🎨 封面图画面灵感（2.35:1）</div>
      <div class="box" style="background:#f1f3f5;border-color:#dee2e6;color:#495057;">{html.escape(cover_prompt)}</div>

      <div class="section-label">📚 近期归档</div>
      <ul class="archive-list">{''.join(archive_links)}</ul>
    </aside>

    <main class="card">
      <div class="phone-frame">
        <h2 class="phone-title">{html.escape(titles[0])}</h2>
        <div class="phone-sub">来凤市井雷达 · {html.escape(publish_date)}</div>
        <div id="wechat-article-content">{wechat_html}</div>
      </div>
    </main>
  </div>

  <div id="toast" class="toast">已复制到剪贴板</div>

  <script>
    function showToast(msg) {{
      const t = document.getElementById('toast');
      t.textContent = msg;
      t.classList.add('show');
      setTimeout(() => t.classList.remove('show'), 2200);
    }}

    async function copyPlainText(text) {{
      try {{
        await navigator.clipboard.writeText(text);
        showToast('✅ 已复制文本，直接去微信粘贴即可');
      }} catch (e) {{
        const ta = document.createElement('textarea');
        ta.value = text;
        document.body.appendChild(ta);
        ta.select();
        document.execCommand('copy');
        document.body.removeChild(ta);
        showToast('✅ 已复制文本');
      }}
    }}

    async function copyWechatRichText() {{
      const node = document.getElementById('wechat-article-content');
      const htmlStr = node.innerHTML;
      const plainStr = node.innerText;
      try {{
        if (navigator.clipboard && window.ClipboardItem) {{
          const blobHtml = new Blob([htmlStr], {{ type: 'text/html' }});
          const blobText = new Blob([plainStr], {{ type: 'text/plain' }});
          await navigator.clipboard.write([new ClipboardItem({{ 'text/html': blobHtml, 'text/plain': blobText }})]);
          showToast('✅ 已复制带排版正文！请直接粘贴到微信公众号编辑器');
          return;
        }}
      }} catch (e) {{}}
      const range = document.createRange();
      range.selectNodeContents(node);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      document.execCommand('copy');
      sel.removeAllRanges();
      showToast('✅ 已复制带排版正文！请直接粘贴到微信公众号编辑器');
    }}
  </script>
</body>
</html>
"""


def publish_static_site(
    docs_dir: Path,
    publish_date: str,
    article: dict[str, Any],
    fact_check: dict[str, Any] | None = None,
) -> dict[str, Any]:
    docs_dir.mkdir(parents=True, exist_ok=True)
    archive_dir = docs_dir / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)

    wechat_html = render_wechat_html(article["markdown_body"])

    index_json_path = docs_dir / "archive.json"
    archive_list: list[dict[str, Any]] = []
    if index_json_path.exists():
        try:
            archive_list = json.loads(index_json_path.read_text(encoding="utf-8"))
        except Exception:
            archive_list = []

    main_title = article.get("titles", ["来凤市井雷达"])[0]
    archive_list = [item for item in archive_list if item.get("date") != publish_date]
    archive_list.insert(
        0,
        {
            "date": publish_date,
            "title": main_title,
            "digest": article.get("digest", ""),
            "grade": (fact_check or {}).get("grade", ""),
        },
    )
    archive_list = archive_list[:60]
    index_json_path.write_text(
        json.dumps(archive_list, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    index_html = build_workbench_page(
        publish_date, article, wechat_html, archive_list, fact_check=fact_check, is_archive_page=False
    )
    archive_html = build_workbench_page(
        publish_date, article, wechat_html, archive_list, fact_check=fact_check, is_archive_page=True
    )

    (docs_dir / "index.html").write_text(index_html, encoding="utf-8")
    (archive_dir / f"{publish_date}.html").write_text(archive_html, encoding="utf-8")
    (docs_dir / "latest.json").write_text(
        json.dumps(
            {
                "date": publish_date,
                **article,
                "fact_check": fact_check,
                "wechat_html": wechat_html,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    return {
        "wechat_html": wechat_html,
        "index_path": str(docs_dir / "index.html"),
        "archive_path": str(archive_dir / f"{publish_date}.html"),
    }
