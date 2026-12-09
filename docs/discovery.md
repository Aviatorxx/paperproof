# Discover linked numbers · 自动寻找数字关联

Start with a text-based PDF. PaperProof proposes pairs across the abstract, body, figure captions, table captions, and cells, with snippets, page numbers, highlights, and its matching evidence.

输入带文本层的 PDF。PaperProof 会找出摘要、正文、图注、表注和表格单元格中的可能关联，附上原文、两处页码、高亮和匹配依据。

```bash
paperproof discover-links paper.pdf -o proof-report/links
```

Open `proof-report/links/index.html`. Expand a candidate, check that both locations describe the same result, and tick the pairs you want to verify. Click **导出所选关联** to download the selection, then run the check with its saved path.

打开 `proof-report/links/index.html`。展开候选，确认两处确实指同一个结果后勾选。点击 **导出所选关联**，用下载的文件运行核对。

Under **范围待确认**, compare the model variant, training settings, decoder and evaluation scale. Choose one option per group when the paper provides enough evidence. The default selection leaves the group open.

在 **范围待确认** 中比对模型变体、预训练、解码器及评估尺度。原文依据充分时，每组选一项。默认保留待确认。

```bash
paperproof check-candidates paper.pdf paperproof-selection.json -o proof-report/confirmed
```

The confirmation report uses the original consistency checker. It checks values and units, and checks denominators and improvement basis when the candidate evidence provides those locators. The selection is tied to this exact PDF. After the PDF changes, generate a fresh review.

确认后调用原有的一致性检查，核对数值、单位及候选能定位到的分母与提升口径。确认文件绑定这份 PDF，换稿后重新扫描。

## How to interpret candidates · 怎样读候选

- **Matching evidence.** Candidates rely on the metric label, model or dataset identifiers, and shared context. Numeric equality is excluded from ranking, so a changed value can still be proposed.
- **Ambiguity.** A shared model family, competing rows, a missing scope label, or a qualified number such as “below 65%” is flagged for review. A bound can still be found in both places while its point-value check stays unresolved.
- **Grouped headings.** On supported layouts, the report gives the parent dataset and leaf metric. Explicit single-scale and multi-scale mIoU headings distinguish columns where the PDF provides enough layout evidence. The report also resolves supported class-count headings, including 59- and 60-class mIoU and prose that pairs class counts and scores with “respectively”. Explicit inference steps narrow the set of candidate rows. When only the step is stated, scale alternatives may remain for review.
- **Scores by model setting.** For an ordered score list, the scanner can use the stated backbone order to assign each number to its row. In supported fine-tuning tables it can use the FGVC mean heading and the pretrained backbone to locate an aggregate score. When the prose omits a scale or training setting, check the available scope options.
- **Sample counts.** Prose, table captions and table cells use the printed dataset and split. A caption-derived count is scoped to the table it describes. Check the destination split when a paper constructs a validation set from training examples.
- **Relative gains.** Ordered lists use the named metric order and baseline. A single average can link through an explicit average-gain heading or a symbol that the paper defines as average relative gain. Confirm the baseline and averaging scope.
- **Coverage.** This version recognizes common research metrics in readable text and recognizable tables. Complex comparative prose, unlabelled values, OCR-only pages, and some multi-level tables may be missed. The report gives the candidate count and any display limit. Use [manual linking](consistency.md) for known relationships the scanner misses.

候选依据是指标名、模型或数据集标识及共享上下文。数值相等不参与匹配排序，数值改动仍可被发现。只对上模型系列、存在多条竞争候选、缺少范围信息或原文为约数与上限时，会标为待核对。复杂比较句、无标签数字、扫描页及部分多层表头可能漏报，已知的遗漏可通过[手动关联](consistency.md)补充。

在支持的表格里，多层表头报告会显示父级数据集、指标和明确标出的评估尺度或类别数。正文和表格提供足够依据时，可分别关联 59 类和 60 类的结果。表注的样本数只与所属表格关联。从训练集抽样构成验证集时，确认目标是验证集。单项平均相对提升可通过表头或论文定义的符号关联，需人工确认比较基线与平均口径。正文按明确的骨干网络顺序列出分数时，可依次定位各行。FGVC 平均准确率可按表头和预训练骨干网络定位。明确写出的推理步数可筛选表格行。原文缺少评估尺度时，保留同一步数下的尺度选项。

## Agent and automation · Agent 接入

```bash
paperproof discover-links paper.pdf --json --limit 50
paperproof discover-links --schema
paperproof check-candidates paper.pdf --id CONFIRMED_ID --json
```

The read-only MCP tools are `discover_links(paper_pdf, limit=50)` and `check_candidates(paper_pdf, confirmed_ids)`. Present the options inside `scope_groups` alongside `candidates`, with their evidence and two original locations. Every ID requires explicit confirmation, with at most one ID per scope group. Check `candidates_omitted` and `scope_options_omitted` for truncation. The limit applies across both sets and can be raised to 500.

Discovery mentions may include `evaluation_scale`, `configuration`, `split`, `class_count`, `inference_steps`, and `backbone`. They can use the `table_caption` role. Pair evidence can include `shared_evaluation_scale`, `shared_class_count`, `shared_inference_steps`, and `shared_backbone`. Display both numbers and both locations even when the physical page numbers coincide.

A confirmed location still needs unit review when prose prints a percentage and the table supplies no unit. Preserve the `needs_review` verdict in Agent summaries for that case.

只读 MCP 提供 `discover_links` 和 `check_candidates`。展示 `candidates` 和 `scope_groups` 内选项的 ID、两处原页、匹配依据及待确认原因。出现 `backbone` 或 `shared_backbone` 时，展示对应的骨干网络。每个 ID 都要经用户确认，每个范围组最多确认一项。通过 `candidates_omitted` 和 `scope_options_omitted` 检查截断。两类候选共享输出上限，最高可设为 500。

[Public paper audit · 公开论文漏报与误报实测](../benchmark/discovery/RESULTS.md) · [MCP setup · MCP 配置](agent.md)
