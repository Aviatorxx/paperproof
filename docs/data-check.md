# Check a paper against its data · 用数据核对论文

PaperProof v0.3.0 checks selected cells in a PDF against expected values in a CSV. It uses the same table extraction and page highlighting as the PDF comparison. [Installation](../README.md#quick-start)

从 v0.3.0 起，可以用 CSV 的期望值核对 PDF 的指定单元格，沿用原有表格识别和原页高亮。 [安装](../README.zh-CN.md#快速开始)

## Try the sample · 运行样例

```bash
paperproof check-data src/paperproof/demo/proof.pdf examples/results.csv -o proof-report/data
```

Open `proof-report/data/index.html`. The sample contains one match within tolerance, three mismatches, and one unmapped row. The report points to the PDF page and the CSV line.

打开 `proof-report/data/index.html`。样例包含一项在容差内一致、三项不一致以及一项无法对齐。报告给出 PDF 原页和 CSV 行号。

## Use your own results · 换成自己的数据

```bash
paperproof data-template "paper.pdf" --table S1 > evidence.csv
paperproof check-data "paper.pdf" evidence.csv --json
paperproof check-data --schema
```

Fill `value` and optionally `unit` and `tolerance` from your experiment or dataset. The template supplies only the table, row and column labels. You can remove entries outside the review scope or generate the CSV directly from analysis code.

模板只预填表号、行名和列名。请从实验结果填入 `value`，并按需填写 `unit` 和 `tolerance`。可删掉本次无需核对的行，也可以让分析脚本直接导出相同格式。

| CSV field | Meaning / 含义 |
|---|---|
| `table`, `row`, `column` | Table ID such as `S1`, row name and column name as printed. 表号、行名、列名。使用 `S1`、`2` 等编号。 |
| `value` | Expected signed value, optionally with an inline unit. 期望值，保留正负号，可内联单位。 |
| `unit` | Optional unit when `value` does not include it. Both locations may also contain the same unit. `value` 未带单位时可单独填写，两处都有时应一致。 |
| `tolerance` | Optional absolute tolerance in the same unit. `0.1` with `%` means 0.1 percentage points. 默认精确比较数值，百分比单位下 `0.1` 代表 0.1 个百分点。 |

Unit mismatches are reported before numeric comparison. Sign checks remain active even when magnitudes are within tolerance. Unreadable or unmapped entries are recorded as `needs_review`. The file uses UTF-8 and accepts an optional BOM. CSV format errors exit with code `2`. Successful checks exit with `0`, so a caller should read `status` and `metrics` for the outcome.

遇到单位不同时，先报告单位差异。数值容差不会掩盖负号变化。读不到或配不上的条目标为 `needs_review`。CSV 使用 UTF-8，可以带 BOM。格式错误返回 `2`，核对执行成功返回 `0`，Agent 应读取 `status` 和 `metrics` 判断结果。

The MCP server also exposes `check_pdf_data` with `paper_pdf` and `evidence_csv` parameters. It returns the same structured data and reads files under its configured root.

MCP 提供 `check_pdf_data`，参数为 `paper_pdf` 和 `evidence_csv`。它在配置的文件目录内只读核对，并返回同样的结构化结果。
