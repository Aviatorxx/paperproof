# Automatic discovery audit · 自动关联实测

PaperProof v0.12.0 found **15/18** references in the previous five-paper blind set, up from **4/18**. It kept all previously found references across the 32-paper regression suite, bringing the total from **67/101 to 78/101**. On five fresh PDFs, both releases found **8/16**. The new release reduced wrong-scope options from **25 to 23** and completed a scan that previously failed.

上轮五篇盲测转入回归后，从 **4/18 提至 15/18**。32 篇回归已找到的参考关联全部保留，整体从 **67/101 提至 78/101**。五篇独立盲测两版均为 **8/16**，新版将范围组的错配选项从 **25 个减到 23 个**，并完成了一篇原先报错的 PDF 扫描。

## Regression · 原样例回归

| Paper or suite | v0.11.0 found | v0.12.0 found | Missed | Flat false alarms, old → new | Flagged flat pairs | Scope groups / options / wrong-scope options |
|---|---:|---:|---:|---:|---:|---:|
| Earlier 27 papers | 63/83 | 63/83 | 20 | 2 → 2 | 119 | 37 / 149 / 115 |
| FASeg | 0/4 | 4/4 | 0 | 0 → 0 | 4 | 0 / 0 / 0 |
| ViT-P | 0/5 | 5/5 | 0 | 0 → 0 | 0 | 9 / 44 / 36 |
| DA-VPT | 0/2 | 2/2 | 0 | 0 → 0 | 2 | 0 / 0 / 0 |
| SegFormer | 2/5 | 2/5 | 3 | 0 → 0 | 0 | 11 / 24 / 22 |
| HRViT | 2/2 | 2/2 | 0 | 2 → 0 | 0 | 2 / 6 / 4 |
| **Previous five-paper blind set** | **4/18** | **15/18** | **3** | **2 → 0** | **6** | **22 / 74 / 62** |

