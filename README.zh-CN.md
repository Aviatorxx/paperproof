<h1 align="center"><img src="docs/assets/paperproof-cover.webp" width="1180" alt="PaperProof 论文校样检查器"></h1>

<p align="center"><strong>论文交稿前，把数字核对到原页。</strong></p>

<p align="center">对比两版校样，核对论文里的重复数字，也能复算统计值和检查实验数据。所有核对在本机完成，结果可定位到 PDF 原页或 CSV 原始行。</p>

<p align="center">
  <a href="README.md">English</a> · <strong>简体中文</strong> · <a href="#快速开始">快速开始</a> · <a href="#搭配-ai-和-agent">AI 与 Agent</a> · <a href="#实测结果">实测结果</a> · <a href="https://github.com/Aviatorxx/paperproof/releases/latest">最新发布</a>
</p>

## 快速开始

用 [uv](https://docs.astral.sh/uv/getting-started/installation/) 安装，再打开内置样例。

```bash
uv tool install https://github.com/Aviatorxx/paperproof/releases/download/v0.12.0/paperproof_cli-0.12.0-py3-none-any.whl
paperproof --demo -o proof-report
```

打开 **`proof-report/index.html`**。样例会报告数值变化、负号丢失和单位变化各一处。核对自己的文件时，先传作者稿，再传出版校样。

```bash
paperproof "作者稿.pdf" "出版校样.pdf" -o proof-report
```

[![实际报告在作者稿第 1 页高亮 18 mW，在校样第 2 页高亮 18 MW](docs/assets/proof-comparison.png)](docs/assets/proof-comparison.png)

*实际样例报告。表格移到第 2 页，行列也重新排序。展开单位变化，就能对照高亮位置并打开两份 PDF 的对应原页。*

<details>
<summary>用 pip 安装或从源码安装</summary>

在 Python 3.11+ 虚拟环境里运行 `python -m pip install /文件路径/paperproof_cli-0.12.0-py3-none-any.whl`。从源码目录安装可运行 `uv tool install .` 或 `python -m pip install .`。

安装完成后可离线核对。保持报告和源 PDF 的相对位置，原页链接就能继续使用。

</details>

## 按场景选择

| 手上的材料 | 可以核对什么 |
| --- | --- |
| **两版 PDF** | 对齐表格后检查数值、单位和负号，并定位到两份原稿。 [版本对比实测](benchmark/real/RESULTS.md) |
| **一篇论文** | 找出摘要、正文、图注和表格里可能指向同一结果的数字。 [自动关联说明](docs/discovery.md) |
| **两份 CSV** | 按主键查新增、删除和重复，按指标容差查数值变化。 [CSV 对比说明](docs/csv-comparison.md) |
| **论文和源数据** | 重算百分比和提升幅度，或拿 CSV 的期望值核对指定 PDF 单元格。 [统计口径](docs/stats-check.md) · [表格核对](docs/data-check.md) |

### 核对论文内部一致性

```bash
paperproof discover-links 论文.pdf -o proof-report/links
```

打开 **`proof-report/links/index.html`**，对照匹配依据和两处原页，勾选同一结果并导出确认文件。如果同组涉及不同模型、预训练或评估设置，等原文依据充分时再选一项。

```bash
paperproof check-candidates 论文.pdf paperproof-selection.json -o proof-report/confirmed
```

确认后的报告会核对数值、单位，并在证据可定位时核对分母和提升口径。 [候选确认与覆盖范围](docs/discovery.md)

<details>
<summary>对比实验结果，或从源数据复算百分比</summary>

两份 CSV 用相同的主键列。复合主键可重复传入 `--key`，容差按各指标自身单位设定。

```bash
paperproof compare-csv 旧结果.csv 新结果.csv --key dataset --key model \
  --metric accuracy --metric latency_ms --tolerance latency_ms=0.1 -o proof-report/csv
```

统计核对规则指定分子、分母、基线和小数位数。从 60% 到 66%，提升了 **6 个百分点**，相对提升是 **10%**。

```bash
paperproof check-stats 论文.pdf 结果.csv 规则.json -o proof-report/stats
```

[CSV 示例](docs/csv-comparison.md) · [统计规则示例](docs/stats-check.md)

</details>

## 搭配 AI 和 Agent

**命令行。** 用 `--json` 获取结构化结果，用 `--schema` 查看字段。PDF 结果含原页和框选坐标，CSV 结果含原始行号。

```bash
paperproof discover-links 论文.pdf --json --limit 50
```

**MCP。** 安装可选的 `mcp` 扩展，用 `paperproof-mcp --root` 指定稿件目录。先展示候选、范围选项和两处原页，再把用户确认的 ID 交给 `check_candidates`。总结前查看覆盖范围和被截断的候选数。 [接入说明](docs/agent.md) · [可复制的 Agent 工作流](skills/paperproof/SKILL.md)

## 实测结果

| 样例 | 实测结果 |
| --- | --- |
| **四对 arXiv 真实版本** | PaperProof 和 PDF_Diff 都定位到 **14/14** 处已核实的数值变化。PaperProof 在人工核对的 53 格中有 **0 条**错误数值告警。 [PDF 实测](benchmark/real/RESULTS.md) |
| **六对合成校样** | 定位了 **12/12** 处预设变化，涵盖数值、单位和正负号。 [样例与标注](benchmark/fixtures/ground_truth.json) |
| **论文内部自动关联** | v0.12.0 在上轮五篇盲测中从 **4/18 提升到 15/18**。五篇新论文两版均找回 **8/16**。 [漏报、误报与待确认项](benchmark/discovery/RESULTS.md) |
| **公开数据和已确认关联** | 三套 CSV 的逐项结果与独立精确算术核验一致。另对 **117 项**统计声明做了复算，并核对了 **9 组**已确认的跨章节关联。 [CSV](benchmark/csv/RESULTS.md) · [统计](benchmark/stats/RESULTS.md) · [内部一致性](benchmark/consistency/RESULTS.md) |

**报告为空时，先看覆盖范围。** 支持带文本层和编号表题的 PDF，包括部分无横线表格和续表。扫描件、难以读取的单元格、复杂合并表头和含糊的标签可能需要人工核对。 [自动关联覆盖范围](docs/discovery.md#how-to-interpret-candidates--怎样读候选) · [PDF 实测方法](benchmark/real/RESULTS.md)

## 贡献样例

欢迎提供可分享的小型 PDF 或 CSV，附上预期结果和原始页码或行号。稿件不便公开时，也可以提交相同版式的合成样例。 [提交 Issue](https://github.com/Aviatorxx/paperproof/issues/new) · [现有样例](benchmark/fixtures/ground_truth.json) · [扩展方向](docs/roadmap.zh-CN.md)

[MIT 许可证](LICENSE) · [第三方许可说明](THIRD_PARTY_NOTICES.md)
