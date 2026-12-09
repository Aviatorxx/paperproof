# Automatic link discovery audit · 自动关联实测

We reviewed every emitted candidate in five public PDF versions. Recall was checked against the nine hand-verified, unchanged-paper pairs from the preceding [consistency benchmark](../consistency/RESULTS.md). The candidate audit also includes real matches outside those nine reference pairs. The reference set measures the listed examples, so it gives no estimate of full-paper recall.

逐条人工核对五份公开 PDF 输出的全部候选。漏报以此前独立确认的九组关联为参考，另记录候选中新增发现的正确关联。九组参考用于衡量列出的例子。

| PDF | Reference pairs found | Same point-valued claim | Different scope | Bound |
|---|---:|---:|---:|---:|
| [EfficientNet](https://proceedings.mlr.press/v97/tan19a/tan19a.pdf) | 4/4 | 9 | 0 | 0 |
| [EfficientNetV2](https://proceedings.mlr.press/v139/tan21a/tan21a.pdf) | 2/2 | 5 | 10 | 0 |
| [Do Correctness Probes Transfer?](https://aclanthology.org/2026.aacl-long.227.pdf) | 1/2 | 2 | 0 | 0 |
| [BRAID](https://chentaolue.github.io/pub-papers/tse21_api.pdf) | 0/1 | 0 | 0 | 0 |
| [LiveBench v1](https://arxiv.org/pdf/2406.19314v1) | — | 0 | 0 | 1 |
| Total | **7/9** | **16** | **10** | **1** |

- **Wrong-scope candidates.** The ten EfficientNetV2 distractors linked the wrong model size or training setup. Each was labeled `needs_review`. For instance, an abstract using the family name “EfficientNetV2” has several potential rows in Table 7. The candidate report shows the different named variants, and the reviewer still chooses the relevant one.
- **Missed reference pairs.** The MBPP-test denominator appears in two tables with unlike headings, and BRAID reports the Hit@1 relative change in a prose list and a grouped table. The scanner did not propose either pair. Both are still available to the explicit consistency checker.
- **Qualified value.** The LiveBench abstract and body both state an upper bound. Discovery proposed the two locations and flagged the qualification. Confirming their association preserved the point-value check as `needs_review`.
- **Stale-number control.** In a synthetic PDF, the same named model and metric changed from `66.1%` to `65.1%`. Discovery still proposed the link and the confirmed check found the discrepancy. Another model with the same printed score was excluded.

正确关联样例中，EfficientNet 摘要第 1 页和表 2 第 6 页可定位到同一项 `84.4%`。10 组误配都来自 EfficientNetV2 的模型变体或预训练设置差异，均标为人工核对。两项漏报分别是跨表的 MBPP-test 分母和 BRAID 正文列表到合并表格的相对提升。LiveBench 的阈值条件单独标记为上限，确认关联后仍保留待核对状态。

## Reproduce · 复现

With PaperProof installed, run from the source checkout. The script checks every emitted ID against [the audit](audit.json), replays the earlier reference rules, and verifies the approved checks.

```bash
python3 benchmark/discovery/run.py proof-report/discovery-audit
```
