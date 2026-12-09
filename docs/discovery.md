# Discover linked numbers · 自动寻找数字关联

Start with a text-based PDF. PaperProof proposes pairs across the abstract, body, figure captions, and tables, with snippets, page numbers, highlights, and its matching evidence.

输入带文本层的 PDF。PaperProof 会找出摘要、正文、图注和表格中的可能关联，附上原文、两处页码、高亮和匹配依据。

```bash
paperproof discover-links paper.pdf -o proof-report/links
```

Open `proof-report/links/index.html`. Expand a candidate, check that both locations describe the same result, and tick the pairs you want to verify. Click **导出所选关联** to download the selection, then run the check with its saved path.

打开 `proof-report/links/index.html`。展开候选，确认两处确实指同一个结果后勾选。点击 **导出所选关联**，用下载的文件运行核对。

Under **范围待确认**, compare the model variant and pretraining settings. Choose one option per group when the paper provides enough evidence. The default selection leaves the group open.

在 **范围待确认** 中比对模型变体和预训练设置。原文依据充分时，每组选一项。默认保留待确认。

```bash
paperproof check-candidates paper.pdf paperproof-selection.json -o proof-report/confirmed
```

The confirmation report uses the original consistency checker. It checks values and units, and checks denominators and improvement basis when the candidate evidence provides those locators. The selection is tied to this exact PDF. After the PDF changes, generate a fresh review.

确认后调用原有的一致性检查，核对数值、单位及候选能定位到的分母与提升口径。确认文件绑定这份 PDF，换稿后重新扫描。

## How to interpret candidates · 怎样读候选

- **Matching evidence.** Candidates rely on the metric label, model or dataset identifiers, and shared context. Numeric equality is excluded from ranking, so a changed value can still be proposed.
- **Ambiguity.** A shared model family, competing rows, a missing scope label, or a qualified number such as “below 65%” is flagged for review. A bound can still be found in both places while its point-value check stays unresolved.
- **Grouped headings.** On supported layouts, the report gives the parent dataset heading and the leaf metric. Check the model, dataset, pretraining and input size before selecting an option.
- **Sample counts.** Prose and table candidates use the printed dataset label and split, including some headings that put the split above a parenthesized count. Verify sampling, filtering and model-specific scope before confirming.
- **Relative gains.** Ordered lists use the named metric order and baseline. A single average can link through an explicit average-gain heading or a symbol that the paper defines as average relative gain. Confirm the baseline and averaging scope.
- **Coverage.** This version recognizes common research metrics in readable text and recognizable tables. Complex comparative prose, unlabelled values, OCR-only pages, and some multi-level tables may be missed. The report gives the candidate count and any display limit. Use [manual linking](consistency.md) for known relationships the scanner misses.

候选依据是指标名、模型或数据集标识及共享上下文。数值相等不参与匹配排序，数值改动仍可被发现。只对上模型系列、存在多条竞争候选、缺少范围信息或原文为约数与上限时，会标为待核对。复杂比较句、无标签数字、扫描页及部分多层表头可能漏报，已知的遗漏可通过[手动关联](consistency.md)补充。

多层表头报告会显示父级数据集和指标。样本数按数据集及训练、验证、测试切分关联，确认前应核对抽样与筛选范围。单项平均相对提升可通过表头或论文定义的符号关联，需人工确认比较基线与平均口径。

## Agent and automation · Agent 接入

```bash
paperproof discover-links paper.pdf --json --limit 50
paperproof discover-links --schema
paperproof check-candidates paper.pdf --id CONFIRMED_ID --json
```

The read-only MCP tools are `discover_links(paper_pdf, limit=50)` and `check_candidates(paper_pdf, confirmed_ids)`. Present the options inside `scope_groups` alongside `candidates`, with their evidence and two original locations. Every ID requires explicit confirmation, with at most one ID per scope group. Check `candidates_omitted` and `scope_options_omitted` for truncation. The limit applies across both sets and can be raised to 500.

只读 MCP 提供 `discover_links` 和 `check_candidates`。展示 `candidates` 和 `scope_groups` 内选项的 ID、两处原页、匹配依据及待确认原因。每个 ID 都要经用户确认，每个范围组最多确认一项。通过 `candidates_omitted` 和 `scope_options_omitted` 检查截断。两类候选共享输出上限，最高可设为 500。

[Public paper audit · 公开论文漏报与误报实测](../benchmark/discovery/RESULTS.md) · [MCP setup · MCP 配置](agent.md)
