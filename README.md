# 📡 来凤市井雷达（0 元 GitHub Actions 自动抓写排版系统）

以 **湖北恩施·来凤（联动湘西龙山）** 为起点的微信公众号自动化内容引擎，践行「后台 AI 化，前台微信化」理念：
- **每天 06:30（北京时间）自动运行**：农历赶场日历 + 精准乡镇天气（Open-Meteo 免费零 Key）+ 来凤政务动态 + 你的手机暗数据采风（GitHub Issues）→ AI 交叉推理写稿 → 自动渲染微信内联 HTML 排版 → 部署 **一键复制工作台** 到 GitHub Pages + 推送提醒到你的手机。
- **0 服务器费用**：完全运行在 GitHub Actions + GitHub Pages 免费额度上。
- **个人未认证号友好**：每天早上手机打开工作台链接，点一下「🟢 一键复制公众号排版正文」，直接粘贴进微信公众号编辑器即可，30 秒发布，同时附带「🟠 一键复制小助手个人号朋友圈文案」。

---

## 一、5 分钟上线部署指南

### 第 1 步：把本项目推送到你的 GitHub 仓库
1. 在 GitHub 上新建一个仓库（建议命名为 `laifeng-radar`，免费版使用 GitHub Pages 请设为 **Public**）。
2. 将本项目全部文件上传/推送到该仓库的 `main` 分支。

### 第 2 步：开启 GitHub Pages（获得免费在线工作台网址）
1. 进入你的仓库 → **Settings** → 左侧 **Pages**。
2. 在 **Build and deployment → Source** 下拉框中，选择 **GitHub Actions**。
3. 首次运行工作流后，你的专属一键复制工作台就会自动上线：`https://<你的GitHub用户名>.github.io/laifeng-radar/`。

### 第 3 步：配置大模型与推送提醒（GitHub Secrets）
进入仓库 → **Settings** → **Secrets and variables** → **Actions** → 点击 **New repository secret**：

| Secret 名称 | 是否必填 | 说明与推荐值 |
| :--- | :--- | :--- |
| `LLM_API_KEY` | 推荐填（不填也有兜底模式） | DeepSeek API Key（最便宜接地气）或通义千问/其他 OpenAI 兼容 Key |
| `LLM_BASE_URL` | 可选（默认 DeepSeek） | DeepSeek 填 `https://api.deepseek.com/v1`；通义千问填 `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| `LLM_MODEL` | 可选（默认 `deepseek-chat`） | DeepSeek 填 `deepseek-chat`；通义千问填 `qwen-plus` |
| `DINGTALK_WEBHOOK` | 可选 | 钉钉群机器人 Webhook（配了每天 06:30 自动推预览链接和朋友圈文案） |
| `FEISHU_WEBHOOK` | 可选 | 飞书群机器人 Webhook |
| `WECOM_WEBHOOK` | 可选 | 企业微信群机器人 Webhook |
| `SMTP_USER` / `SMTP_PASS` / `SMTP_TO` | 可选 | QQ 邮箱发信提醒（`SMTP_PASS` 填 QQ 邮箱授权码） |

### 第 4 步：立即手动试跑一次
1. 进入仓库顶部 **Actions** → 点击左侧 **📡 来凤市井雷达每日自动成稿**。
2. 点击右侧 **Run workflow** 按钮，等待约 40 秒。
3. 运行绿勾后，打开你的 GitHub Pages 网址，就能看到排版精美的文章和「一键复制」按钮！

---

## 二、每天如何花 3 分钟投喂“市井暗数据”？（核心护城河）

你平时逛早市、扫街拍招工纸条、或看到本地群里的靠谱师傅/降价消息时：
1. 打开你的 GitHub 仓库 → **Issues** → **New issue** → 选择 **📝 市井暗数据采风（招工/菜价/爆料）**。
2. 填两行字（或直接粘贴手机拍的招工纸条）提交。
3. 次日早上 06:30，系统会自动把所有新提交的暗数据写进当天公众号文章，并自动给该 Issue 留言归档关闭，绝不重复收录。

---

## 三、如何根据来凤本地实际微调日历与信息源

- **校准乡镇赶场尾数与学校月考日期**：直接编辑 [config/laifeng_calendar.json](config/laifeng_calendar.json)（在 GitHub 网页点铅笔图标即可在线改）。
- **新增公众号 RSS 或本地网页**：编辑 [config/sources.json](config/sources.json)。
- **以后升级个体户/企业认证号自动进草稿箱**：只需配置 `WECHAT_AUTO_DRAFT=true`、`WECHAT_APPID`、`WECHAT_APPSECRET`、`WECHAT_THUMB_MEDIA_ID`（配合固定 IP 出口即可无缝切换）。
