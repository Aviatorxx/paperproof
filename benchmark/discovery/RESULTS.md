# Automatic discovery audit · 自动关联实测

PaperProof v0.10.0 recovered all six remaining references on the three-paper v0.9.0 blind set, taking that regression from **4/10 to 10/10**. The set's flat false alarm fell from one to zero and its other-scope options from 19 to seven. On five additional papers with 17 pinned references, the release located **5/17** versus **4/17** in v0.9.0. It emitted more other-scope options on those five papers.

上轮三篇盲测转入回归后，六组原漏报全部找回，**4/10 提升到 10/10**。该组的普通误报从 1 条降到 0 条，范围错配选项从 19 个降到 7 个。五篇新论文合计找回 **5/17**，上一版为 **4/17**。新论文上的范围错配选项有所增加。

## Regression · 原样例回归

| Suite | PDFs | v0.9.0 found | v0.10.0 found | Missed | Flat false alarms | Flagged flat pairs | Scope groups / options / other-scope options |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original and earlier regression suites | 19 | 48/56 | 48/56 | 8 | 0 | 103 | 22 / 82 / 60 |
| MUSTER, arXiv v1, named UperFormer in the PDF | 1 | 1/2 | 2/2 | 0 | 0 | 2 | 0 / 0 / 0 |
| SegViT | 1 | 0/5 | 5/5 | 0 | 0 | 5 | 3 / 10 / 7 |
| KILT-dialogue experimental splits | 1 | 3/3 | 3/3 | 0 | 0 | 3 | 0 / 0 / 0 |

