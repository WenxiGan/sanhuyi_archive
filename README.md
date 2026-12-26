# 散户乙投资思想档案

**SanHuYi Archive**

一个持续整理散户乙投资思想、投资实践与公开发言的中文资料库。

本项目希望尽可能完整地保存散户乙在不同时期的公开表达，记录其投资理念的形成、演变与实践过程，为希望独立研究价值投资的人提供可阅读、可检索、可追溯的资料。

所有资料采用 Markdown 格式整理，同时提供结构化 JSON 索引，方便个人学习、全文检索及 AI 辅助研究。

## 阅读入口

- [按原始整理册阅读（广予版全集/从冲浪到潜水、东财留言、雪球旧帖、20万字汇编等 PDF/DOC 转换稿）](SOURCES.md)
- [按时间阅读](CATALOG.md)
- [按投资思想阅读](TOPICS.md)
- [按企业案例阅读](COMPANIES.md)
- [按投资经历阅读](TOPICS.md#投资成长)（亦可参考 [阅读指南](guides/阅读指南.md) 中的投资经历检索说明）
- [阅读指南：如何理解日期、归属与 OCR 状态](guides/阅读指南.md)
- 供程序与 AI 读取：[CATALOG.json](CATALOG.json)（发言碎片库）、[SOURCES.json](SOURCES.json)（完整整理册库）

## 整理原则

- 尊重原文，保留语境。
- 注明来源，记录时间。
- 保留思想变化与相互矛盾的观点。
- 区分本人发言、他人转述与编者解读。
- 欢迎补充、纠错与共同维护（见 [CONTRIBUTING.md](CONTRIBUTING.md)）。

## 当前规模与状态（V1.0 原始档案版）

本库目前包含两部分互补的资料：

1. **`sources/` 完整原始文档转换稿（推荐优先通读）**：来自本地第三方整理 PDF / DOC / DOCX 原件，共整理为 **75 册 Markdown 文档，约 181.8 万非空白字符**（各册内容相互重叠，非独立字数合计），按原整理册保留结构：
   - **`sources/广予版全集/`（33 册，约 90.4 万字符）**：来自 851 页的《20260203散户乙2008-2026.01全集（广予版）》（读者常称“从冲浪到潜水”）。按原书自带书签拆分为 2008–2026 各年度章（33 册），含 **1,283 个单篇二级标题**，日期取原书书签，文本零 OCR 误差，并通过了全书 26,955 行正文零遗漏校验。149 处原书插图/交割单图未导出为图片文件，已插入原 PDF 页码占位。**第 33 册为第三方附录《宁静的冬日M发言摘录》，作者不是散户乙**，已在标题与 frontmatter `author_note` 标明。
   - **`sources/东财留言/`（21 册）与 `sources/雪球旧帖摘录/`（16 册）**：覆盖 2009–2020 年东财留言 01–19（含 16.5、19.5）及 2014–2022 年雪球旧帖摘录 00–15。
   - **`sources/专题与汇编/`（5 册）**：《20万字发言记录》《2023发言》、近八年 6 万字汇编+补充、女儿教育专题及根目录 `散户乙.docx` 摘编。
   以上 PDF 均用 PyMuPDF 读取精确文字层提取（非 OCR）；Word 用 XML 或 `textutil` 提取。注意：**各册之间以及与 `entries/` 之间存在大量内容重叠**；册内“编前序”“笔者”等属于整理者按语，引用时请注意区分。
2. **`entries/` 单篇发言片段库**：底稿来自 `sanhuyi.md`（与本地 Screenshot2Books 输出联动同步，当前共 750 个带截图文件名的片段，截图时间跨度为 2025-06-19 至 2026-12-26），经过去重、跨截图拼接与基础清理后形成 **440 篇独立 Markdown 条目**，合计约 **21.6 万非空白字符**，原文只存一份，通过不同索引从多个角度找到。主要补充 `sources/` 中较少覆盖的后期发言与对话。

- **无损可追溯**：拼接过程保留每一个非水印片段的原始文字（经自动覆盖率校验为 100%），并在每篇 frontmatter 的 `source_files`、`recorded_at` 中记录对应原始截图文件名与截图时间。
- **OCR 未逐字校对**：正文保留 OCR 原貌（含同音错字、标点误识如 `1，` 误作 `1.`、行内水印残留等），所有自动初生成条目均标记 `proofread: false`。独立成行的转载水印（“醉眼看人间”及其 OCR 变体、“广予茶座”、雪球免责声明、`发讨论…` 等）已剔除，未擅自改写正文措辞。
- **时间区分**：`date` 与 `recorded_at`（截图记录时间）分开记录。当前 440 篇中，47 篇的 `date` 取自雪球帖子时间戳（`date_source: post`），10 篇取自标题/文首日期（`title`），其余 383 篇的 `date` 仅为截图日期兜底（`screenshot`），**不能直接视为 2025/2026 年的发言日期**。
- **归属分离**：`self`（散户乙本人，规则初判）337 篇；`third-party`（段永平/大道无形我有型、披着虎皮的猪、觉寤、莫尼什访谈等明确他人内容）32 篇；`mixed`（群聊、问答或含他人发言）31 篇；`uncertain`（“醉眼看人间”账号发布、常老师/学生问答及其他署名待核内容）40 篇。归属均为规则初判，建议引用前核对正文。
- **近重复链接**：同一帖子被多次截图重截、或片段与长文重叠时，不强行自动删字合并，而是在 frontmatter 中用 `related` 字段双向链接（共 109 篇带有关联），便于对照原文人工合并校对。

## 目录结构

| 目录或文件 | 内容 |
| --- | --- |
| `README.md` | 项目首页（本文件） |
| `entries/` | 每篇文章或每组完整问答/发言片段（按年份子目录存放） |
| `sources/` | 完整原始文档转换稿（含按书签拆分的广予版全集、东财留言、雪球旧帖摘录、20万字汇编等） |
| `SOURCES.md` / `SOURCES.json` | `sources/` 的人类可读索引与机器可读索引 |
| `guides/` | 阅读指南与整理者撰写的专题导读（纯导读，不改写原文） |
| `CATALOG.md` | 供人类浏览的时间索引 |
| `TOPICS.md` | 思想主题索引（8 个一级主题 × 4 个二级主题，另有待分类区） |
| `COMPANIES.md` | 企业索引（含股票代码） |
| `CATALOG.json` | 供程序与 AI 读取的结构化索引（含完整元数据、分类体系与来源文件列表） |
| `sanhuyi.md` | 与 Screenshot2Books 同步的原始拼接底稿快照（带截图文件名标记与外层时间戳） |
| `sync.config.json` | 上游底稿路径、GitHub raw 地址与监听参数配置 |
| `scripts/sync.py` | 从上游增量同步 `sanhuyi.md` 与新增条目（不覆盖已有条目，支持 `--watch` 自动监听） |
| `scripts/scan.py` | 只读扫描底稿，统计片段数、重复、重叠与时间分布 |
| `scripts/build.py` | 初始化/重建条目（仅显式参数）、同步 `related` 并生成四份索引 |
| `scripts/convert_sources.py` | 从 PDF/DOC/DOCX 原件提取 `sources/` 转换稿并生成 `SOURCES` 索引（默认不覆盖已有文档） |
| `CONTRIBUTING.md` | 整理规范、字段定义与贡献指南 |
| `RIGHTS.md` | 版权、转载、隐私与更正删除说明 |

## 元数据速览

每篇 `entries/*.md` 以 YAML frontmatter 开头（示例）：

```yaml
---
id: "SHY-0010"
title: "普通股民的最大问题是：把投资股市的钱还仅仅看作是钱。一切视角都是：钱"
author: "醉眼看人间（转载账号发布，内容归属待核）"
attribution: "uncertain"
date: "2024-01-18"
date_source: "post"
recorded_at: "2025-06-20 11:54:16"
year: 2024
category: "post"
topics: ["投资本质/股权思维"]
companies: []
related: ["SHY-0148"]
source_block_count: 1
source_files: ["5547E917-B86E-48D5-83FE-154AA3216994_1_105_c.jpeg"]
char_count: 191
proofread: false
---
```

注意上例（`SHY-0010`）的真实情况：正文日期是 2024-01-18（`date_source` 为 `post`），截图时间却是 2025-06-20 11:54:16。完整字段定义见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 使用脚本

`scan.py`、`build.py` 与 `sync.py` 仅使用 Python 3 标准库，无第三方依赖。`convert_sources.py` 转换 PDF 需安装 PyMuPDF（`pip install pymupdf`，可在虚拟环境中安装），转换 `.doc` 依赖 macOS 自带 `textutil`，`.docx` 使用标准库解析。

```bash
# 从上游 Screenshot2Books 增量同步一次（无需手动复制 sanhuyi.md）
python3 scripts/sync.py

# 持续监听上游 sanhuyi.md，文件稳定后自动同步（Ctrl+C 停止）
python3 scripts/sync.py --watch

# 预览上游更新将新增哪些条目（不写盘）
python3 scripts/sync.py --dry-run

# 只读扫描原始底稿的片段、重复、重叠与月份分布
python3 scripts/scan.py

# 默认安全模式：不改动任何条目正文，只按现有 entries/ 重建四份索引并同步 related/char_count
python3 scripts/build.py

# 危险：用 sanhuyi.md 重新生成并覆盖本次识别出的条目文件（会覆盖对应文件的手工校对，慎用）
python3 scripts/build.py --rebuild-entries

# 默认安全模式：按现有 sources/ 文档重建 SOURCES.md / SOURCES.json，不覆盖正文
python3 scripts/convert_sources.py

# 从本地 PDF/DOC/DOCX 重新提取并覆盖 sources/ 下对应文件（覆盖人工修改，慎用）
python3 scripts/convert_sources.py --rebuild
```

### 与 Screenshot2Books 底稿联动（`sync.py`）

上游 OCR 项目 [Screenshot2Books](../VibeCoding/Screenshot2Books) 用 `scripts/run_experiment_4_custom.py` 把新截图按拍摄时间（`st_birthtime`）插入 `data/output_books/sanhuyi/sanhuyi.md`。`scripts/sync.py` 与该文件绑定，省去手动复制：

- **本机模式（默认，立即可用）**：直接读取 `sync.config.json` 中的 `local_path`（也可用 `--source 路径` 或环境变量 `SANHUYI_SOURCE` 覆盖），更新仓库内的 `sanhuyi.md` 快照并增量补充 `entries/`。
- **监听模式**：`python3 scripts/sync.py --watch` 每 15 秒检查一次上游文件大小与修改时间，文件连续 8 秒不再变动（避开上游逐张处理时的频繁保存）才触发同步。上游跑完一批新截图，本库自动多出对应新条目和最新索引；git commit / push 仍由人工控制。
- **跨机器 GitHub 模式**：`python3 scripts/sync.py --remote` 从 `sync.config.json` 的 `remote_url`（Screenshot2Books 仓库 `main` 分支的 raw 地址）拉取。前提是上游仓库已把 `data/output_books/sanhuyi/sanhuyi.md` 提交并推送（该路径未被上游 `.gitignore` 忽略，但需手动 `git add`）。

同步的安全性规则：

1. **已有 `entries/` 文件绝不重写正文或重排文件名/编号**。候选链按正文 10 字片段重合度与归一化包含关系匹配已有条目，匹配上即跳过（只可能因新条目重叠而更新旧条目的 `related` 链接）。
2. **新内容追加新 `id`（当前最大编号 +1）和新文件名**，不与磁盘已有路径冲突。因此 `id` 是永久标识符，后期追加的条目编号不一定严格按 `date` 递增。
3. **块级无损兜底校验**：要求上游每个非空片段的文字在「现有条目正文 + 本次新增条目正文」中 100% 覆盖（≥98% 的 12 字片段命中）。若新截图被拼进与旧条目重叠的候选链而未单独成篇，会自动补建一篇包含该片段的条目，绝不漏字。
4. 同步结果幂等：上游文件哈希与本地 `sanhuyi.md` 一致时不做任何写入。日常更新**不要使用** `build.py --rebuild-entries`。

本地原始二进制 PDF / DOC / DOCX 文件体积较大且涉及第三方汇编整理权利，仍由 `.gitignore` 排除、不入库；转换后的 Markdown 文档已收录在 `sources/` 供阅读检索。

`python3 scripts/build.py` 生成四份索引时：直接修改 `entries/` 内文件后运行即可刷新所有索引；人工合并或删除冗余文件后运行默认模式也不会把已删文件从底稿复活。

## 给 AI Agent 的研究建议

- 若需要高质量、未受 OCR 污染的早期原文（2013–2020 年东财留言与雪球旧帖），优先查 `SOURCES.json` 并通读对应 `sources/` 文档；注意按文档为单位引用，避免把多册重复收录的内容当作多条独立证据。
- 若检索单篇后期发言或跨主题抽样，优先从 `CATALOG.json` 读取索引，再按 `file` 字段定位具体 Markdown 原文，避免一次性载入全库。
- 若研究目标限定为散户乙本人观点，建议先筛 `attribution == "self"`；对 `mixed`、`uncertain` 与 `third-party` 条目，如需引用须单独说明归属或剔除。
- 研究发言时间与思想演变时，务必结合 `date_source` 判断 `date` 的可靠程度（`screenshot` 仅为截图日期）。
- `proofread == false` 的引文存在 OCR 错字风险，正式引用前应回看 `source_files` 对应原图核对。
- 原文单一来源字段为 `id`（如 `SHY-0011`），适合用于引用定位。

## 版权与说明

本档案仅供学习研究与交流使用。散户乙原发言的著作权归原作者所有；转载整理、截图来源账号及第三方资料的权利归相应权利人。公开传播、商用或批量转载前请阅读 [RIGHTS.md](RIGHTS.md) 并自行确认授权范围。如发现归属误判、时间错误或侵权内容，欢迎通过 GitHub Issues 或 Pull Request 提出更正。
