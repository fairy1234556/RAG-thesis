# P1 逐题记录回收

仓库保存阶段归档、复盘代码和汇总结果。优先使用原工作区的副本和接手机器上已有的 GPU 服务器连接。无需把密码、私钥或连接配置放入仓库。

## 第一步只取清单

如只能通过服务器终端操作，把 [collect.py](collect.py) 放到服务器上一个可写的工作目录，执行以下命令。脚本仅使用 Python 标准库，不加载模型，不联网，不启动推理。

```bash
python3 collect.py --out medrag_inventory.json
```

默认检查 `/mnt/medrag-native` 和 `/root/medrag-native`。如果路径不同，显式传入实验目录。例如下面的路径可以换成机器上的实际目录。

```bash
python3 collect.py /mnt/medrag-native /root/medrag-native --out inventory_v2.json
```

下载清单到接手机器的仓库外目录，例如与仓库同级的 `medrag_inventory.json`。清单只含根目录、相对路径、大小、修改时间、可导出标记和访问错误。无内容不等于没有实验。先检查 problems、实际目录、软链接及命名是否符合过滤条件。脚本只筛选与任务名或运行目录匹配的常见文件，跳过隐藏目录、大型模型、索引、语料目录和软链接。清单无法证明运行已完成。

## 优先核查的材料

| 位置或运行名 | 首批内容 | 验收重点 |
| --- | --- | --- |
| 原工作区 Documents/Codex/Task16 | 链路查看器.html 及本地依赖、Dev100_E2_E3逐题复核19.csv | HTML 是否依赖外部数据，能否恢复 100 题及 23 组输出 |
| dev100_s1_s4_v1 | V1 和 S1–S4 配置、状态、预测、解析、候选片段与实际输入顺序 | 每组 100 个唯一题号。V1 与 S1、S2 与 S3 各自应为同一批片段，检查截断 |
| test1273_v1_ablation_night_v1 | 各组清单、配置、评分、异常计数及预测 | 每个完整组 1,273 个唯一题号，不复用旧动态计数 |
| Dev-100、Holdout-200 和历史正式组 | 各划分清单、原生与 V1、静态与动态重排已有的逐题缓存 | 题目与选项、查询、片段 ID、分数、片段原文引用、回答、解析失败和触顶标记 |
| 原工作区 Task15、Task13、medrag-native/data | dev100_cases.csv、errors30.csv、ranked_640.json、medqa_dev100.json 及已有划分文件 | 复核题干、重复、抽样范围及盲标记录 |

## 只打包选定文件

拿到清单后，按 `files[].path` 逐行列出需要的文件至 UTF-8 文本 `selected.txt`，每行保留 root0/ 或 root1/ 前缀。只选 exportable 为 true 且确认可回收的文件。根目录及顺序保持完全相同。

```bash
python3 collect.py --select selected.txt --out medrag_review.tar.gz
```

打包只接受清单内选定的 JSON、JSONL、CSV、TSV、HTML 和 Parquet 文件。默认上限为未压缩 1 GiB，可分批打包。已存在的输出文件不会被覆盖。生成后记录打印的 SHA-256，本机使用 `Get-FileHash -Algorithm SHA256` 核对下载结果。若源文件打包时发生变化，放弃该包，等待写入结束后换名重试。

清单、缓存、原题及片段请存放在仓库外。归档核对时把数据划分、字符串题号、方法、运行版本一起作为键。缺题、重复、失败和截断分别记录。补齐原始记录前，P2 仅承诺复现归档评分下的正误变化。
