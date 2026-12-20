# 硕士论文 Baseline 筛选结果

**主 Baseline 推荐 MedRAG（Xiong 等，2024）。备选推荐 GCR（Luo 等，2025）。** MedRAG 提供医学问答的端到端检索和生成，并有现成的评测脚本。GCR 适合单独比较知识图谱路径约束与多跳推理。两项都有可追溯的 C 类独立运行证据。精确复现原论文数值仍待实际验证。

## 筛选记录

本机 ARS-Codex **3.24.5+codex.1** 包含 **sr-screener 1.0.0 的 `quick` 模式**。按本地工作流说明，以一个 Codex 会话分 5 批进行单人初筛，使用用户给定的准入条件。本机 Zotero `search-papers` 有 166 条记录，本次仅纳入指定的 125 篇可访问 PDF。初筛使用 Zotero 元数据和 PDF 摘要或开篇概要。20 篇进入方法与实验段落核查，5 篇进入外部核查，2 篇通过硬性准入。4 条同一研究的其他版本保留在 CSV 中，并合并评估。第 1、2、3 轮结果均保存在 [Zotero 文献筛选记录](Zotero文献筛选记录.csv)。本次筛选未经第二人独立复核，所有实验数值均来自原论文或注明的第三方来源。

## 五篇候选比较

### 方法、数据和结果

