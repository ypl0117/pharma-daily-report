# 医药交易自动日报

一个可扩展、可回放、可在不同设备查看的医药交易日报程序。它从公开监管披露、公司/新闻 RSS 和可选的搜索式 AI API 收集信息，按治疗性药物资产范围筛选、去重和核验，生成 JSON、HTML 归档与历史索引。

## 当前能力

- 数据窗口：每天 07:50（`Asia/Shanghai`）向前 24 小时。
- 一手来源：港交所披露易、巨潮资讯、SEC EDGAR。
- 补充来源：PR Newswire RSS；Google News RSS 默认关闭，仅在符合其使用条件时启用。
- 可选 AI 搜索：兼容 `/chat/completions` 的搜索增强模型；未配置时自动降级到固定来源。
- 正文抽取：对已命中的港交所/巨潮 PDF 读取前 6 页，提取资产代号、金额、适应症和交易阶段。
- 规则层：治疗性药物范围、明确排除项、繁简归一化、跨来源去重、一手来源优先。
- 输出：`report.json`、自包含 HTML、`latest.html`、历史 `index.html`。
- 历史保护：完整站点保存到独立的 `gh-pages-history` 分支，每次运行先恢复再更新，不会因干净检出覆盖旧日报。
- 发布门槛：所有采集来源失败时整轮失败，不覆盖上一份正常站点；部分来源失败会标记为 `partial`。
- 稳定性：请求重试、域名限速、响应缓存、来源独立失败、来源健康列表、费用/密钥不落盘。

## 快速运行

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
cp .env.example .env
.venv/bin/python -m pharma_daily run --skip-ai --skip-notify
```

需要忽略本地响应缓存、强制重新请求来源时，增加 `--refresh-cache`。

生成结果：

```text
output/
├── index.html
├── latest.html
└── 2026-12-25/
    ├── report.json
    └── 医药交易日报-20261225.html
```

离线回放不访问网络：

```bash
.venv/bin/python -m pharma_daily run \
  --date 2026-12-25 \
  --offline \
  --fixture tests/fixtures/documents.json \
  --skip-notify
```

运行测试：

```bash
.venv/bin/pytest
```

## 搜索式 AI API

程序只要求供应商提供 OpenAI 兼容的 `POST /chat/completions` 接口，并且模型本身支持联网搜索。配置方式：

```dotenv
AI_SEARCH_ENABLED=1
AI_SEARCH_BASE_URL=https://provider.example/v1
AI_SEARCH_API_KEY=replace-me
AI_SEARCH_MODEL=replace-me
```

AI 只承担两个角色：

1. 发现公开交易候选并返回原始 URL。
2. 对已采集文档整理交易字段和证据短句。

程序仍会执行本地范围筛选、来源健康检查、繁简归一化、去重和证据链接校验。模型输出不会直接替代原始来源。

## 跨设备部署

### 方案一：GitHub Actions + Pages

1. 将项目推送到 GitHub 仓库。
2. 在仓库 `Settings > Pages` 中选择 `GitHub Actions` 作为来源。
3. 设置 `Actions > Variables`：
   - `PUBLIC_REPORT_BASE_URL`：Pages 地址，例如 `https://name.github.io/repo`。
   - 可选：`AI_SEARCH_ENABLED=1`、`GOOGLE_NEWS_ENABLED=1`、`NOTIFY_FORMAT`。
4. 设置 `Actions > Secrets`：
   - `CONTACT_EMAIL`：SEC 要求的真实联系邮箱，只用于合规 User-Agent。
   - `AI_SEARCH_BASE_URL`、`AI_SEARCH_API_KEY`、`AI_SEARCH_MODEL`
   - 可选：`NOTIFY_WEBHOOK_URL`
5. 手动运行一次 `Daily Pharma Report`，以后每天 08:15（中国标准时间）尝试自动运行；数据窗口仍截至 07:50。

所有设备访问 `PUBLIC_REPORT_BASE_URL/index.html` 即可查看历史日报。

日报工作流会先把 `gh-pages-history` 分支中的完整站点恢复到 `output/`，生成当天日报后再同步完整站点。`latest.html` 始终指向归档中的最新日期；补跑旧日期不会覆盖或倒退最新入口。

### 定时可靠性

GitHub `schedule` 是尽力调度，可能延迟或漏触发。08:15 的 GitHub 定时任务作为默认入口，重要日期可使用外部 cron、云函数或常驻服务器补触发：

