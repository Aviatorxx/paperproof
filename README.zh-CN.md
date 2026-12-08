# PaperProof · 论文校样检查器

**找出论文表格里改动的数字，并跳到两个版本的原页。**

PaperProof 用于核对作者稿和出版校样。它按表号、行名和列名对齐单元格，标出数值、单位和负号的变化，并高亮两份 PDF 中的对应位置。整个比对在本机完成，无需模型或 API 密钥。

[English](README.md) · **简体中文** · [快速开始](#快速开始) · [AI 与 Agent](#搭配-ai-和-agent) · [实测结果](#实测结果) · [发布版本](https://github.com/Aviatorxx/paperproof/releases)

![PaperProof 在作者稿第 1 页和校样第 2 页高亮 18 mW 到 18 MW 的单位变化](docs/assets/proof-comparison.png)

*内置样例中的表格移到了第 2 页，行列顺序也变了。PaperProof 仍能找到 `North / Power`，并高亮 `18 mW → 18 MW`。*

## 快速开始

用 [uv](https://docs.astral.sh/uv/getting-started/installation/) 安装发布包并运行内置样例。

```bash
uv tool install https://github.com/Aviatorxx/paperproof/releases/download/v0.2.0/paperproof_cli-0.2.0-py3-none-any.whl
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

## 搭配 AI 和 Agent

能运行本地命令的 Agent 或脚本可以直接读取 JSON。

```bash
paperproof --json "作者稿.pdf" "出版校样.pdf"
```

每条结果包含行名、列名、旧值、新值、两侧物理页码和框选坐标。`status` 区分发现变化、已核对范围内无变化、覆盖不足和运行失败。总结结果时同时查看 `review_required` 和各表覆盖范围。运行 `paperproof --schema` 可查看输出格式。

支持本地 MCP 的客户端可用 `uv tool install '.[mcp]'` 安装，再配置 `paperproof-mcp --root /稿件目录`。只读工具 `compare_pdfs` 会返回相同的比对证据。 [接入说明](docs/agent.md) · [可复制的 Agent 工作流](skills/paperproof/SKILL.md)

## 实测结果

| 测试范围 | PaperProof 结果 |
|---|---|
| 四对 arXiv 原始版本，人工抽查 53 个单元格 | **14/14** 处真实数值变化均定位到两份 PDF 的原格。抽查范围内 **0** 条错误数值告警，PDF_Diff 也定位到全部 14 处变化。 |
| 六对预设变化的合成文档 | **12/12** 处变化全部定位，涵盖数值、单位和负号。 |

真实样例还覆盖了一张连续三页的续表。完全无横线的对照另用 LiveBench 的 PDF 制作，单独计分。以上是对列出样例的实测。 [方法与完整结果](benchmark/real/RESULTS.md) · [核查记录](benchmark/real/audit.json)

## 核对范围

- 有文本层和编号表题的 PDF，覆盖部分全边框、三线表和无横线表格。
- 表格换页、行列重排。行名和表头能可靠对齐时，可以合并部分续表。
- 数值、负号与常见单位，包括列标题中的单位。

报告没有变化时，先查看覆盖范围。扫描件、重名行列、复杂合并单元格和无法配对的表格仍可能需要人工审阅。报告给出两个版本的差异，方便作者确认哪个值正确。

## 贡献样例

欢迎提供一对可分享的 PDF，附上表号、行列名、两版页码和预期变化。稿件不便公开时，可以用相同版式做一个小的合成样例。 [现有合成样例](benchmark/fixtures/ground_truth.json)

PaperProof 采用 [MIT 许可证](LICENSE)。 [第三方许可说明](THIRD_PARTY_NOTICES.md)
