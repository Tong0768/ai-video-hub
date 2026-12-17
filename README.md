# AI Video Hub · AI 视频技术情报库

个人研究用的静态网站。无数据库、无付费 API、无依赖安装。初始数据日期：2026-12-17。

## 本地打开

直接双击 `docs/index.html`，无需服务器。离线复制时请保留整个 `docs` 目录，包括配图。修改数据后，在项目目录运行 `python3 scripts/build.py`，再刷新网页。

运行 `python3 -m unittest discover -s tests -v` 可离线检查数据、监测状态切换和网页构建。测试使用临时目录，不会覆盖正式监测记录。

## 部署到 GitHub

1. 在 GitHub 新建 `ai-video-hub` 仓库，将本目录全部文件提交到 `main` 分支（包括隐藏的 `.github` 目录）。
2. Settings → Pages → Build and deployment → Source 选择 GitHub Actions。确保仓库允许 Actions，工作流有内容写入和 Pages 权限；分支保护不能阻止监测记录提交。
3. 在 Actions 页面运行 `Monitor and publish AI Video Hub`。部署成功后，Pages 设置页会显示网站链接。公开仓库可使用免费 Pages；私有仓库的可用性取决于账号套餐。公开前不要放私人信息、密钥或未授权素材。
4. 每天 UTC 01:20（北京时间 09:20，东京 10:20）计划检查；GitHub 可能延迟执行，闲置仓库的计划任务可能暂停。网络限制也可能导致部分检查失败。

### 验证更新

- 推送到 `main` 会运行测试、重新构建并部署，不抓取外部来源。手动运行时选择 `main`，与定时检查一样会先测试、监测，再构建并回写监测记录和网页。工作流使用自带的 `GITHUB_TOKEN`，无需添加个人密钥。
- 在 Actions 查看触发方式和两个任务 `build`、`deploy` 的结果。首次手动运行后，核对网站「动态更新」的检查时间和各来源状态。抓取失败会显示警告并保留上次成功的指纹，部署成功仍可能有个别来源检查失败。
- 到下一个计划时间后，确认出现由 `schedule` 触发的成功记录，再核对线上时间。手动运行成功只能证明执行步骤可用。监测会产生自动提交，本地编辑前先用 `git pull --ff-only` 同步。

## 如何更新内容

- `data/knowledge.json`：唯一正式知识数据源。包含模型、工具、赛道、方法、学习计划、日志与监测链接。
- `data/monitor.json`：自动监测状态与变动历史，不是核实后的知识。
- `src/template.html`：界面；一般更新不需要改它。
- `docs/assets/tracks/`：赛道示意图，使用内置 imagegen 生成并压缩为 800 × 450 WebP。赛道的 `cover` 对应不带扩展名的文件名，`coverAlt` 描述画面。未设置 `cover` 时显示原文字卡片。
- `scripts/build.py`：从数据生成可离线打开的 `docs/index.html`。
- `scripts/check_sources.py`：检查来源页面的可见文本指纹。首次运行只建立基线，后续差异标记为待审核；不会自动改价格、排名、版本。网页布局、动态文本、访问限制可能产生误报或漏报。

在 Codex 中打开这个目录，可以直接给下面的任务：

> 检查 data/monitor.json 的待核实变化以及 data/knowledge.json 中的官方来源。联网核实新模型、价格、功能、区域可用性。仅对有可靠证据的事实更新 knowledge.json，保留来源、报价渠道、单位、分辨率及核实日期；未知价格设为 null。更新 updated 和 logs；已审核监测条目才将对应 pending 设为 false。不要重构页面。运行 python3 scripts/build.py 并检查模型筛选、成本计算器与更新页。展示改动摘要，由我审核后提交。

也可本地运行 `python3 scripts/check_sources.py` 再 `python3 scripts/build.py`。第一次监测没有历史基线。来源 URL 需人工审核，勿添加私有地址或需要登录的链接。

## 事实与预算

API 报价来自对应计费渠道，不代表厂商消费端会员价。未核价模型明确标注待补充，工具索引也不是逐项功能实测。所有赛道预算均为规划估算。成本公式未纳入输入视频、最小计费、人工等费用。汇率 7 为预算假设，可自行调整。

## 初期原则

先产出视频并实测，再扩展功能。不增加用户系统、数据库、付费接口、自动发视频功能。监测仅发现变化，知识发布由人审核。学习勾选仅保存在当前浏览器。
