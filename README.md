# 硕士论文项目交接 · MedRAG 医学选择题

**2026-12-21 更新**　S1–S4 和三组正式双路消融已[回收复核](review/gpu-recovery/README.md)。下一轮从 [Dev-100 选项检索实验计划](review/OPTION_RETRIEVAL.md) 接手。下文的待回收事项保留为历史记录。

**另一台电脑从这里继续**　[当前进度与接手清单](review/HANDOFF.md) · [六阶段研究计划](review/PLAN.md) · [P1/P2 历史实验复盘](review/README.md) · [服务器数据回收](review/RECOVERY.md)

更新于 2026-12-20。论文暂题为《面向医学选择题的知识需求分解与证据重排序方法研究》。原生基线、V1 三路检索和旧六组正式对照均已有结果。当前从 **Task16 的 S1–S4 重排序对照和新版正式消融回收**接手。此前的 `论文写作/README.md` 停在 12 月 14 日，实验状态以本页及 Task16 材料为准。

## 背景与目标

- 研究对象是 MIRAGE 的 MedQA-US 英文四选一题。教材里与病例主题相关的片段很多，但其中可能缺少能回答所问关系或区分选项的证据。即使有证据进入上下文，模型也可能漏用或误用。
- 主线是固定 Llama-3.1-8B-Instruct 和原生 MedRAG，检验知识需求分解与证据排序对答题准确率、证据覆盖和答案可核查性的影响。响应时间、输入输出词元及显存作为效率指标。证据四元组和自适应证据预算均为待验证方向，第二创新点的最终形式仍待实验和论文口径统一。
- V1 保留原题，另生成对象或前提查询（Bridge）及目标关系查询（Target）。三路各检索 32 条，去重后按 RRF 融合，取 32 条作答。普通改写组也使用三路与相同预算。R1 在三路候选并集内为各路补齐名次，再做融合，可能同时改变入选片段与顺序。
- 项目希望创新点一在正式集相对原生基线提高约 5 个百分点。以 861/1,273 为起点，达到至少 +5.00 个百分点需答对 925 题。该目标用于衡量进展，后续规则、权重和提示词仍在开发数据上制定和冻结。

## 已核对结果

原生运行采用 Textbooks、MedCPT、K=32、RRF 参数 100、seed 42、新增词元上限 2,048，关闭 follow-up、HNSW 和语料缓存。原生索引使用内积。筛选阶段选定 MedRAG 为主基线、GCR 为备选。早期 `medrag-baseline/` 经 SearchRAG 适配、上限为 512，完整 CoT / RAG 分别为 45.56% / 47.60%，留作历史工程记录。MIRAGE 随仓发布的 GPT-3.5 / MedCorp / RRF-4 预测复算为 848/1,273（66.61%），是另一套配置。

| 组别 | Dev-100 | Holdout-200 | 正式测试集 |
| --- | ---: | ---: | ---: |
| 原生 MedRAG（`original`） | 52/100 | 139/200 | 861/1,273（67.64%） |
| 等预算普通改写（`generic_rrf`） | 61/100 | 142/200 | 878/1,273（68.97%） |
| V1 分解补检（`structured_rrf`） | 70/100 | 149/200 | 890/1,273（69.91%） |
| 原始 32 条同池重排（`original_reorder`） | 60/100 | — | 848/1,273（66.61%） |
| V1 + 静态重排（`fixed_static`） | 65/100 | — | 890/1,273（69.91%） |
| V1 + 动态重排（`fixed_dynamic`） | 67/100 | — | 895/1,273（70.31%） |
| R1 补排名 | 66/100 | — | — |
| 无检索 CoT，2,048 词元 | 61/100 | 138/200 | — |

横线表示本次材料中没有相应的已核对结果。六组正式计数见 `Task16/checks.json`，开发与留出组以及异常计数见 `Task16/metrics.csv`，配对表见 `Task16/changes.csv`。