- **MUSTER, p. 1 → p. 8.** The ADE20K parent heading covers a plain mIoU column and a neighboring `ms+flip` column on a separate header line. The abstract's 50.18 and 51.8 land on the single-scale and multi-scale columns of the Swin-T-Base row. [Original PDF](https://arxiv.org/pdf/2211.13928v1)
- **SegViT.** The introduction on p. 2 and results on p. 7 link the COCO-Stuff-10K 50.3 to Table 2 on p. 7. PASCAL-Context results on p. 7 use “respectively” to match the 59-class 65.3 and 60-class 59.3 to Table 3 on p. 8. The PASCAL-Context introduction leaves the class count unspoken, so deciding between the two options still requires review. [Original PDF](https://papers.neurips.cc/paper_files/paper/2022/file/20189b1aaa8edbb6d8bd6c1067ab5f3f-Paper-Conference.pdf)
- **KILT-dialogue.** All three experimental split sizes still point to Table 7 on p. 8. The “Cluster 5” identifier on p. 10 no longer links to the MultiDoc2Dial test count. The two equal-size cross-split controls still pass. [Original PDF](https://aclanthology.org/2024.lrec-main.530.pdf#page=8)

原有 19 篇论文找回的 48 组全部保留。MUSTER 的两个数都定位到正确尺度。SegViT 正文的 59 类和 60 类按原文顺序分别定位，缺少类别数的引言保留人工确认。KILT 的三条样本数关联保留，原 Cluster 5 误报已去除。

## Independent tests · 独立盲测

Both batches used official PDFs pinned with SHA-256 hashes and physical PDF coordinates before related rule changes. The second batch was held out from the inline-scale correction. A found reference requires both correct locations and a compatible scope. A correct option still needs selection. Flat false alarms count pairs for different claims even when flagged. Other-scope options are reported separately from flat false alarms. No output was truncated at the 500-candidate limit.

两批都先固定 PDF 哈希、人工点位和对照，再修改相关规则。定位和口径都对才算找回。正确的范围选项仍要人工选择。普通候选误报和范围组选项分别统计，误报可以同时带待确认标记。500 条的输出上限未发生截断。

### First batch and release replay · 首批及发布版复跑

| Paper | v0.9.0 found | First run found | Release found | Release missed | Flat false alarms | Flagged flat pairs | Scope groups / options / other-scope options |
|---|---:|---:|---:|---:|---:|---:|---:|
| DDP | 2/2 | 0/2 | 2/2 | 0 | 0 | 0 | 6 / 50 / 45 |
| ECENet | 2/3 | 2/3 | 2/3 | 1 | 1 | 3 | 3 / 16 / 14 |
| SCARF | 0/4 | 0/4 | 0/4 | 4 | 0 | 0 | 0 / 0 / 0 |
| **Total** | **4/9** | **2/9** | **4/9** | **5** | **1** | **3** | **9 / 66 / 59** |

The first run placed the `+MS` label over the neighboring mIoU cells in DDP. Their coordinates were correct, but both pairs failed the strict scale check. The correction places `+MS` over its own column and restores both correct single-scale options at p. 6. The release leaves diffusion steps and scale alternatives open for these prose claims. The equal 83.21 in the Swin-S multi-scale row stays outside the candidate set for the ConvNeXt-L claim. [DDP original PDF](https://openaccess.thecvf.com/content/ICCV2023/papers/Ji_DDP_Diffusion_Model_for_Dense_Visual_Prediction_ICCV_2023_paper.pdf#page=6)

ECENet's two PASCAL-Context links were retained. Its Cityscapes 84.5 was missed, and a SwinT-Base comparison was linked to the wrong table row. SCARF's four positives on PASCAL Context and Cityscapes were missed. [ECENet original PDF](https://openaccess.thecvf.com/content/ICCV2023/papers/Liu_Boosting_Semantic_Segmentation_from_the_Perspective_of_Explicit_Class_Embeddings_ICCV_2023_paper.pdf#page=7) · [SCARF original PDF](https://openaccess.thecvf.com/content/ICCV2021W/AVVision/papers/Ding_SCARF_A_Semantic_Constrained_Attention_Refinement_Network_for_Semantic_Segmentation_ICCVW_2021_paper.pdf#page=8)

### Independent confirmation batch · 追加独立盲测

| Paper | v0.9.0 found | v0.10.0 found | Missed | Flat false alarms | Flagged flat pairs | Scope groups / options / other-scope options |
|---|---:|---:|---:|---:|---:|---:|
| DataFormer | 0/5 | 1/5 | 4 | 0 | 0 | 9 / 18 / 15 |
| SegNeXt | 0/3 | 0/3 | 3 | 1 | 1 | 5 / 35 / 34 |
| **Total** | **0/8** | **1/8** | **7** | **1** | **1** | **14 / 53 / 49** |

DataFormer's 40.41 in the PASCAL Context results on p. 7 reaches Table 3 on p. 8 among two class options. The equal 33.8 GFLOPs control was excluded. The other four references were missed, and some comparisons of gains generated wrong scope options. SegNeXt's three links were missed and an incorrect parameter-count pair was flagged by both versions. [DataFormer original PDF](https://openaccess.thecvf.com/content/CVPR2025W/NTIRE/papers/Abid_DataFormer_Differential_Additive_Transformer_for_Lightweight_Semantic_Segmentation_CVPRW_2025_paper.pdf#page=8) · [SegNeXt original PDF](https://proceedings.neurips.cc/paper_files/paper/2022/file/08050f40fff41616ccfc3080e60a301a-Paper-Conference.pdf#page=9)

Across all five independent papers, v0.10.0 found **5/17**, missed **12**, and emitted **2** flat false alarms, **4** flagged flat pairs including the false alarms, and **23** scope groups with **119** options. The number of other-scope options increased from **83 to 108**. Separating DDP's scale columns widened its review lists. DataFormer contributed extra absolute-score options for prose about gains. The measured improvement is one newly found reference and recovery of the six specified old misses, with a higher review load on these new PDFs.

五篇合计找回 **5/17**，漏报 **12**，普通误报 **2** 条。普通待确认 **4** 条，包含这 2 条误报。另有 **23** 个范围组，共 **119** 个选项，其中错配 **108** 个，旧版为 **83** 个。DDP 的独立尺度列带来了更多候选，DataFormer 的提升幅度也触发了部分错误选项。

## Reproduce · 复现

Install v0.10.0 and optionally compare with a separate v0.9.0 executable. Pass `--initial` with an executable built from [the first frozen commit](https://github.com/Aviatorxx/paperproof/commit/ca33bda) to replay its first-batch results. [First blind labels](blind-v0.10.0-gold.json) · [Second blind labels](transfer-v0.10.0-gold.json) · [Candidate audit](audit-v0.10.0.json) · [Prior audit](https://github.com/Aviatorxx/paperproof/blob/v0.9.0/benchmark/discovery/RESULTS.md)

```bash
python3 benchmark/discovery/run.py proof-report/discovery-audit --baseline /path/to/v0.9.0/paperproof
```