- **FASeg.** The original crop excluded the pre-rule header and stopped at an internal rule. With both sections visible, the stated backbone order maps the four ADE20K single-scale mIoU scores on p. 6 to four separate cells in Table 1 on p. 5. All four are reviewable direct candidates. [FASeg PDF](https://openaccess.thecvf.com/content/CVPR2023/papers/He_Dynamic_Focus-Aware_Positional_Queries_for_Semantic_Segmentation_CVPR_2023_paper.pdf#page=5)
- **ViT-P.** Recovering the dataset headings, scale labels and composite model row enabled links for Cityscapes 87.4, ADE20K 63.6 and COCO-Stuff-164K 53.5 on pp. 1 and 6–8. The nine groups still include 36 wrong-scope options. The two p. 1 abstract claims have correct coordinates and are labelled as body text in the discovery output. [ViT-P PDF](https://openaccess.thecvf.com/content/CVPR2026/papers/Shahabodini_The_Missing_Point_in_Vision_Transformers_for_Universal_Image_Segmentation_CVPR_2026_paper.pdf#page=6)
- **DA-VPT.** The FGVC mean heading, the DA-VPT+ suffix and the supervised ImageNet-21K ViT-B scope identify the two 91.94 cells in Tables 1 and 3 on p. 7. The Table 3 check matches. The Table 1 cell has no explicit percent sign or unit, so its unit verdict stays at `needs_review`. [DA-VPT PDF](https://openaccess.thecvf.com/content/CVPR2025/papers/Ren_DA-VPT_Semantic-Guided_Visual_Prompt_Tuning_for_Vision_Transformers_CVPR_2025_paper.pdf#page=7)
- **HRViT.** The parameter descriptions following 55.4% and 9% now keep those numbers out of mIoU matches. Both 83.16 Cityscapes claims remain available with Table 4 on p. 7. Wrong-scope alternatives dropped from 13 to 4. [HRViT PDF](https://openaccess.thecvf.com/content/CVPR2022/papers/Gu_Multi-Scale_High-Resolution_Vision_Transformer_for_Semantic_Segmentation_CVPR_2022_paper.pdf#page=7)

FASeg 按正文顺序找回四个骨干网络的分数，ViT-P 找回三个数据集的五组关联，DA-VPT 找回同一页上两张表的 FGVC 均值。HRViT 两条参数量误报已清除，原两条 mIoU 关联仍在。ViT-P 暂有 36 个错配选项，其第 1 页的两处摘要原文也被标成了正文。DA-VPT 表 1 的单位仍需核对。

## Independent blind tests · 独立盲测

The first three PDFs and their point-level references were pinned at [131693f](https://github.com/Aviatorxx/paperproof/commit/131693f), with the first release candidate frozen at [6fc356d](https://github.com/Aviatorxx/paperproof/commit/6fc356d). FADC's printed rule extended beyond the visible page and its scan failed in both v0.11.0 and the first candidate. Two more PDF manifests were pinned at [ab48faf](https://github.com/Aviatorxx/paperproof/commit/ab48faf) before clipping rule-based crops to the visible page at [d3ddc42](https://github.com/Aviatorxx/paperproof/commit/d3ddc42). The two additional papers were run only after that fix. No discovery rules were tuned to the blind scores.

| Paper | v0.11.0 found | v0.12.0 found | Missed | Flat false alarms | Flagged flat pairs | Scope groups / options / wrong-scope options |
|---|---:|---:|---:|---:|---:|---:|
| SegMAN | 3/4 | 3/4 | 1 | 1 | 2 | 5 / 16 / 9 |
| GPS | 0/2 | 0/2 | 2 | 5 | 6 | 0 / 0 / 0 |
| FADC | 0/3, scan failed | 0/3 | 3 | 0 | 0 | 0 / 0 / 0 |
| ViT-CoMer | 3/5 | 3/5 | 2 | 0 | 0 | 5 / 10 / 7 |
| OffSeg | 2/2 | 2/2 | 0 | 0 | 3 | 3 / 8 / 7 |
| **Total** | **8/16** | **8/16** | **8** | **6** | **11** | **13 / 34 / 23** |

- **Missed.** SegMAN's ImageNet-1K encoder accuracy, both GPS fine-tuning means, all three FADC links, and both ViT-CoMer-L scores of 55.6 in Tables 5 and 6 were missed. FADC now completes the scan and emits an empty candidate list.
- **False alarms.** The six ordinary false alarms comprise one SegMAN pair and five GPS pairs. All six fixed negative controls were excluded by v0.12.0. In v0.11.0 the FADC control could not be evaluated due to the scan failure.
- **Review.** The table counts flagged flat pairs and grouped alternatives separately. Flagged flat pairs may include false alarms. The five papers had 14 groups and 36 options in v0.11.0. Both removed options were wrong-scope SegMAN alternatives.

新版漏报 8 组，普通误报 6 条，另有 11 条单列候选标为待确认，其中可以包含误报。范围组仍有 13 组、34 个选项，其中 23 个错配。FADC 已能完成扫描，三组目标仍待找回。

Both releases received the same PDF bytes. Each successful scan was audited at a limit of 500 with no truncation. A reference counts as found if both physical locations and the scope match the pinned label. A correct option in a scope group counts as found and still needs human confirmation. The manifests contain the original publication links, SHA-256 hashes, and locations for all positive and negative reference pairs.

## Reproduce · 复现

Install v0.12.0 on your path. Optionally pass a separate v0.11.0 executable to replay both. The runner checks the original PDF hashes and both locations before counting a hit.

```bash
python3 benchmark/discovery/run.py proof-report/discovery-audit --baseline /path/to/v0.11.0/paperproof
```

[First blind labels](blind-v0.12.0-gold.json) · [Additional blind labels](transfer-v0.12.0-gold.json) · [Candidate audit](audit-v0.12.0.json) · [v0.11.0 audit](https://github.com/Aviatorxx/paperproof/blob/v0.11.0/benchmark/discovery/RESULTS.md)
