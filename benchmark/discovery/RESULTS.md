# Automatic link discovery audit · 自动关联实测

PaperProof v0.7.0 recovered all nine previously annotated links in the five-paper regression set, up from seven in v0.6.0. In a separate four-paper blind test, both versions missed all 12 annotated links. The regression supports the targeted changes below. The blind test identifies layouts and claim forms that still need manual links.

五份原样例的九组人工参考关联从 7 组找回到 9 组。另取四份公开论文盲测，新旧两版均漏掉 12 组预先标注的关联。两组样例分别评估已修复场景和新论文上的覆盖。

## Regression · 原样例回归

| PDF | Located reference pairs | Missed references | False flat candidates | Flagged flat candidates | Scope groups / options |
|---|---:|---:|---:|---:|---:|
| [EfficientNet](https://proceedings.mlr.press/v97/tan19a/tan19a.pdf) | 4/4 | 0 | 0 | 6 | 0 / 0 |
| [EfficientNetV2](https://proceedings.mlr.press/v139/tan21a/tan21a.pdf) | 2/2 | 0 | 0 | 0 | 4 / 17 |
| [Do Correctness Probes Transfer?](https://aclanthology.org/2026.aacl-long.227.pdf) | 2/2 | 0 | 0 | 51 | 0 / 0 |
| [BRAID](https://chentaolue.github.io/pub-papers/tse21_api.pdf) | 1/1 | 0 | 0 | 0 | 0 / 0 |
| [LiveBench v1](https://arxiv.org/pdf/2406.19314v1) | — | — | 0 | 1 | 0 / 0 |
| **v0.7.0** | **9/9** | **0** | **0** | **58** | **4 / 17** |
| [v0.6.0](https://github.com/Aviatorxx/paperproof/blob/v0.6.0/benchmark/discovery/RESULTS.md) | **7/9** | **2** | **10** | — | — |

We checked every emitted flat candidate against the paper. Of 82 flat candidates, 81 described the same point-valued claim or sample count, and one LiveBench upper bound remained unresolved after confirmation. The 58 flagged flat candidates include the upper bound and 57 valid pairs with weaker evidence. Four scope groups contained 17 selectable options. Four matched the intended claim and 13 concerned another scope. The nine original references include eight flat candidates and one scope option. Page numbers below refer to the physical PDF pages.

- **Model and pretraining.** EfficientNetV2's 87.3% abstract claim on page 1 has four ImageNet21k options in Table 7 on page 7. The matching one is XL. Scratch-trained rows are excluded. The 85.7% result on page 6 names L, so its group only offers L under the two training settings.
- **Sample denominators.** The MBPP-test reference compares 257 in Table 1, page 2, with 257 in the Qwen3-8B row of Table D2, page 17. The same count in Table D1 is another proposal. PaperProof flags model-stratified counts for confirmation of the sampling scope.
- **Ordered relative gains.** BRAID yielded 20 verified links across four baselines and five named metrics on page 9. The original Hit@1 reference compares the first 4.02% in the BIKER (Method Level) prose list with the relative-improvement row in Table 4. The approved check agreed in value, unit, and improvement basis.

逐项人工核对 82 组普通候选，81 组对应同一数值主张或样本口径，LiveBench 的一组上限在确认后仍待核对。58 组普通候选带待核对标记，其中 57 组经人工核实可对应。EfficientNetV2 另有 4 个互斥组、17 个选项，4 个选项匹配，13 个属于其它范围。两处原漏报分别是 AACL 第 2 页表 1 到第 17 页表 D2 的 MBPP-test 分母，以及 BRAID 第 9 页正文到表 4 的 Hit@1 相对提升。

## Blind test · 盲测

| PDF | Missed / annotated | False alarms | Pending review | Examples missed |
|---|---:|---:|---:|---|
| [ConvNeXt](https://openaccess.thecvf.com/content/CVPR2022/papers/Liu_A_ConvNet_for_the_2020s_CVPR_2022_paper.pdf) | 3/3 | 0 | 0 | XL top-1 on pp. 1, 6, 7. Extraction separated the top-1 metric from the model scope and Table 2's generic `acc.` heading. |
| [Swin Transformer](https://openaccess.thecvf.com/content/ICCV2021/papers/Liu_Swin_Transformer_Hierarchical_Vision_Transformer_Using_Shifted_Windows_ICCV_2021_paper.pdf) | 5/5 | 0 | 0 | Top-1 in Table 1b on p. 6 and ADE20K mIoU in Table 4 on p. 7. The metric and pretraining blocks were not recovered with the table values. |
| [ACL 2024 long.73](https://aclanthology.org/2024.acl-long.73.pdf) | 1/1 | 0 | 0 | Original GSM8K training count on p. 14, repeated in prose and Table 6. Cross-table count discovery uses two table cells. |
| [Lluna v1](https://arxiv.org/pdf/2610.20526v1) | 3/3 | 0 | 0 | Average relative gain of 4.26%, pp. 1, 2, 7 and Table 1 on p. 7. Ordered list recovery requires named metrics and baseline rows. |
| **Each version** | **12/12** | **0** | **0** | Both versions returned zero candidates on all four inputs. |

The [PDF hashes and manually located pairs](holdout-gold.json) were committed before any rule changes. The first blind run used [the frozen implementation](https://github.com/Aviatorxx/paperproof/commit/d71f0cc). A follow-up fixed review eligibility for the original AACL Table D2 regression reference. The same blind outputs were then verified byte for byte. Counts cover the 12 selected references. With no candidates, false alarms and pending review are both zero, and precision is undefined.

盲测 PDF 的哈希和 12 组人工定位记录先于规则改动固定。首轮盲测后，只针对原回归样例补回 AACL 表 D2 的分模型分母候选。最终版在四份盲测 PDF 的输出逐字节一致。两版均未提出任何候选，因此误报和待确认都是 0，无法估计候选准确率。已知关联可用 [手动定位与核对](../../docs/consistency.md) 完成。

## Reproduce · 复现

Install v0.7.0 and run from the source checkout. The script compares candidate IDs with the [regression audit](audit-v0.7.0.json), matches earlier manually linked locations, rechecks the confirmed dimensions, and repeats the blind audit. Pass `--baseline /path/to/v0.6.0/paperproof` to re-run v0.6.0 on the blind inputs.

```bash
python3 benchmark/discovery/run.py proof-report/discovery-audit
```
