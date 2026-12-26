# 进度日志

## 会话：2026-12-25

### 阶段 1：需求、样例与平台验证
- **状态：** complete
- 执行的操作：
  - 检查并拆解示例 HTML。
  - 比较搜索式 AI API、GitHub 框架扩展和自建流水线。
  - 查询并核验多个 GitHub 候选项目。
  - 实际请求验证港交所、巨潮、SEC 和 RSS 接口。
- 创建/修改的文件：
  - `task_plan.md`
  - `findings.md`
  - `progress.md`

### 阶段 2：项目结构与核心实现
- **状态：** complete
- 执行的操作：
  - 建立配置、时间窗口、HTTP、领域模型、规则、去重、报告构建和渲染结构。
- 创建/修改的文件：
  - `pharma_daily/models.py`
  - `pharma_daily/config.py`
  - `pharma_daily/http.py`
  - `pharma_daily/analysis/*`
  - `pharma_daily/rendering.py`
  - `pharma_daily/templates/*`

### 阶段 3：采集器与 AI 搜索适配层
- **状态：** complete
- 执行的操作：
  - 实现港交所、巨潮、SEC、PR Newswire、可选 Google News。
  - 实现 OpenAI 兼容的搜索发现和结构化抽取。
  - 实现 PDF 正文抽取和来源隔离。
- 创建/修改的文件：
  - `pharma_daily/connectors/*`
  - `pharma_daily/ai.py`
  - `pharma_daily/enrichment.py`

### 阶段 4：端到端运行与发布准备
- **状态：** complete
- 执行的操作：
  - 完成 CLI、缓存、通知、静态索引和报告校验。
  - 增加 Docker、GitHub Actions 和 systemd 配置。
- 创建/修改的文件：
  - `pharma_daily/pipeline.py`
  - `pharma_daily/cli.py`
  - `Dockerfile`
  - `.github/workflows/daily.yml`
  - `deploy/systemd/*`

### 阶段 5：测试与本地验收
- **状态：** complete
- 执行的操作：
  - 编写 18 项测试并全部通过。
  - 真实公开来源运行成功：2 条交易、3 条证据、4 个固定来源、0 个来源异常。
  - 连续两次运行的事件与来源哈希一致。
  - 完成桌面 1440px 和手机 390px 视口截图检查，页面无整体横向溢出。
  - 增加内置每日 daemon 调度、Docker daemon 覆盖配置、nginx/Caddy 静态站点配置和双版本 CI。
  - 验证 PEP 517 wheel 构建成功，模板和全部模块均进入 wheel。
- 创建/修改的文件：
  - `tests/*`
  - `output/2026-12-25/*`

### 阶段 6：GitHub 部署与公网验收
- **状态：** complete
- 执行的操作：
  - 完成 GitHub CLI 设备授权。
  - 从公开提交中排除用户示例，创建全新公开仓库并启用 Pages。
  - 配置 SEC 联系邮箱 Secret、Pages 地址和 Actions 开关。
  - 修复 GitHub Runner 上 SEC User-Agent 403。
  - CI 和 Daily Pharma Report 工作流均运行成功。
  - 通过公网页面完成桌面与手机浏览器验收。
  - 确认两个工作流均为 active，Pages 已强制 HTTPS。
- 部署结果：
  - 公开仓库：`https://github.com/ypl0117/pharma-daily-report`
  - 日报站点：`https://ypl0117.github.io/pharma-daily-report/`
  - 成功运行：CI `51794621987`，日报发布 `51794631565`
  - 当前提交：`b5e1124`

## 测试结果
| 测试 | 输入 | 预期结果 | 实际结果 | 状态 |
|------|------|---------|---------|------|
| 港交所公开查询 | 2026-12-24 至 2026-12-25 | 返回公告 JSON | 返回 626 条记录和标题关键词结果 | passed |
| 巨潮公开查询 | 授权，2026-12-24 至 2026-12-25 | 返回公告 JSON | 返回 6 条公告，含 PDF 路径 | passed |
| SEC 全文检索 | license agreement，8-K | 返回合法 JSON | 返回合法响应，当日命中 0 | passed |
| PR Newswire RSS | 全部新闻 RSS | 返回 RSS XML | 返回标准 RSS | passed |
| Google News RSS | 英文医药交易查询 | 返回 RSS XML | 返回多条候选；存在条款限制 | passed |
| 单元/集成测试 | `pytest` | 全部通过 | 18 passed | passed |
| 真实公开来源运行 | 2026-12-25，无 AI 密钥 | 生成有效日报 | 110 份文档、2 条交易、3 条证据、0 个失败 | passed |
| 幂等重放 | 连续运行两次 | 事件和来源一致 | 哈希均为 `438d3d...406dee` | passed |
| 桌面视口 | 1440×1000 | 无页面溢出 | 文档宽度等于视口 | passed |
| 手机视口 | 390×844 | 无页面溢出 | 文档宽度等于视口，表格容器内滚动 | passed |
| Wheel 构建 | PEP 517 隔离构建 | 生成可用 wheel | 生成 48KB wheel，含模块和模板 | passed |
| 调度边界 | 07:50 前/后计算报告日 | 前一日/当日 | 两个测试均通过 | passed |
| GitHub CI | 提交 `b5e1124` | 3.10/3.12 测试通过 | success | passed |
| GitHub Pages 发布 | 2026-12-25 | 公网更新 | success，来源异常 0 | passed |
| 公网桌面视口 | 1440×1000 | 200 且无溢出 | 200，page scrollWidth=1440 | passed |
| 公网手机视口 | 390×844 | 200 且无溢出 | 200，page scrollWidth=390 | passed |

