# Check consistency within a paper · 论文内部数字一致性

`check-consistency` checks claims that refer to the same metric in an abstract, body paragraph, figure caption, or table. It compares their printed values and reports both physical PDF pages. A rule can also check the denominator and improvement basis.

`check-consistency` 用于核对摘要、正文、图注和表格中引用的同一指标。它比较原值并附上两处 PDF 物理页码。规则还可核对分母和提升口径。

## Find and link mentions · 找候选并确认关联

```bash
paperproof find-mentions paper.pdf 'top-1 accuracy' --json
paperproof data-template paper.pdf
paperproof check-consistency paper.pdf links.json -o proof-report/consistency
```

Phrase search returns text snippets with page numbers and boxes. Use it to find candidates, then check that the statements refer to the same dataset, run, setup, and metric. Set `confirmed` to true only for a verified association. The report leaves unconfirmed associations, ambiguous anchors, unreadable values, and qualified figures such as “about 65%” for manual review.

候选搜索返回原文片段、页码和坐标。配对前，应确认两处指同一数据集、运行版本、设置和指标。确认后才填 `"confirmed": true`。未确认的关联、多处命中的锚点、不可读数值和“约 65%”等带限定的数值会保留给人工核对。

## Example links file · 关联文件样例

The following rule checks a value in the abstract of the published EfficientNet PDF against its Table 2. The optional `within` box confines the text anchors to the left column and allows them to span lines.

下方规则核对 EfficientNet 正式版的摘要与表 2。`within` 将锚点限制在左栏，并允许跨行查找。 [Original PDF · 论文原件](https://proceedings.mlr.press/v97/tan19a/tan19a.pdf)

```json
{
  "checks": [
    {
      "id": "EfficientNet-B7 ImageNet top-1",
      "confirmed": true,
      "left": {
        "role": "abstract",
        "target": {
          "page": 1,
          "before": "state-of-the-art",
          "after": "top-1 /",
          "within": [70, 410, 286, 451]
        }
      },
      "right": {
        "role": "table",
        "target": {"table": "2", "row": "EfficientNet-B7", "column": "Top-1 Acc."}
      }
    }
  ]
}
```

Roles are `abstract`, `body`, `figure_caption`, or `table`. Use literal `before` and `after` anchors around the complete number and its unit. Without `within`, the anchors must resolve on one visual line segment. A `page` plus `bbox` can select one complete number directly. Boxes are `[x0, top, x1, bottom]` in PDF points from the top left. Page numbers start at 1 and include the cover.

角色用 `abstract`、`body`、`figure_caption` 或 `table`。文字锚点要夹住完整的数值和单位。未指定 `within` 时，两侧锚点需在同一段可视行内，也可用 `page` 和 `bbox` 直接框住完整数值。坐标顺序为 `[x0, top, x1, bottom]`，从左上角以 PDF 点计量，页码从 1 起并包含封面。

## Compare units, denominators, and improvement basis · 核对单位、分母和提升口径

| Dimension | Rule / 规则 |
|---|---|
| `value` | Exact decimal comparison by default. An optional `"tolerance": "0.1"` sets an inclusive absolute tolerance in the same unit. 默认精确比较，可选同单位下的绝对容差。 |
| `unit` | Compare explicit units from the values or table headings. If a bare value has a verified display convention, declare it with `display_unit`. A declared unit is labeled in the result. 对照格内或表头单位。裸值的显示单位有明确依据时，可以声明 `display_unit`，结果会标明单位来自规则。 |
| `denominator` | Under both sides, add a `denominator` locator for the printed count. Equality here covers the counts. 两侧分别用 `denominator` 指向原文里的计数，该项核对的是分母数值。 |
| `basis` | Under each side, point `basis` to a literal cue such as `{"page": 9, "quote": "relative improvement"}`. Percentage points and relative change are separate bases. A percent sign alone leaves the basis unresolved. 两侧分别用 `basis` 指向原文的口径线索。百分点和相对提升分开判断，仅凭百分号会留待确认。 |

The default `compare` list is `["value", "unit"]`. Use `["value", "unit", "denominator", "basis"]` to check all four. Requested denominator or basis checks and the display units must resolve and agree before the numeric comparison can give a verdict. The report still shows the two original values and the evidence of the context difference.

默认比较数值与单位。要检查四项，设 `"compare": ["value", "unit", "denominator", "basis"]`。单位、指定的分母或提升口径有差异或待确认时，工具会暂缓给出数值结论，报告仍会保留两处原值和口径证据供回查。

## Agent and JSON · Agent 接入

```bash
paperproof check-consistency --links-schema
paperproof check-consistency --schema
paperproof check-consistency paper.pdf links.json --json
```

Use the read-only MCP tools `find_mentions` and `check_consistency`. The latter takes `paper_pdf` and `links_json` and returns the same evidence as the CLI. Read each pair's `comparisons` and the overall `review_required`; cite both page numbers and the evidence for any dimension that differs. Coverage is limited to linked claims.

只读 MCP 提供 `find_mentions` 和 `check_consistency`。核对工具接收 `paper_pdf` 和 `links_json`，输出与命令行相同。总结时查看各维度的 `comparisons` 与全局的 `review_required`，引用两处页码及口径证据。覆盖范围是规则中明确关联的项目。

[MCP setup · MCP 配置](agent.md) · [Public paper evaluation · 公开论文复测](../benchmark/consistency/RESULTS.md)
