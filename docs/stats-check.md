# Check statistical claims · 核对统计口径

`check-stats` reads a PDF, one source CSV, and a JSON rules file. Each rule links one PDF value to the numerator and denominator in a named CSV record. For changes, it also links the baseline record. The report keeps both source rows and the physical PDF page.

`check-stats` 读取 PDF、源数据 CSV 和规则 JSON。每条规则给出 PDF 目标、源数据里的分子与分母。计算提升时再指定基线。报告保留两侧源数据行号和 PDF 物理页码。

## Try the sample · 跑通样例

From the repository checkout, run the command below. It checks three cells on page 2 of the bundled synthetic PDF and returns two matches and one mismatch.

在源码目录运行下面的命令。内置合成样例核对第 2 页的三个值，预期两项一致、一项不一致。

```bash
paperproof check-stats src/paperproof/demo/proof.pdf \
  examples/stats-data.csv examples/stats-rules.json -o proof-report/stats
```

## Specify the calculation · 声明统计口径

Each operand names a CSV key and two columns. Reference a single aggregate row per operand. For per-example datasets, export the counts first. Use exact, unrounded operands when available. The CSV uses UTF-8, and composite keys are supported.

每个操作数指定一个 CSV 主键和两列。逐样本结果可先按实际统计口径汇总为分子和分母，再导出为 CSV。优先用未舍入的源数据。支持 UTF-8 和复合主键。

| Operation | Formula using rates `r = numerator / denominator` | From 60% to 66% |
|---|---|---|
| `percentage` | `100 × current` | `66%` |
| `percentage_points` | `100 × (current − baseline)` | `6 pp` |
| `relative_change` | `100 × (current / baseline − 1)` | `10%` |

Set `decimals` from 0 to 12. Calculation uses exact ratios and rounds the final result once, with halves away from zero. The rules compare numeric values, including the reported unit when readable. Trailing zeros are interchangeable. Zero denominators, a zero baseline for relative change, missing keys, and duplicated keys require review.

用 `decimals` 指定 0 至 12 位小数。计算使用精确分数，只在最后一步四舍五入，正负数遇到刚好一半时都远离 0。末尾补零不影响相等判断。零分母、相对变化的零基线、缺失主键和重复主键都会进入待核对。

For percentage claims printed as a ratio such as `0.66`, set `"display": "fraction"`. Percentage-point differences normally display as `pp`. If a paper explicitly labels a column as an absolute change and prints `%` beside the number, set `"display": "percent"` on the `percentage_points` rule. The result still identifies the operation and canonical unit as percentage points. A bare PDF number uses the rule's display convention.

百分比以 `0.66` 这类比例印刷时，设 `"display": "fraction"`。百分点默认用 `pp`。论文明确标注为绝对变化却在格内写 `%` 时，可以对 `percentage_points` 规则设 `"display": "percent"`，计算口径仍为百分点。PDF 只印数字时使用规则指定的显示约定。

## Locate the PDF value · 定位 PDF 原值

For a numbered table, use a target with `table`, `row`, and `column`. Run `paperproof data-template paper.pdf` to list recognized labels. For a text-based PDF with complicated tables or inline values, use an explicit region.

编号表格优先用 `table`、`row`、`column` 定位，运行 `paperproof data-template paper.pdf` 可以查看识别出的标签。复杂表格或正文数字可以指定原页选区。

```json
{"page": 9, "bbox": [414, 123.2, 441, 131.7], "label": "Table 4 / absolute improvement"}
```

The coordinates are PDF points from the top-left, in the order `x0, top, x1, bottom`. Count pages from 1, including the cover. Enclose one complete printed number and its unit when present. Regions that cut a word, contain multiple lines, or yield unreadable text require review.

选区单位是 PDF 点，坐标从页面左上角计，顺序为 `x0, top, x1, bottom`。物理页从 1 计数并包含封面。框住一个完整数值及其单位，切断文字、框入多行或无法读取时会提示人工核对。

## Use with an Agent · Agent 接入

```bash
paperproof check-stats paper.pdf results.csv rules.json --json
paperproof check-stats --rules-schema
paperproof check-stats --schema
```

The read-only MCP tool is `check_stats` with `paper_pdf`, `data_csv`, and `rules_json`. Each result contains the PDF page and box, the exact and rounded calculations, and source filenames, keys, line numbers, and operand values. Review `status`, `checks[*].issues`, and `review_required` before drawing conclusions. A difference is evidence against the supplied formula and operands, and can reflect previously rounded inputs or differences in data revisions.

只读 MCP 工具为 `check_stats`，参数为 `paper_pdf`、`data_csv` 和 `rules_json`。结果附有原页和坐标、精确与舍入值，以及数据文件名、键、行号和操作数。总结前读取 `status`、`checks[*].issues` 和 `review_required`。不一致可能来自输入已经舍入、数据版本差异或声明的统计口径，需要回到来源判断。

[Example rules · 样例规则](../examples/stats-rules.json) · [MCP setup · MCP 配置](agent.md) · [Public data tests · 公开样例实测](../benchmark/stats/RESULTS.md)
