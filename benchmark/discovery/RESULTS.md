# Automatic discovery audit · 自动关联实测

PaperProof v0.9.0 recovered all three missed links from v0.8.0's final blind set and retained every previously located reference on the 19 replay PDFs. On three fresh PDFs, it located **4/10** pinned references, compared with **1/10** in v0.8.0. Scope options for a different claim fell from **52 to 19** on the fresh sample. Each version produced one incorrect flat pair.

v0.9.0 找回了上一版最后一批盲测的全部三组漏报。19 篇回归论文中，原已找到的关联全部保留。三篇新论文的盲测从 **1/10 提升至 4/10**，范围组中的错配选项从 **52 个降至 19 个**，普通候选误报仍为 1 条。

## Regression · 原样例回归

| Suite | PDFs | v0.8.0 found | v0.9.0 found | Missed | Flat false alarms | Flagged flat pairs | Scope groups / options / other-scope options |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original regression | 5 | 9/9 | 9/9 | 0 | 0 | 58 | 4 / 17 / 13 |
| Previous four-paper blind set | 4 | 12/12 | 12/12 | 0 | 0 | 7 | 11 / 46 / 35 |
| v0.8 first blind batch, replayed | 3 | 12/17 | 12/17 | 5 | 0 | 23 | 3 / 9 / 6 |
| v0.8 second blind batch, replayed | 4 | 9/12 | 9/12 | 3 | 0 | 9 | 0 / 0 / 0 |
| v0.8 final blind batch, replayed | 3 | 3/6 | 6/6 | 0 | 0 | 6 | 4 / 10 / 6 |

- **InternImage, p. 8 → p. 7.** The results name multi-scale testing and Mask2Former. Table 5 prints 62.5 for single-scale and 62.9 for multi-scale on that decoder row. The body is linked to the multi-scale cell. The abstract on p. 1 omits scale and decoder, so the correct p. 7 cell is one of four options. The InternImage-B claim on p. 7 also keeps its two scale options open. [Original PDF](https://openaccess.thecvf.com/content/CVPR2023/papers/Wang_InternImage_Exploring_Large-Scale_Vision_Foundation_Models_With_Deformable_Convolutions_CVPR_2023_paper.pdf#page=7)
- **ACL 2024 long.643, p. 5 → p. 5.** Table 1's caption gives 768 examples selected from training to form the validation set. The validation cell renders as `768`, and its PDF text layer extracts as `0,768`. The count check resolves both occurrences to 768. [Original PDF](https://aclanthology.org/2024.acl-long.643.pdf#page=5)
- **TransNeXt.** All three reference locations are retained. Scope options fell from nine to four, and other-scope options from six to two. The two new InternImage groups contribute four other-scope options, so the three-paper regression total remains six. [Original PDF](https://openaccess.thecvf.com/content/CVPR2024/papers/Shi_TransNeXt_Robust_Foveal_Visual_Perception_for_Vision_Transformers_CVPR_2024_paper.pdf#page=7)

InternImage 正文的两处条件都有原文依据，摘要与 InternImage-B 正文仍需确认。ACL 样例的表注数字和表格数字位于同一页的两个独立位置。TransNeXt 原有范围组选项由 9 个减到 4 个，其中错配从 6 个降到 2 个。InternImage 新增待确认组含 4 个其他口径选项，所以三篇回归论文合计仍有 6 个。

## Fresh blind test · 新一轮盲测

The three source PDFs, 10 positive reference pairs and three equal-number negative controls were pinned before the rules changed in [the gold commit](https://github.com/Aviatorxx/paperproof/commit/e12273d). Both versions ran on the same bytes. The first run of [the frozen implementation](https://github.com/Aviatorxx/paperproof/commit/1202577) is the release result.

| Paper | v0.8.0 found | v0.9.0 found | Missed | Flat false alarms | Flagged flat pairs | Scope groups / options / other-scope options |
|---|---:|---:|---:|---:|---:|---:|
| MUSTER, arXiv v1, named UperFormer in the PDF | 0/2 | 1/2 | 1 | 0 | 0 | 2 / 4 / 3 |
| SegViT, NeurIPS | 0/5 | 0/5 | 5 | 0 | 0 | 4 / 18 / 16 |
| KILT-dialogue experimental split | 1/3 | 3/3 | 0 | 1 | 4 | 0 / 0 / 0 |
| **v0.9.0 total** | **1/10** | **4/10** | **6** | **1** | **4** | **6 / 22 / 19** |
| v0.8.0 on the same PDFs | 1/10 | | 9 | 1 | 2 | 2 / 54 / 52 |

- **MUSTER.** The p. 1 single-scale 50.18 is found among the options for Table 5 on p. 8. Multi-scale 51.8 is missed. The column layout leaves scale unresolved, causing the 51.8 claim to receive incorrect single-scale options. [Original PDF](https://arxiv.org/pdf/2211.13928v1)
- **SegViT.** The five pinned links cover COCO-Stuff-10K and the 59- and 60-class PASCAL-Context protocols. All five are missed. The output does locate two separate ADE20K results among its review options, outside the ten pinned references. It also proposes unrelated backbone results and ADE20K options for a PASCAL-Context claim. [Original PDF](https://papers.neurips.cc/paper_files/paper/2022/file/20189b1aaa8edbb6d8bd6c1067ab5f3f-Paper-Conference.pdf)
- **KILT-dialogue.** All three experimental split sizes are located from Appendix A to Table 7 on p. 8. The validation and test sets both contain 3,054 examples. Both equal-number cross-split controls and the SegViT cross-dataset control were excluded. The one flat false alarm in both versions reads “Cluster 5 test” on p. 10 as a MultiDoc2Dial test-set count and links it to 661 on p. 8. [Original PDF](https://aclanthology.org/2024.lrec-main.530.pdf#page=8)

All emitted candidates and scope options were classified at a 500-result limit with no truncation. A pinned link counts as found when both physical PDF locations and the intended scope agree. A correct option in a scope group counts toward found and still requires a user choice. An incorrect pair outside a group counts as a flat false alarm even when flagged. The four flagged flat pairs in v0.9.0 include that false alarm. This evaluation measures a selected set of claims on the pinned PDFs.

新盲测先固定 PDF 哈希、10 组人工关联和 3 组同值异口径的负对照，再改规则。所有候选逐条核对，三组负对照在两版都未命中。v0.9.0 有 4 条普通候选待确认，其中 1 条是误报，另有 6 个范围组共 22 个选项。两处原页和口径都正确才记为找回，正确选项仍需用户确认。

## Reproduce · 复现

Install v0.9.0, then optionally pass a separate v0.8.0 executable to reproduce the comparison. The script checks the input hashes, candidate IDs and location matches. [Blind gold labels](blind-v0.9.0-gold.json) · [Per-candidate classifications](audit-v0.9.0.json) · [v0.8.0 audit](https://github.com/Aviatorxx/paperproof/blob/v0.8.0/benchmark/discovery/RESULTS.md)

```bash
python3 benchmark/discovery/run.py proof-report/discovery-audit --baseline /path/to/v0.8.0/paperproof
```