```bash
GITHUB_TRIGGER_TOKEN=... \
PUBLIC_REPORT_BASE_URL=https://ypl0117.github.io/pharma-daily-report \
.venv/bin/python -m pharma_daily trigger-github \
  --repository ypl0117/pharma-daily-report
```

该命令先检查公网当天日报；存在则跳过，缺失时才调用 GitHub `workflow_dispatch`。Token 使用仅限该仓库的 fine-grained PAT，权限只需要 `Actions: write` 和 `Metadata: read`。

常驻服务器也可以使用仓库自带的外部触发器：

```bash
sudo cp deploy/systemd/github-trigger.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now github-trigger.timer
```

它会在每天 08:30 检查公网当天报告；若 08:15 的 GitHub schedule 已成功，则跳过，否则自动补触发。

只能发送 HTTP 请求的外部调度器可以直接调用 GitHub API：

```http
POST https://api.github.com/repos/ypl0117/pharma-daily-report/actions/workflows/daily.yml/dispatches
Authorization: Bearer <fine-grained-token>
Accept: application/vnd.github+json
Content-Type: application/json

{"ref":"main","inputs":{"report_date":""}}
```

### 方案二：VPS + Docker + systemd

```bash
cp -r . /opt/pharma-daily
cd /opt/pharma-daily
cp .env.example .env
docker compose build
docker compose run --rm pharma-daily run --skip-notify
```

常驻运行二选一：

```bash
# 方式 A：容器内置每日调度器，适合追求简单稳定的单机部署
docker compose -f docker-compose.yml -f docker-compose.daemon.yml up -d
```

```bash
# 方式 B：使用 systemd 每天调用一次容器
sudo cp deploy/systemd/pharma-daily.* /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pharma-daily.timer
```

不要同时启用两种调度方式。站点发布可使用 `deploy/Caddyfile` 或 `deploy/nginx.conf`，两者都指向 `/opt/pharma-daily/output`。

```bash
# Caddy 示例：设置域名后自动提供 HTTPS
REPORT_DOMAIN=report.example.com caddy run --config deploy/Caddyfile
```

不使用 Docker 时，可直接运行内置调度器：

```bash
.venv/bin/python -m pharma_daily daemon --run-now
```

把 `output/` 交给 nginx、Caddy 或对象存储静态站点托管即可跨设备访问。香港或新加坡 VPS 通常对港交所、境内公告和海外源的综合网络稳定性较好。

### 通知

配置 `NOTIFY_WEBHOOK_URL` 后，程序会发送简要摘要和日报链接。`NOTIFY_FORMAT=feishu` 使用飞书文本卡片格式；`NOTIFY_FORMAT=generic` 发送通用 JSON。

## 配置

主要配置位于 [config/settings.json](config/settings.json)：

- `report`：标题、时区、结算时间和范围说明。
- `filters`：交易词、资产词、排除词、泛化合作词和一手来源类型。
- `quality.min_successful_sources`：至少需要多少个采集来源成功才允许发布。
- `sources.hkex`：标题查询词、语言和行数。
- `sources.cninfo`：市场列、公告关键词和分页大小。
- `sources.sec`：表单类型和全文查询词。
- `sources.ai_search`：OpenAI 兼容接口设置。
- `http`：超时、重试、退避和单域名请求间隔。

密钥只能放在环境变量或平台 Secret 中，不能写入配置文件。

GitHub 上每次提交还会运行 `.github/workflows/ci.yml`，在 Python 3.10 和 3.12 下执行测试、编译和离线流水线检查。

## 扩展信源

新增信源时，只需要：

1. 在 `pharma_daily/connectors/` 新建采集器并实现 `fetch(window_start, window_end)`。
2. 将结果转换为 `Document`，返回 `ConnectorResult` 和 `SourceStatus`。
3. 在 `pipeline.py` 注册采集器。
4. 为解析结果添加固定 fixture 测试。

不要在采集器里直接写 HTML 或交易分类，这些逻辑分别由分析层和模板层负责。

## 已知边界

- 免费来源不能保证覆盖无公告、无通稿的私募交易。
- 扫描版 PDF 无法可靠抽取文字；此类记录仍保留原始链接并标记“待核验”。
- 未启用搜索式 AI 时，固定来源仍是主流程，召回率低于多供应商搜索方案。
- Google News RSS 默认关闭，因为其公开 feed 条款限制为个人非商业使用。
- 当前 HTML 是集中生成的权威版本；浏览器内人工修改不会跨设备同步。
- 自动结果用于情报筛选，不替代原始公告和法律、财务尽调。
