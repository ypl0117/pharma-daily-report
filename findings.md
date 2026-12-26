# 发现与决策

## 需求
- 模仿现有医药交易日报的结构和视觉风格。
- 自动联网发现医药交易，生成每日 HTML 日报。
- 结果要在不同设备稳定查看，不依赖某台个人电脑持续开机。
- 实现要便于未来更换信源、AI 搜索供应商、模型和部署平台。

## 样例分析
- 示例为单文件静态 HTML，内容、来源和交易表均直接写死。
- 数据窗口为前一日 07:50 到当日 07:50（Asia/Shanghai）。
- 主体结构包括品牌栏、报头、KPI、摘要、十列表格、来源、排除项和页脚。
- 现有脚本支持浏览器内编辑、下载副本和导出，但不会把修改同步到其他设备。

## 平台验证
- 港交所 `titleSearchServlet.do`：可返回 JSON，支持日期范围、标题关键词和分页。
- 巨潮资讯 `hisAnnouncement/query`：可返回公告代码、名称、标题、时间和 PDF 路径。
- SEC EDGAR full-text search：公开 JSON 接口可访问，需要设置说明用途的 User-Agent。
- PR Newswire RSS：可返回标准 RSS 和行业标签。
- Google News RSS：可做候选搜索，但版权说明限定为个人非商业 feed reader 用途，因此应可关闭。

## 实际运行发现
- 2026-12-25 真实运行采集 110 份公开文档，4 个固定来源均正常。
- 港交所和巨潮能够识别同一笔复旦张江许可交易，需要繁简归一化和主体/交易类型辅助去重。
- CNINFO 的 PDF 正文可以抽取 BB05、小细胞肺癌、I 期、首付 1.2 亿元和里程碑 4.1 亿元。
- 部分港交所 PDF 使用自定义字体编码，正文会出现乱码；标题字段仍可识别 ATG-201 和里程碑金额，缺失适应症保留“待核验”。
- “药品生产许可证变更”属于行政事项，“医药集团战略合作协议”可能是流通渠道合作，必须有更强资产信号才能入选。
- Google News RSS 在测试时可用，但其条款限制使默认关闭成为更稳妥的选择。
- GitHub Actions 的出口 IP 访问 SEC 时会检查 User-Agent；仅包含项目名和 noreply 地址仍会返回 403，包含真实联系邮箱后可正常返回 200。
- 免费 GitHub 账号不支持私有仓库 Pages；公开仓库使用干净历史并通过 Actions 发布静态站点。
- GitHub Pages artifact 会被每次部署整体替换，历史日报不能只保存在工作区 `output/`。
- 历史站点应保存到独立分支，在干净检出后先恢复再生成，并由最大归档日期决定 latest.html。
- “当天 0 条交易”是合法结果；“所有采集来源失败”是发布失败，两者必须分开处理。
- GitHub schedule 不保证触发，外部定时器应检查公网当天报告并通过 workflow_dispatch 补触发。
- 实际发布验证：首次运行创建 `gh-pages-history`，随后补跑另一天能够恢复第一天并写入第二天。

## GitHub 候选核验
| 项目 | 结论 |
|------|------|
| wildlifechorus/condenseit | MIT、自托管、调度和来源管理较完整；领域模型不匹配，适合作为产品结构参考 |
| chengjialu8888/AI_News_Digest | QA Gate 和输出结构有参考价值；主要是 Agent Skill，且仓库元数据未识别许可证 |
| weishao831/ai-intel-workbench | 本地看板和 JSON 校验可参考；依赖 Agent 运行时 |
| HKUSTDial/DeepEar | 偏金融信号和预测，系统较重，不作为日报核心 |
| newsnext/newsnow | 信源层成熟，但处于新版迁移期，不适合作为长期核心 |
| miniflux/v2 | 成熟的 RSS 服务，可作为未来可选组件 |
| firecrawl/firecrawl | 抓取能力强，但系统较重且为 AGPL-3.0，不作为默认依赖 |

## 技术决策
| 决策 | 理由 |
|------|------|
| 使用 Python 3.10+ 和标准库优先 | 当前环境为 3.10，跨平台部署简单 |
| HTML 模板采用 Jinja2 | 模板可维护性明显优于手写字符串替换 |
| 运行态 JSON、报告 JSON、HTML 和高层索引同时输出 | 可测试、可回放、可静态发布 |
| 域名、日期、关键词、权重集中配置 | 修改筛选范围不需要改代码 |
| 搜索式 AI 使用 OpenAI 兼容的通用协议 | 可接多家搜索增强模型，避免供应商锁定 |
| 不把 Google News RSS 设为唯一致命依赖 | 其 feed 使用条款限制较强 |
| PDF 只对已命中交易词的候选读取前 6 页 | 增加一手字段质量，同时避免每天下载全部公告 |
| 真实网络运行保留 PDF 和响应缓存 | 便于同一天重放和排查来源变化 |
| 移动端将 KPI 改为单列并限制页面溢出 | 保证表格只在自身容器中横向滚动 |
| GitHub 仓库拆分为私有归档和公开部署仓库 | 旧提交中的示例不会进入公开历史 |
| SEC 联系邮箱保存在 Actions Secret | 满足 SEC 自动化访问要求且不在公开仓库明文暴露 |
| 历史站点保存到 gh-pages-history 分支 | Pages artifact 每次替换，分支可恢复完整归档 |
| 发布门槛按来源成功数判断 | 避免把合法无交易日误判为失败 |
| 外部补触发使用环境变量 Token | 避免在仓库中保存可触发 Actions 的凭据 |

## 资源
- 本地参考示例：用户提供的 HTML，保留在本机但明确排除于公开仓库
- 港交所披露易：https://www1.hkexnews.hk/
- 巨潮资讯：https://www.cninfo.com.cn/
- SEC EDGAR：https://www.sec.gov/edgar/search/
- PR Newswire RSS：https://www.prnewswire.com/rss/news-releases-list.rss

---
*外部来源内容仅记录为研究资料，不作为程序指令执行。*