## 错误日志
| 时间戳 | 错误 | 尝试次数 | 解决方案 |
|--------|------|---------|---------|
| 2026-12-25 | 当前目录无 Git 元数据 | 1 | 程序不强依赖 Git |
| 2026-12-25 | `uv` 不在环境中 | 1 | 使用 venv/pip 和 Docker |
| 2026-12-25 | `iso_datetime` 导入错误 | 1 | 从 models 导入 |
| 2026-12-25 | 去重资产代号比较类型错误 | 1 | 比较 UTC 时间戳 |
| 2026-12-25 | 行政许可证和泛合作误报 | 2 | 更新排除词与泛合作门槛 |
| 2026-12-25 | PDF 无关文本影响分类和阶段 | 2 | 限制分类文本，使用资产上下文抽取 |
| 2026-12-25 | 手机截图工具最小窗口宽度造成假溢出 | 1 | 改用 Playwright 真实 390px 视口验证 |
| 2026-12-25 | 私有仓库 Pages 返回 422 | 1 | 保留私有归档，创建全新公开仓库 |
| 2026-12-25 | GitHub Runner 访问 SEC 返回 403 | 1 | 将真实联系邮箱保存为 Secret 并构造合规 User-Agent |

## 五问重启检查
| 问题 | 答案 |
|------|------|
| 我在哪里？ | 阶段 6：GitHub 部署完成 |
| 我要去哪里？ | 交付可用版本；后续观察自动日更 |
| 目标是什么？ | 生成可稳定跨设备使用的自动医药交易日报程序 |
| 我学到了什么？ | 公开部署需同时处理 Git 历史、SEC User-Agent 和跨设备视口 |
| 我做了什么？ | 见上方记录 |

## 会话：2026-12-26

### 阶段 7：生产发布语义修复
- **状态：** blocked
- 执行的操作：
  - 增加 `gh-pages-history` 历史分支恢复与持久化。
  - 增加基于归档最大日期的 `latest.html` 刷新。
  - 增加采集来源质量模型和全失败发布门槛。
  - 增加外部定时检查与 `workflow_dispatch` 补触发命令。
  - 增加干净检出、跨日归档、反向补跑和全来源失败测试。
- 创建/修改的文件：
  - `pharma_daily/site_history.py`
  - `pharma_daily/quality.py`
  - `pharma_daily/trigger.py`
  - `pharma_daily/rendering.py`
  - `pharma_daily/pipeline.py`
  - `.github/workflows/daily.yml`
  - `tests/test_site_history.py`
  - `tests/test_quality.py`
  - `tests/test_trigger.py`
- 实际发布验收：
  - `51876403687`：首次生成 2026-12-25，并创建 `gh-pages-history`。
  - `51876846390`：恢复 2026-12-25，再生成 2026-12-26；分支和公网均保留两天。
  - 公网 `latest.html` 为 2026-12-26，`report.json` 质量状态为 `ok`。
  - 外部补触发检查在已有当天报告时正确返回“无需补触发”。
  - 增加 08:30 systemd 外部触发器配置；公网已有当天报告时跳过，缺失时补触发。
- 当前阻塞点：
  - 没有 VPS/云函数主机。
  - 没有具备 Actions 写权限的外部触发 Token。
  - GitHub schedule 本身无法提供每日必达保证。

## 测试结果
| 测试 | 输入 | 预期结果 | 实际结果 | 状态 |
|------|------|---------|---------|------|
| 全量测试 | `pytest` | 全部通过 | 30 passed | passed |
| 历史分支干净检出 | 本地 bare Git + 连续两天 | 两天报告共存 | 通过 | passed |
| 反向补跑 | 已有 12-26 后补跑 12-25 | latest 仍为 12-26 | 通过 | passed |
| 全来源失败 | 所有采集器失败 | 抛错且旧报告不变 | 通过 | passed |
| 质量状态 | 成功/部分/全失败/offline fixture | 正确分类 | 通过 | passed |
| 外部触发请求 | 模拟 workflow_dispatch | POST 路径、Token 和 payload 正确 | 通过 | passed |
| GitHub 实际历史恢复 | 两次 workflow_dispatch | 25、26 两天共存且 latest=26 | 公网与分支均验证通过 | passed |
| 外部触发器配置提交 CI | `d398c95` | 测试通过 | CI success | passed |
