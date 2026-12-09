# PaperProof · 论文与实验数据核对

**找出论文或实验数据改了什么，定位到原页或原始行。**

PaperProof 可以核对摘要、正文、图注和表格中引用的同一个数字，也可以对比两版 PDF 或 CSV、从源数据复算统计值。报告能回到 PDF 原页或数据原始行。所有核对在本机完成，无需模型或 API 密钥。

[English](README.md) · **简体中文** · [快速开始](#快速开始) · [核对论文内部一致性](#核对论文内部一致性) · [AI 与 Agent](#搭配-ai-和-agent) · [实测结果](#实测结果) · [发布版本](https://github.com/Aviatorxx/paperproof/releases)

![PaperProof 在作者稿第 1 页和校样第 2 页高亮 18 mW 到 18 MW 的单位变化](docs/assets/proof-comparison.png)

*内置样例中的表格移到了第 2 页，行列顺序也变了。PaperProof 仍能找到 `North / Power`，并高亮 `18 mW → 18 MW`。*

## 快速开始

用 [uv](https://docs.astral.sh/uv/getting-started/installation/) 安装发布包并运行内置样例。

```bash
uv tool install https://github.com/Aviatorxx/paperproof/releases/download/v0.12.0/paperproof_cli-0.12.0-py3-none-any.whl
paperproof --demo
```

样例内置两份 PDF，会报告三处变化。核对自己的文件时，先传作者稿，再传出版校样。

```bash
paperproof "作者稿.pdf" "出版校样.pdf" -o proof-report
```

在浏览器打开 `proof-report/index.html`。展开某条变化，可以对照旧值、新值和双侧高亮，点击链接即可打开源 PDF 的对应页。报告和两份 PDF 保持生成时的相对位置，原页链接即可继续使用。

<details>
<summary>从源码安装或使用 pip</summary>

在源码目录运行 `uv tool install .` 即可从源码安装。已有 Python 3.11 或以上的虚拟环境，也可以运行 `python -m pip install .`，或把 `.` 换成 `.whl` 安装包路径。安装时获取依赖，之后可以离线比对和阅读报告。

</details>

## 核对论文内部一致性

输入一篇 PDF，工具自动找出摘要、正文、图注和表格里可能指同一结果的数字。报告列出匹配依据、高亮和两处原页。打开报告，勾选确认的候选，再导出所选关联。

```bash
paperproof discover-links 论文.pdf -o proof-report/links
paperproof check-candidates 论文.pdf paperproof-selection.json -o proof-report/confirmed
```

第二条命令使用报告下载的确认文件，核对数值、单位及可定位的分母与提升口径。报告会把含糊的模型变体和预训练设置分组，供你选择。它可区分单尺度与多尺度 mIoU，以及 PASCAL-Context 等数据集的 59 类与 60 类口径。可按数据集和切分关联正文或表注里的样本数，明确标出的推理步数会作为筛选条件，提升幅度会与绝对分数分开核对。支持按原文列出的骨干网络顺序关联表格分数，并区分 FGVC 平均准确率和各子数据集分数。 [操作说明](docs/discovery.md) · [公开论文漏报与误报实测](benchmark/discovery/RESULTS.md)

## 核对统计口径

从分子和分母重算百分比，也可以加上基线核对提升幅度。从 60% 到 66%，绝对提升是 **6 个百分点**，相对提升是 **10%**。通过规则指定公式和小数位数，再与论文原值比较。

```bash
paperproof check-stats 论文.pdf 结果.csv 规则.json -o proof-report/stats
```

报告标出用于计算的数据行和操作数，并可跳至高亮的 PDF 原值。支持编号表格的单元格和明确指定的 PDF 选区。 [规则与样例](docs/stats-check.md) · [公开数据实测](benchmark/stats/RESULTS.md)

## 对比两份 CSV

可以用 `id` 等单列主键，也可以重复传入 `--key` 组成复合主键。在源码目录运行下面的样例，或换成自己的两份文件。

```bash
paperproof compare-csv examples/metrics-before.csv examples/metrics-after.csv \
  --key dataset --key model --metric accuracy --metric latency_ms \
  --tolerance accuracy=0.002 --tolerance latency_ms=0.1 -o proof-report/csv
```

打开 `proof-report/csv/index.html` 可以查看新增、删除、重复主键和数值变化，每项都附有原始行号。样例报告一条新增、一条删除和两处数值变化。另有一处延迟变化恰好为 0.1 ms，在设置的容差内。

工具按十进制精确比较，允许行列重排。主键重复时列出两侧相关行号，留给人工确认。 [命令与输入格式](docs/csv-comparison.md) · [公开数据实测](benchmark/csv/RESULTS.md)

## 用结果数据核对 PDF

运行 `paperproof data-template paper.pdf` 导出表号和行列名，从实验数据填入期望值，再运行 `paperproof check-data paper.pdf evidence.csv`。加 `-o` 可生成报告，高亮 PDF 原格并附上 CSV 行号。 [使用说明](docs/data-check.md)

## 搭配 AI 和 Agent

能运行本地命令的 Agent 或脚本可以直接读取 JSON。

```bash
paperproof --json "作者稿.pdf" "出版校样.pdf"
paperproof compare-csv 旧结果.csv 新结果.csv --key id --metric score --json --limit 50
paperproof check-stats 论文.pdf 结果.csv 规则.json --json
paperproof check-consistency 论文.pdf 关联.json --json
paperproof discover-links 论文.pdf --json
```

PDF 结果包含两侧物理页码和框选坐标。总结时一起查看 `status`、`review_required` 和覆盖范围。运行 `paperproof --schema` 或 `paperproof compare-csv --schema` 可查看输出格式。

支持本地 MCP 的客户端可安装 `mcp` 扩展，并配置 `paperproof-mcp --root /输入文件目录`。用 `discover_links` 展示候选和范围选项，再把用户确认的 ID 交给 `check_candidates`。服务器也提供原有的 PDF、CSV 和统计核对工具。 [接入说明](docs/agent.md) · [可复制的 Agent 工作流](skills/paperproof/SKILL.md)

## 实测结果

| 测试范围 | PaperProof 结果 |
|---|---|
| 四对 arXiv 原始版本，人工抽查 53 个单元格 | **14/14** 处真实数值变化均定位到两份 PDF 的原格。抽查范围内 **0** 条错误数值告警，PDF_Diff 也定位到全部 14 处变化。 |
| 六对预设变化的合成文档 | **12/12** 处变化全部定位，涵盖数值、单位和负号。 |
| 三套公开 CSV 数据 | 独立的精确算术核验与 NASA GISTEMP、OWID Energy 和约翰斯·霍普金斯大学 CSSE 数据上的逐项输出一致。对 CSSE 另用较粗的国家字段作主键，共识别出 **11** 个冲突键。 [实测细节](benchmark/csv/RESULTS.md) |
| 四组公开 PDF 和源数据，117 项统计声明 | 独立核对了复算值和原页定位。95 项一致，18 项与输入值存在差异，4 项待核对。额外设置的三个错误对照全部检出。 [统计口径实测](benchmark/stats/RESULTS.md) |
| 四篇公开论文，九组已确认的跨章节关联 | 九组均一致，全部定位到两处原文。三个故意错配检出，两个不明确的关联留待人工确认。 [内部一致性实测](benchmark/consistency/RESULTS.md) |
| 公开论文自动关联 | 上轮五篇盲测的关联从 **4/18 提至 15/18**，HRViT 两条误报均已修复。32 篇回归中已找回的关联全部保留。五篇新论文两版均为 **8/16**。 [实测记录](benchmark/discovery/RESULTS.md) |

真实样例还覆盖了一张连续三页的续表。完全无横线的对照另用 LiveBench 的 PDF 制作，单独计分。以上是对列出样例的实测。 [方法与完整结果](benchmark/real/RESULTS.md) · [核查记录](benchmark/real/audit.json)

## 核对范围

- 有文本层和编号表题的 PDF，覆盖部分全边框、三线表和无横线表格。
- 表格换页、行列重排。行名和表头能可靠对齐时，可以合并部分续表。
- 数值、负号与常见单位，包括列标题中的单位。

报告没有变化时，先查看覆盖范围。扫描件、重名行列、复杂合并单元格和无法配对的表格仍可能需要人工审阅。报告给出两个版本的差异，方便作者确认哪个值正确。

## 贡献样例

欢迎提供一对可分享的文件，标明预期变化及页码或行号。CSV 样例可以附上主键和指标列。文件不便公开时，也可以提交类似的合成样例。 [现有 PDF 样例](benchmark/fixtures/ground_truth.json) · [扩展方向](docs/roadmap.zh-CN.md)

PaperProof 采用 [MIT 许可证](LICENSE)。 [第三方许可说明](THIRD_PARTY_NOTICES.md)