- V1 相对原生基线在 Dev/Holdout/正式集提升 **18.00 / 5.00 / 2.28 个百分点**。正式集错转对 136、对转错 107，双侧精确 McNemar p=0.0722（未校正）。旧动态组正式集为 +2.67 个百分点，相对 V1 净增 5 题，开发集则少答对 3 题。R1 相对 V1 在 Dev-100 改对 9 题、改错 13 题。
- 正式基线按 MIRAGE 评分有 16 题解析失败、16 题达到生成上限，两者重合 14 题。默认 A 获分 6 题，把解析失败全部计错得到 855/1,273（67.16%）。对照表统一保留 MIRAGE 分母，报告时补充解析敏感性。Dev-100、Holdout-200 与正式集均已有可见结果，各自的比较用途需在论文中披露。
- 开发集从独立 MedQA 开发划分的 1,272 题用 seed 42 抽出，已按标准化题干检查重复和正式集交集。固定诊断样本另从 Dev-100 按基线对错各取 10 题，AI 辅助盲标 640 个题目与片段对。D/P/M/I/U 分别为 12/102/329/191/6。20 题中 5 题在 Top-32 有直接支持 D，17 题有 D 或部分支持 P。独立医学复核待补，诊断样本的比例限于这 20 题。

## 当前问题与接续顺序

1. **先回收 Task16 最新运行。** 核对 `dev100_s1_s4_v1` 与 `test1273_v1_ablation_night_v1` 的作业状态和产物，优先复用通过配置、题 ID、预测数与评分检查的缓存。S1 对 V1 的同一 32 条按 MedCPT Cross-Encoder 换序。S2 从三路池用 Cross-Encoder 换选、保留 RRF 相对顺序。S3 用与 S2 相同的 32 条按 Cross-Encoder 排序。S4 由 CoveR 换选、保留 RRF 相对顺序。已有运行脚本和事前归因表，本次材料里未见这两项最新运行的完整正式结果。别将旧 `fixed_dynamic` 的 895 题记到新版上。
2. **验证错题机制并冻结第一项方法。** 最新 30 道 V1 错题初审把 7 题列为证据利用优先、5 题列为融合截取优先，其余分别优先查查询分解、候选池关系覆盖、缺图，各 6 题。这是知晓答案后的复核线索。先按 V1→S1、S2→S3 核查同集合的顺序作用，再看 S2/S4 是否补入后排关键证据。报告全量错转对、对转错、解析失败、截断和净变化，随后在冻结条件下评估。回收第二批证据和答案记录后，再判断重复证据、目标关系缺口或提示词哪一项值得单独做消融。
3. **把证据可追溯性与效率做成可验证结果。** 保留证据四元组的字段和片段 ID，逐项核查关键判断是否被原文支持、适用条件是否对得上。缩短上下文用 V1 Top-32 作准确率参照。固定 Top-16 已节省约 47% 输入词元，但 Dev-100 和 Holdout-200 分别降 6 和 4.5 个百分点。若继续试按题选证据，记录覆盖、配对准确率、输入输出词元及含查询、检索、排序和选择开销的端到端延迟。历史答题计时不能直接用于宣称端到端加速。
4. **更新论文主表和方法定位。** 已有第 1、2 章、第 3 章 3.1–3.6、第 4 章草稿和第 5 章 5.1–5.3。旧提纲将 `fixed_dynamic` 作为拟定主方法，近期实验以 V1 为参照，最终主方法和第二创新点需据冻结结果统一。先完善第 4/5 章结果、配对统计、效率和失败案例，再写第 6 章、摘要与结论。第 1 章表 1.1 的 RGAR 与 Tu 等两行已有复核修订意见，合稿时检查是否已落到正文。索引验收清单、精确权重版本、环境快照和学院当届排版要求仍待归档。

## 两台电脑共用的阶段资料

首次使用 `git clone https://github.com/fairy1234556/RAG-thesis.git`，已有检出时在仓库内执行 `git pull --ff-only`。当前进度看本页，阶段材料按下表查阅。

