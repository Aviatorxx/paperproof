# Automatic discovery audit · 自动关联实测

PaperProof v0.11.0 retained all **63/83** pinned references previously found in a 27-paper replay. On the five papers from v0.10.0's blind tests, it reduced other-scope options from **108 to 48** while retaining all five previously located references. On five fresh PDFs, both versions located **4/18** and had the same review burden.

27 篇原样例共 83 组参考关联，上一版找回的 **63 组全部保留**。上一版的五篇盲测转入回归后，范围组错配选项从 **108 降到 48**，原找到的 5 组全部保留。五篇新论文上两版都找回 **4/18**，待确认规模也相同。

## Regression · 原样例回归

| Suite or paper | v0.10.0 found | v0.11.0 found | Missed | Flat false alarms | Flagged flat pairs | Scope groups | Other-scope options, old → new |
|---|---:|---:|---:|---:|---:|---:|---:|
| Earlier 22 PDFs | 58/66 | 58/66 | 8 | 0 | 113 | 25 | 67 → 67 |
| DDP | 2/2 | 2/2 | 0 | 0 | 0 | 5 | 45 → 5 |
| DataFormer | 1/5 | 1/5 | 4 | 0 | 2 | 1 | 15 → 1 |
| ECENet | 2/3 | 2/3 | 1 | 1 | 3 | 3 | 14 → 14 |
| SCARF | 0/4 | 0/4 | 4 | 0 | 0 | 0 | 0 → 0 |
| SegNeXt | 0/3 | 0/3 | 3 | 1 | 1 | 3 | 34 → 28 |
| **All 27 PDFs** | **63/83** | **63/83** | **20** | **2** | **119** | **37** | **175 → 115** |

- **DDP.** The same-page Cityscapes results 82.95 and 83.21 still reach their respective Table 2 cells on p. 6. The first claim specifies step 1 and the second step 3. Each review group now presents only its stated step, with both scales when the text gives no scale. The equal 83.21 on a Swin-S row remains excluded. Across the whole DDP output, all five previously accepted associations remain available, including three outside the two pinned references. [DDP PDF](https://openaccess.thecvf.com/content/ICCV2023/papers/Ji_DDP_Diffusion_Model_for_Dense_Visual_Prediction_ICCV_2023_paper.pdf#page=6)
- **DataFormer.** Comparisons with gains such as 6.29% and 4.34% no longer propose matches to absolute table scores. The correct 40.41 match remains available from p. 7 to p. 8 and still needs the class option selected. Comparator scores 38.02% and 35.05% each narrow to the stated class protocol, retaining their two formerly accepted options. [DataFormer PDF](https://openaccess.thecvf.com/content/CVPR2025W/NTIRE/papers/Abid_DataFormer_Differential_Additive_Transformer_for_Lightweight_Semantic_Segmentation_CVPRW_2025_paper.pdf#page=8)
- **SegNeXt.** The 1.6- and 3.3-point comparisons in the results stop generating absolute-score options. The abstract's 2.0% gain still produces incorrect scope options, and the existing incorrect flat parameter-count pair remains flagged. [SegNeXt PDF](https://proceedings.neurips.cc/paper_files/paper/2022/file/08050f40fff41616ccfc3080e60a301a-Paper-Conference.pdf)

DDP 与 DataFormer 合计，范围组选项从 68 个减为 12 个，其中错配从 60 个降到 6 个。DDP 按步数排除其他行，原文没有说明尺度的组仍保留两列。DataFormer 保留绝对分数和明确标注类别数的比较对象分数，提升幅度留给相应统计口径的核对。

## Independent blind tests · 独立盲测

The three first-batch PDFs and location labels were pinned at [2f23e25](https://github.com/Aviatorxx/paperproof/commit/2f23e25). Both versions emitted zero candidates on that batch. We then pinned two additional PDFs at [492f2d0](https://github.com/Aviatorxx/paperproof/commit/492f2d0) before running either version on those files. Both batches used the same implementation frozen at [7256697](https://github.com/Aviatorxx/paperproof/commit/7256697).

| Paper | v0.10.0 found | v0.11.0 found | Missed | Flat false alarms | Flagged flat pairs | Scope groups / options / other-scope options |
|---|---:|---:|---:|---:|---:|---:|
| FASeg | 0/4 | 0/4 | 4 | 0 | 0 | 0 / 0 / 0 |
| ViT-P | 0/5 | 0/5 | 5 | 0 | 0 | 0 / 0 / 0 |
| DA-VPT | 0/2 | 0/2 | 2 | 0 | 0 | 0 / 0 / 0 |
| SegFormer | 2/5 | 2/5 | 3 | 0 | 0 | 11 / 24 / 22 |
| HRViT | 2/2 | 2/2 | 0 | 2 | 2 | 6 / 15 / 13 |
| **Total** | **4/18** | **4/18** | **14** | **2** | **2** | **17 / 39 / 35** |

SegFormer located the abstract's 84.0 Cityscapes result and the introduction's 51.8 ADE20K result in the baseline table on p. 7. Both verified options require review. HRViT located both 83.16 Cityscapes references. Its two false alarms linked parameter-count changes (55.4% fewer and 9% more) to absolute mIoU. Both versions excluded all six specific negative controls. In the first batch, zero emitted candidates means all 11 pinned references were missed. [SegFormer PDF](https://papers.neurips.cc/paper_files/paper/2021/file/64f1f27bf1b4ec22924fd0acb550c235-Paper.pdf#page=7) · [HRViT PDF](https://openaccess.thecvf.com/content/CVPR2022/papers/Gu_Multi-Scale_High-Resolution_Vision_Transformer_for_Semantic_Segmentation_CVPR_2022_paper.pdf#page=7)

首批三篇两版都未输出候选，11 组参考全部漏报。随后在冻结相同规则的情况下追加两篇，各找回 2 组。两条普通误报均来自 HRViT 把参数量变化配到 mIoU，且都已标为待确认。

Both versions scanned the same PDF bytes. Every emitted candidate was reviewed at a limit of 500 with no truncation. A reference counts as found only when both physical locations and the intended scope can be verified. A valid option in an ambiguous group contributes to that count and still requires confirmation. Flat false alarms and other-scope alternatives are counted separately.

## Reproduce · 复现

Install v0.11.0 and optionally provide a separate v0.10.0 executable. [First blind labels](blind-v0.11.0-gold.json) · [Additional blind labels](transfer-v0.11.0-gold.json) · [Candidate audit](audit-v0.11.0.json) · [v0.10.0 audit](https://github.com/Aviatorxx/paperproof/blob/v0.10.0/benchmark/discovery/RESULTS.md)

```bash
python3 benchmark/discovery/run.py proof-report/discovery-audit --baseline /path/to/v0.10.0/paperproof
```