| 论文与官方代码 | 核心方法及原实验数据 | 原论文代表结果 | 第三方运行证据与结果 |
|---|---|---|---|
| **Benchmarking Retrieval-Augmented Generation for Medicine**（MedRAG，Xiong 等，2024）。[代码](https://github.com/gzxiong/MedRAG) | 用 BM25、MedCPT 等检索器从 [MedCorp](https://huggingface.co/MedRAG) 检索证据，可做 RRF 融合，再由 LLM 生成。原始 [MIRAGE](https://github.com/gzxiong/MIRAGE/blob/main/benchmark.json) 包含 MMLU-Med、MedQA-US、MedMCQA、PubMedQA*、BioASQ-Y/N，共 7,663 题。 | MedCorp + RRF-4、32 段，Llama-2-70B 在 MedQA-US **44.93%**、PubMedQA* **50.40%**、五项宏平均 **53.38%**。同配置 GPT-3.5 五项宏平均 **71.57%**。[原文表 6](https://aclanthology.org/2024.findings-acl.372.pdf#page=5) | **C。** Su 等用原仓库、Llama-2-70B、Textbooks + MedCPT，MedQA-US **48.7%**、PubMedQA* **57.4%**。Sohn 等另用 Llama-3-8B-Instruct 评得 MedQA **56.4%**、MedMCQA **56.6%**、MMLU-Med **69.2%**。第三方的检索配置或生成模型与原文表 6 有差异。[Su 等表 2、附录 C.3.1](https://arxiv.org/html/2410.04660) · [Sohn 等表 2、实现细节](https://aclanthology.org/2025.naacl-long.635.pdf#page=6) |
| **Graph-constrained Reasoning: Faithful Reasoning on Knowledge Graphs with Large Language Models**（GCR，Luo 等，2025）。[代码](https://github.com/RManLuo/graph-constrained-reasoning) | 从知识图谱构建路径 Trie，约束小模型解码，再对候选路径做归纳。主实验为 Freebase 上的 [WebQSP](https://huggingface.co/datasets/rmanluo/RoG-webqsp) 和 [CWQ](https://huggingface.co/datasets/rmanluo/RoG-cwq)，另有 MedQA 等迁移实验。 | Llama-3.1-8B + GPT-4o-mini，WebQSP 的 Hit/F1 为 **92.2/74.1**，CWQ 为 **75.8/61.7**。[原文表 1](https://proceedings.mlr.press/v267/luo25t.html) | **C。** 独立用户用作者脚本运行 CWQ 第一阶段，报称 Hits@1 约 **62**、F1 约 **52**，并发布 3090/4090 运行附件。后续单独用作者第一阶段预测运行第二阶段，公开记录称分数仍低于论文。第一阶段数字与原文两阶段分数口径不同。[独立运行与日志](https://github.com/RManLuo/graph-constrained-reasoning/issues/6) |
| **HyKGE: A Hypothesis Knowledge Graph Enhanced RAG Framework for Accurate and Reliable Medical LLMs Responses**（Jiang 等，2025）。[代码](https://github.com/Artessay/HyKGE) | 假设扩展、中文医疗图路径检索、片段重排。MMCU-Medical、CMB-Exam、CMB-Clin，知识源含 CMeKG、CPubMed-KG 与 Disease-KG。 | GPT-3.5 的 MMCU-Medical 和 CMB-Exam 分数组分别为 **49.65/57.82**、**45.94/50.63**（每组依次为 EM、PCR）。[原文表 2](https://aclanthology.org/2025.acl-long.580.pdf#page=8) | **C。** Jia 等采用同一核心流程，使用 Qwen-7B-chat，在 CMEMR 上 F1 **36.61**、CMB-Clin 上 F1 **33.59**。数据、骨干或评分口径变化。[medIKAL 表 1、2 与附录 D](https://aclanthology.org/2025.coling-main.624.pdf#page=7) |
| **KG-Rank: Enhancing Large Language Models for Medical QA with Knowledge Graphs and Ranking Techniques**（Yang 等，2024）。[代码](https://github.com/ruiyang-medinfo/KG-Rank) | UMLS 实体映射、一跳关系检索、相似度/答案扩展/MMR 排序和交叉编码器重排。原始评测为 LiveQA、ExpertQA-Bio、ExpertQA-Med、MedicationQA。 | GPT-4 + MedCPT 重排的 ROUGE-L 分别为 **19.44、27.20、28.08、16.19**。[原文表 2、3](https://aclanthology.org/2024.bionlp-1.13.pdf) | **C。** Su 等使用原文同款 Llama-2-13B 和 MedCPT，将任务改为多选，MedQA-US Accuracy **36.2%**。此结果对应新的任务及指标。[KGARevion 表 2、附录 C.3.1](https://arxiv.org/html/2410.04660) |
| **Rationale-Guided Retrieval Augmented Generation for Medical Question Answering**（RAG²，Sohn 等，2025）。[代码](https://github.com/dmis-lab/RAG2) | 用理由扩展检索查询，在四个医学语料间均衡检索，再用小过滤模型筛证据。MedQA、MedMCQA、MMLU-Med。 | Llama-3-8B-Instruct + RAG² 的三项 Accuracy 分别为 **64.6%、59.4%、74.8%**，宏平均 **66.3%**。[原文表 2](https://aclanthology.org/2025.naacl-long.635.pdf#page=6) | **完整方法待核实。** Zhu 在抽样验证集上运行保留理由生成和均衡检索的变体，MedQA **62.4±1.3%**、MedMCQA **60.2±1.1%**。该结果支持变体独立运行。原过滤器参与同一实验的证据不足。[第三方实验设计与表 1](https://drpress.org/ojs/index.php/ajst/article/download/33404/32687/50517#page=7) |

### 运行入口、计算资源与复现风险

| 候选 | 环境、运行和评价入口 | 计算与复现风险 | 后续可独立比较的部件 |
|---|---|---|---|
| **MedRAG** | 作者示例用 PyTorch 2.1.1 / CUDA 12.1 和 `pip install -r requirements.txt`，BM25 另需 Java，首次取语料需 Git LFS。调用 `src.medrag.MedRAG.answer()` 生成结果，以 MIRAGE 的 `src/evaluate.py` 算 Accuracy。使用官方题集、Textbooks 语料和 [Llama-3-8B-Instruct 权重](https://huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct)。[安装与运行](https://github.com/gzxiong/MedRAG#requirements) · [评测说明](https://github.com/gzxiong/MIRAGE#usage) · [语料](https://huggingface.co/datasets/MedRAG/textbooks) | 单卡 24GB 的合理起点为 8B、batch 1、限制上下文，显存待实测。可复用教材的预计算向量或把检索与生成分开。Llama 权重需接受许可。全 MedCorp 有约 5,420 万片段，下载、索引及长上下文成本高。 | 固定答题模型与评测器，只替换证据检索。可独立比较证据排序、检索深度和知识图谱路径证据。 |
| **GCR** | Python 3.12、Poetry、CUDA 12.1 和 FlashAttention。先运行 `workflow/build_graph_index.py`，再运行 `scripts/graph_constrained_decoding.sh` 与 `scripts/graph_inductive_reasoning.sh`。后者调用 `workflow/predict_final_answer.py` 中的评价逻辑。发布了 [0.5B、7B 和 8B 权重](https://huggingface.co/collections/rmanluo/graph-constrained-reasoning)。[运行说明](https://github.com/RManLuo/graph-constrained-reasoning#inference) · [评估代码](https://github.com/RManLuo/graph-constrained-reasoning/blob/main/workflow/predict_final_answer.py) | 原作者报告 A100 BF16。第一阶段已有 24GB 3090/4090 的独立运行记录。第二阶段可用论文中的 GPT-4o-mini API。完整本地两阶段的 24GB 显存待核。CWQ 结果对权重、解码环境和第二阶段模型配置敏感。[运行差异](https://github.com/RManLuo/graph-constrained-reasoning/issues/6) | 在固定图谱和解码器下比较路径约束、候选路径数量及第二阶段推理，另看路径忠实率。 |
| **HyKGE** | 仓库有 `requirements.txt`、`server.py`、`server_agent.py` 和测试目录。论文列指标和参数。未找到覆盖原表的完整端到端运行与评价说明。[仓库](https://github.com/Artessay/HyKGE) | 作者说明因版权无法提供原 CMeKG 衍生索引，作者建议向 CMeKG 提供方申请数据，Issue 有重建示例。原文报告 8 张 A100 的实验环境，单卡需求待核。[索引缺口](https://github.com/Artessay/HyKGE/issues/5) · [构建讨论](https://github.com/Artessay/HyKGE/issues/6) | 假设生成、推理链类型、证据片段粒度和重排。 |
| **KG-Rank** | `requirements.txt` 固定了依赖，`KG-Rank-UMLS/` 中有 `llama_umls.py`、`gpt4_umls.py` 和排序实现，包含公开的 [MedCPT 权重](https://huggingface.co/ncbi/MedCPT-Cross-Encoder) 及 [Llama-2-13B 权重](https://huggingface.co/meta-llama/Llama-2-13b-chat-hf)。仓库未列出复现原始四组结果所需的统一数据准备、运行及评分入口。[代码目录](https://github.com/ruiyang-medinfo/KG-Rank/tree/main/KG-Rank-UMLS) | UMLS 需 NLM 账号与许可。重排入口默认请求 UMLS 的 `current` 版本。原图版本和评测口径需固定。13B 的 BF16/FP16 权重理论约 26 GB，单张 24GB 宜用量化或卸载，具体精度影响待核。[重排脚本](https://github.com/ruiyang-medinfo/KG-Rank/blob/main/KG-Rank-UMLS/umls_rerank_medcpt.py) · [UMLS 下载](https://www.nlm.nih.gov/research/umls/licensedcontent/umlsknowledgesources.html) | 三元组相关性与多样性排序、交叉编码器重排、长答案证据归因。 |
| **RAG²** | `conda env create -f environment.yml`，检索走 `retriever/main.py`，过滤训练及评估走 `classifier/run_classifier.py`。作者提供样例标签和检索/过滤代码。[安装与运行](https://github.com/dmis-lab/RAG2#quick-start) | 作者明确说明完整原始语料和预计算向量未分发，原过滤器检查点已不可用，需自备语料并重训。论文所说的 24GB 3090 指 770M 过滤器的训练。完整检索成本另计。[资源限制](https://github.com/dmis-lab/RAG2#whats-included-and-whats-not) · [原文实现](https://aclanthology.org/2025.naacl-long.635.pdf#page=7) | 理由查询、按语料均衡检索、按内容筛选证据。 |

### 硬性准入与综合排序

列号按用户的 12 项条件排列。**通过**表示公开证据足以支持限定的核心实验路线。**待核**表示证据不足。**缺**表示已找到缺口。算力项按可控性判断，24GB 为优先约束。可获取的许可资源按其公开流程判断。

| 候选 | 1 公开完整代码 | 2 独立运行 | 3 原实验数据 | 4 权重及资源 | 5 环境与命令 | 6 指标与脚本 | 7 原结果 | 8 无需联络 | 9 无大改 | 10 成本 | 11 关联 | 12 可扩展 | 结论 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MedRAG | 通过 | 通过 C | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | **第 1，77/100** |
| GCR | 通过 | 通过 C | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | 通过 | **第 2，69/100** |
| HyKGE | 待核 | 通过 C | 待核 | 缺 | 缺 | 待核 | 通过 | 缺 | 待核 | 待核 | 通过 | 通过 | 未入围 |
| KG-Rank | 待核 | 通过 C | 待核 | 待核 | 缺 | 待核 | 通过 | 待核 | 待核 | 待核 | 通过 | 通过 | 未入围 |
| RAG² | 待核 | 待核 | 缺 | 缺 | 通过 | 待核 | 通过 | 待核 | 待核 | 待核 | 通过 | 通过 | 未入围 |

只给通过硬性条件的两篇评分。五维按 0–5 评级后分别乘 30%、25%、25%、10%、10%。可复现性根据代码、数据、入口和已见运行差异给分，A/B/C 的第三方分分别为 5/4/3。匹配度 4 分表示覆盖核心研究任务中的一条主线，成本 4 分表示有可走的轻量路径，成本 3 分表示还需要构图或外部推理。改进空间 5 分表示有明确的可替换模块和配套评价。

| 候选 | 实际可复现性 30% | 第三方证据 25% | 匹配度 25% | 成本与时间 10% | 改进空间 10% |
|---|---|---|---|---|---|
| **MedRAG** | **4**，原仓和评测齐全，主要风险是大型索引与版本依赖 | **3**，独立两组结果，C | **4**，覆盖医学 RAG 和证据检索 | **4**，可用 8B 和小语料 | **5**，检索、融合、生成及评测可独立对照 |
| **GCR** | **3**，权重、数据和脚本齐全，已有 CWQ 差异 | **3**，有独立结果及日志，C | **4**，覆盖 KG 多跳与证据约束 | **3**，需路径索引和第二阶段推理 | **5**，路径生成、约束与归纳可以逐项消融 |

## 优先复现的核心实验

1. **主 Baseline · MedRAG**  
   先在 **MIRAGE 的 MedQA-US（1,273 题）**上固定 Llama-3-8B-Instruct，对照 **无检索 CoT** 与 **教材语料 + MedCPT 检索**，主要指标为 **Accuracy**。保留检索文本和题级输出，确认实现后可扩到 PubMedQA*。这是一套低成本的原方法运行配置。对照公开数据时，Sohn 等 **56.4%** 仅适用于其已报道配置。原论文 **44.93%** 对应 Llama-2-70B、MedCorp、RRF-4、32 段，应分别记录。[原作者评测](https://github.com/gzxiong/MIRAGE#usage) · [原始结果](https://aclanthology.org/2024.findings-acl.372.pdf#page=5) · [8B 独立结果](https://aclanthology.org/2025.naacl-long.635.pdf#page=6)

2. **备选 · GCR**  
   先跑 **WebQSP 官方 test split**，使用发布的 8B KG 专用权重、2 跳 Trie、beam 10，接 GPT-4o-mini 完成第二阶段。记录 **Hit、F1**，并用路径忠实率检验约束是否生效。原文参考为 **Hit 92.2、F1 74.1**。之后再考虑存在已知数值差异的 CWQ。[原论文与表 1](https://proceedings.mlr.press/v267/luo25t.html) · [公开命令和权重](https://github.com/RManLuo/graph-constrained-reasoning#inference) · [CWQ 复现记录](https://github.com/RManLuo/graph-constrained-reasoning/issues/6)