| 节点 | 仓库内可查阅的资料 |
| --- | --- |
| 基线筛选与复现 | [候选比较](milestones/Baseline筛选/Baseline候选比较与推荐.md)、[筛选记录](milestones/Baseline筛选/Zotero文献筛选记录.csv)、[Dev-100 抽样清单](milestones/medrag-native/data/medqa_dev_manifest.json)、[开发集配置与结果](milestones/medrag-native/runs/medrag/dev100_max2048/)、[正式集配置与结果](milestones/medrag-native/runs/medrag/test1273_max2048/) |
| Task13 证据标注 | [标注规范](milestones/Task13/annotation_guidelines.md)、[20 题证据汇总](milestones/Task13/task13_results/coverage.md) |
| Task14 方法设计 | [方法与实验设计](milestones/Task14/MedRAG_任务十四_方法与实验设计.md) |
| Task15 V1/R1 | [诊断报告](milestones/Task15/v1_r1_diagnosis/研究诊断.md)、[证据预算](milestones/Task15/v1_r1_diagnosis/budget.csv)、[配对结果](milestones/Task15/v1_r1_diagnosis/paired.csv) |
| Task16 正式对照与错题 | [组别指标](milestones/Task16/metrics.csv)、[配对变化](milestones/Task16/changes.csv)、[正式计数核验](milestones/Task16/checks.json)、[30 题反向归因初审](milestones/Task16/V1_Dev100_反向归因初审.md) |
| 论文写作 | [六章提纲](milestones/论文写作/PAPER_PLAN.md)、[研究档案](milestones/论文写作/研究档案.md)、[阶段实验调度记录](milestones/论文写作/refine-logs/EXPERIMENT_TRACKER.md) |

## 本机和 GPU 工作区的源文件

下表用于定位继续实验和写作所需的完整源文件。实验脚本、逐题运行产物、全文草稿、原始数据、模型和索引从已有工作区或 GPU 机器取得。

| 位置 | 先打开的文件或目录 |
| --- | --- |
| `Documents/ChatGPT/毕业论文/` | `Baseline筛选/Baseline候选比较与推荐.md`，`medrag-native/data/medqa_dev_manifest.json`，`medrag-native/scripts/`，`medrag-native/runs/medrag/{dev100_max2048,test1273_max2048}/` |
| `Documents/Codex/Task13/` | `annotation_guidelines.md`，`task13_results/coverage.md`，`task13_results/ranked_640.json` |
| `Documents/Codex/Task14/` | `MedRAG_任务十四_方法与实验设计.md` |
| `Documents/Codex/Task15/` | `v1_r1_diagnosis/研究诊断.md`，`select_evidence.py`，`holdout200/`，`run_dev100_g7.py` 及同目录依赖 |
| `Documents/Codex/Task16/` | `metrics.csv`，`checks.json`，`changes.csv`，`V1_Dev100_反向归因初审.md`，`Dev100_E2_E3逐题复核19.csv`，`run_dev100_s1_s4.py`，`run_test1273_v1_ablation_night.py` |
| `Documents/Codex/论文写作/` | `PAPER_PLAN.md`，`研究档案.md`，`refine-logs/EXPERIMENT_TRACKER.md`，`正文/` |

- 上游固定提交为 [MedRAG 7599a72](https://github.com/gzxiong/MedRAG/tree/7599a728a28789fd601728c08d313b1148051f41) 和 [MIRAGE 392943a](https://github.com/gzxiong/MIRAGE/tree/392943af99cd94cafd50a0de2e7fca24bbf65494)。正式题来自 MIRAGE `benchmark.json` 的 `medqa` 键。开发集来源和抽样哈希见 `medqa_dev_manifest.json`，用完整字符串 ID 对齐题目与预测。
- GPU 历史环境为 A100 PCIe 40GB、Python 3.10、PyTorch 2.5.1 + CUDA 12.4、Transformers 4.47.1。现有 Task15/16 脚本依赖 `/root/medrag-native` 代码与资产和 `/mnt/medrag-native` 的结果目录。`run_dev100_s1_s4.py` 需与 `run_dev100_g7.py` 及其依赖同目录，额外打分模型使用独立环境。接手先核对路径、既有产物和哈希，再按脚本的联调与续跑入口执行。
